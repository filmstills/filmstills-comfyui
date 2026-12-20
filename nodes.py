"""The nodes themselves. Everything about the API, the cache and the images is in shots.py."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import folder_paths
from comfy.utils import ProgressBar
from comfy_api.latest import ComfyExtension, io

from . import shots

CATEGORY = "filmstills"
ANY = "any"
COLORS = ["red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown"]
FILTERS = {
    "shot_size": (["closeup", "medium", "wide"], "Shot size, by faces in the frame."),
    "light": (["low_key", "normal", "high_key"], "low_key is dark, high_key is bright."),
    "color": ([*COLORS, "bw"], "A color in the shot; bw is black and white."),
    "second_color": (COLORS, "With a color above: the shot has both."),
    "faces": (["0", "1", "2", "3+"], "Exactly this many faces. A strict filter."),
    "aspect": (["1.33", "1.66", "1.78", "1.85", "2.0", "2.39"], "Aspect ratio of the film."),
    "kind": (["film", "animation", "series"], "film is live action, series is TV of both kinds."),
    "decade": ([str(year) for year in range(1930, 2030, 10)], "Decade of release."),
}


def film_input() -> io.Input:
    return io.String.Input(
        "film",
        default="",
        optional=True,
        tooltip="Search inside one film: the link to its page on filmstills.io, or the last part of that link, "
        "such as blade-runner-2049-2017.",
    )


def filter_inputs() -> list[io.Input]:
    combos = [
        io.Combo.Input(name, options=[ANY, *values], default=ANY, optional=True, tooltip=tooltip)
        for name, (values, tooltip) in FILTERS.items()
    ]
    return [*combos, film_input()]


def image_inputs(most: int) -> list[io.Input]:
    """most: how many shots this search returns."""
    return [
        io.Int.Input(
            "pick",
            default=1,
            min=1,
            max=most,
            tooltip="The first result to take: 1 is the best match. Another number does not repeat the search.",
        ),
        io.Int.Input(
            "count",
            default=1,
            min=1,
            max=10,
            tooltip="How many results to take, from pick on. Each new image counts as a download in your plan.",
        ),
        io.Combo.Input("width", options=["960", "1280", "1920"], default="1280", tooltip="Pixels."),
        io.Combo.Input(
            "fit",
            options=["crop", "pad"],
            default="crop",
            tooltip="Images of one batch must be the same size. crop: cut the others to the shape of the first. "
            "pad: keep whole frames and add black bars.",
        ),
    ]


def outputs() -> list[io.Output]:
    return [
        io.Image.Output("images", display_name="images"),
        io.String.Output("shot_ids", display_name="shot_ids", tooltip="Ids of these shots, one per line."),
        io.String.Output("info", display_name="info", tooltip="Film, timecode, id and page of these shots."),
        io.String.Output("results", display_name="results", tooltip="The same for everything found."),
    ]


def filters(values: dict[str, Any]) -> dict[str, str]:
    """The filters as the API takes them."""
    chosen = {name: value for name, value in values.items() if name in FILTERS and value != ANY}
    colors = [chosen.pop(name) for name in ("color", "second_color") if name in chosen]
    if colors:
        chosen["color"] = ",".join(colors)
    if "shot_size" in chosen:
        chosen["shot"] = chosen.pop("shot_size")
    if film := shots.film_slug(values.get("film") or ""):
        chosen["film"] = film
    return chosen


def run(
    search: Callable[[shots.Library], list[shots.Shot]], pick: int, count: int, width: str, fit: str
) -> io.NodeOutput:
    folder = Path(folder_paths.get_system_user_directory("filmstills"))
    with shots.Library(folder) as library:
        found = search(library)
        chosen = shots.choose(found, pick, count)
        progress = ProgressBar(len(chosen))  # also stops here when the user cancels the workflow
        images = []
        for shot in chosen:
            images.append(library.image(shot["id"], int(width)))
            progress.update(1)
    return io.NodeOutput(
        shots.to_batch(images, fit),
        "\n".join(shot["id"] for shot in chosen),
        shots.describe(chosen),
        shots.describe(found),
    )


class FilmstillsSearch(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="FilmstillsSearch",
            display_name="Film Stills: Search",
            category=CATEGORY,
            description="Finds shots from real films by a description of what the frame shows.",
            inputs=[
                io.String.Input(
                    "query",
                    multiline=True,
                    default="neon rain at night",
                    tooltip="In English, what one frame shows: people, objects, place, light, framing.",
                ),
                *image_inputs(60),
                *filter_inputs(),
            ],
            outputs=outputs(),
        )

    @classmethod
    def execute(cls, query: str, pick: int, count: int, width: str, fit: str, **values: Any) -> io.NodeOutput:
        params = {"q": query.strip(), "limit": 60, **filters(values)}
        return run(lambda library: library.find("search", **params), pick, count, width, fit)


class FilmstillsImageSearch(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="FilmstillsImageSearch",
            display_name="Film Stills: Search by Image",
            category=CATEGORY,
            description="Finds shots from real films that look like an image. The image is sent to filmstills.io.",
            inputs=[
                io.Image.Input("image", tooltip="From a batch, only the first image is used."),
                *image_inputs(60),
                *filter_inputs(),
            ],
            outputs=outputs(),
        )

    @classmethod
    def execute(cls, image: Any, pick: int, count: int, width: str, fit: str, **values: Any) -> io.NodeOutput:
        params = {"image": shots.to_jpeg(image), "limit": 60, **filters(values)}
        return run(lambda library: library.find("search_by_image", **params), pick, count, width, fit)


class FilmstillsSimilar(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="FilmstillsSimilar",
            display_name="Film Stills: Similar Shots",
            category=CATEGORY,
            description="Finds shots that look like a shot you already found.",
            inputs=[
                io.String.Input(
                    "shot",
                    default="",
                    tooltip="A link to a shot on filmstills.io, its id, or shot_ids of another node "
                    "(the first one is used).",
                ),
                *image_inputs(60),
                *filter_inputs(),
            ],
            outputs=outputs(),
        )

    @classmethod
    def execute(cls, shot: str, pick: int, count: int, width: str, fit: str, **values: Any) -> io.NodeOutput:
        params = {"frame_id": shots.shot_id(shot), "limit": 60, **filters(values)}
        return run(lambda library: library.find("similar", **params), pick, count, width, fit)


class FilmstillsDialogue(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="FilmstillsDialogue",
            display_name="Film Stills: Search by Dialogue",
            category=CATEGORY,
            description="Finds the shots on screen while a line of dialogue is spoken.",
            inputs=[
                io.String.Input(
                    "line", multiline=True, default="", tooltip="The line or a part of it, in English."
                ),
                *image_inputs(50),
                film_input(),
            ],
            outputs=outputs(),
        )

    @classmethod
    def execute(cls, line: str, pick: int, count: int, width: str, fit: str, **values: Any) -> io.NodeOutput:
        params = {"q": line.strip(), "limit": 50, **filters(values)}
        return run(lambda library: library.find("lines", **params), pick, count, width, fit)


class FilmstillsExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [FilmstillsSearch, FilmstillsImageSearch, FilmstillsSimilar, FilmstillsDialogue]


async def comfy_entrypoint() -> ComfyExtension:
    return FilmstillsExtension()
