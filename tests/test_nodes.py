"""Runs the nodes inside ComfyUI's own code, with a fake API. ComfyUI must be on PYTHONPATH."""

import asyncio
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

import filmstills
import httpx
import pytest
import torch
from PIL import Image

ROOT = Path(__file__).parent.parent

import comfy.cli_args  # noqa: E402

comfy.cli_args.args.cpu = True

spec = importlib.util.spec_from_file_location(
    "filmstills_pack", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
pack = importlib.util.module_from_spec(spec)
sys.modules["filmstills_pack"] = pack
spec.loader.exec_module(pack)
nodes = sys.modules["filmstills_pack.nodes"]
shots = sys.modules["filmstills_pack.shots"]

IDS = [f"{n:026d}" for n in range(1, 6)]
HEIGHTS = {IDS[0]: 40, IDS[1]: 60, IDS[2]: 40, IDS[3]: 72, IDS[4]: 40}


def shot(id, **more):
    film = {"title": "Film", "year": 1999, "slug": "film-1999"}
    page = f"https://filmstills.io/frame/{id}"
    return {"id": id, "timecode": "00:01:02", "episode": None, "url": page, "film": film, **more}


class FakeApi:
    def __init__(self):
        self.requests = []
        self.answer = None

    def paths(self):
        return [request.url.path.removeprefix("/api/v1") for request in self.requests]

    def __call__(self, transport, request):
        request.read()
        self.requests.append(request)
        path = request.url.path
        if self.answer:
            return self.answer
        if path.startswith("/d/"):
            data = io.BytesIO()
            Image.new("RGB", (96, HEIGHTS[path.split("/")[2]]), (255, 0, 0)).save(data, "WEBP", lossless=True)
            return httpx.Response(200, content=data.getvalue())
        if path.endswith("/image") and "/frames/" in path:
            id = path.split("/")[-2]
            return httpx.Response(200, json={"id": id, "url": f"https://filmstills.io/d/{id}/960.webp"})
        if path.endswith("/lines"):
            card = {"text": "No shot.", "frame": shot("N0SH0T", placeholder=True)}
            return httpx.Response(200, json={"data": [card, {"text": "Hello.", "frame": shot(IDS[1])}]})
        return httpx.Response(200, json={"data": [shot(id) for id in IDS]})


@pytest.fixture
def api(monkeypatch, tmp_path):
    fake = FakeApi()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda self, request: fake(self, request))
    monkeypatch.setattr(nodes.folder_paths, "get_system_user_directory", lambda name: str(tmp_path / name))
    monkeypatch.setenv("FILMSTILLS_API_KEY", "fs_from_environment")  # must never be used
    save_key(tmp_path, "fs_test")
    return fake


def save_key(tmp_path, text):
    file = tmp_path / "filmstills" / "api_key.txt"
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


BASE = {"pick": 1, "count": 1, "width": "960", "fit": "crop"}


def search(**inputs):
    return nodes.FilmstillsSearch.execute(**{"query": "neon rain", **BASE, **inputs}).args


def test_search_gives_an_image_and_its_data(api):
    images, ids, info, results = search(shot_size="wide", color="teal", second_color="orange", light="any",
                                        film="https://filmstills.io/film/film-1999?utm_source=x")  # fmt: skip
    assert images.shape == (1, 40, 96, 3)
    assert images.dtype == torch.float32
    assert images[0, 0, 0].tolist() == pytest.approx([1, 0, 0], abs=0.01)
    assert ids == IDS[0]
    assert info == f"1. Film (1999) | 00:01:02 | {IDS[0]} | https://filmstills.io/frame/{IDS[0]}"
    assert len(results.splitlines()) == 5
    assert dict(api.requests[0].url.params) == {
        "q": "neon rain", "limit": "60", "shot": "wide", "color": "teal,orange", "film": "film-1999",
    }  # fmt: skip
    assert api.paths()[1] == f"/frames/{IDS[0]}/image"
    assert dict(api.requests[1].url.params) == {"w": "960"}
    assert {request.headers["User-Agent"] for request in api.requests} == {
        f"filmstills-comfyui/{shots.__version__} filmstills-py/{filmstills.__version__}"
    }
    assert api.requests[0].headers["Authorization"] == "Bearer fs_test"
    assert "Authorization" not in api.requests[2].headers


def test_nothing_is_asked_twice(api, tmp_path):
    search(count=2)
    assert len(api.requests) == 5  # the search, then a link and a file per image
    save_key(tmp_path, "")
    search(count=2)
    assert len(api.requests) == 5
    save_key(tmp_path, "fs_test")
    assert search(pick=2, count=2)[1].splitlines() == IDS[1:3]
    assert api.paths()[5:] == [f"/frames/{IDS[2]}/image", f"/d/{IDS[2]}/960.webp"]


def test_an_old_search_is_repeated(api, monkeypatch):
    search()
    now = shots.time.time()
    monkeypatch.setattr(shots.time, "time", lambda: now + shots.SEARCHES_KEPT + 60)
    search()
    assert api.paths().count("/search") == 2


def test_a_batch_has_one_size(api):
    assert search(count=4)[0].shape == (4, 40, 96, 3)
    padded = search(count=4, fit="pad")[0]
    assert padded.shape == (4, 72, 96, 3)
    assert padded[0, 0].max() == 0  # a black bar
    assert padded[3, 0].max() > 0.9


def test_pick_after_the_last_result(api):
    with pytest.raises(RuntimeError, match="only 5 shots"):
        search(pick=6)
    assert api.paths() == ["/search"]


def test_search_by_image_sends_a_small_jpeg(api):
    image = torch.rand(2, 600, 2048, 3)
    for pick in (1, 2):
        nodes.FilmstillsImageSearch.execute(image=image, **{**BASE, "pick": pick}, light="low_key")
    assert api.paths().count("/search/image") == 1
    body = api.requests[0].content
    assert b'name="light"\r\n\r\nlow_key' in body
    sent = Image.open(io.BytesIO(body[body.index(b"\xff\xd8\xff") :]))
    assert sent.size == (1024, 300)


def test_similar_takes_a_link_or_ids(api):
    for text in (f"https://filmstills.io/frame/{IDS[2]}?utm_source=x", f"{IDS[2]}\n{IDS[0]}"):
        nodes.FilmstillsSimilar.execute(shot=text, **BASE, shot_size="closeup")
    assert api.paths()[0] == f"/frames/{IDS[2]}/similar"
    assert api.requests[0].url.params["shot"] == "closeup"
    assert len(api.requests) == 3
    with pytest.raises(RuntimeError, match="not a shot"):
        nodes.FilmstillsSimilar.execute(shot="hello", **BASE)


def test_dialogue_skips_lines_without_a_shot(api):
    _, ids, info, results = nodes.FilmstillsDialogue.execute(line="hello", film="", **BASE).args
    assert ids == IDS[1]
    assert info.endswith('| "Hello."')
    assert len(results.splitlines()) == 1


def test_the_key_comes_only_from_the_file(api, tmp_path):
    file = tmp_path / "filmstills" / "api_key.txt"
    file.unlink()
    with pytest.raises(RuntimeError, match=re.escape(str(file))):
        search()
    assert not api.requests
    save_key(tmp_path, "\ufefffs_from_file\n")
    search()
    assert api.requests[0].headers["Authorization"] == "Bearer fs_from_file"
    save_key(tmp_path, "ключ")
    with pytest.raises(RuntimeError, match="characters"):
        search(query="other")


@pytest.mark.parametrize(
    ("status", "code", "text"),
    [
        (401, "unauthenticated", "account/api"),
        (429, "quota_exceeded", "All used."),
        (422, "bad", "All used."),
    ],
)
def test_errors_say_what_is_wrong(api, status, code, text):
    api.answer = httpx.Response(status, json={"error": {"code": code, "message": "All used."}})
    with pytest.raises(RuntimeError, match=text):
        search()


def test_no_results_and_no_query(api):
    with pytest.raises(RuntimeError, match="at least 2"):
        search(query="  ")
    assert not api.requests
    api.answer = httpx.Response(200, json={"data": []})
    with pytest.raises(RuntimeError, match="Nothing found"):
        search()


def test_a_broken_image_is_not_kept(api, tmp_path):
    search()
    file = next((tmp_path / "filmstills" / "images").iterdir())
    file.write_bytes(b"broken")
    with pytest.raises(RuntimeError, match="Run again"):
        search()
    assert search()[0].shape == (1, 40, 96, 3)


def test_schemas_are_valid_and_have_no_key():
    async def node_list():
        return await (await pack.comfy_entrypoint()).get_node_list()

    for node in asyncio.run(node_list()):
        info = node.GET_NODE_INFO_V1()
        assert node.__name__ == info["name"]
        names = [name for group in info["input"].values() for name in group]
        assert names and not [name for name in names if "key" in name or "token" in name]


def test_the_package_is_consistent():
    tomllib = pytest.importorskip("tomllib")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == shots.__version__
    assert project["dependencies"] == (ROOT / "requirements.txt").read_text().split()
    assert f"## {shots.__version__}" in (ROOT / "CHANGELOG.md").read_text()


def test_the_registry_scan_has_nothing_to_flag():
    for file in (ROOT / "__init__.py", ROOT / "nodes.py", ROOT / "shots.py"):
        assert not re.search(r"environ|getenv|subprocess|\beval\(|\bexec\(", file.read_text()), file.name


def test_example_workflows_use_our_nodes_as_they_are():
    files = list((ROOT / "example_workflows").glob("*.json"))
    assert files
    for file in files:
        for node in json.loads(file.read_text())["nodes"]:
            if node["type"].startswith("Filmstills"):
                inputs = getattr(nodes, node["type"]).define_schema().inputs
                widgets = [i for i in inputs if isinstance(i, nodes.io.WidgetInput)]
                assert len(node["widgets_values"]) == len(widgets), file.name
