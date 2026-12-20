"""Finds shots and loads their images through the filmstills API, and remembers both on disk.

ComfyUI shows the text of an exception to the user, so each one says what to do.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import numpy as np
import torch
from filmstills import APIError, AuthenticationError, Filmstills, FilmstillsError
from PIL import Image, ImageOps

__version__ = "0.1.0"

Shot = dict[str, Any]

SEARCHES_KEPT = 7 * 24 * 3600  # seconds


class Library:
    """The API with a cache: a search or an image that is already on disk needs no call and no key."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._searches = folder / "searches"
        self._images = folder / "images"
        self._api: Filmstills | None = None

    def __enter__(self) -> Library:
        return self

    def __exit__(self, *_: object) -> None:
        if self._api:
            self._api.close()

    def find(self, method: str, **params: Any) -> list[Shot]:
        """The shots of a search; method is a method of the filmstills client."""
        if "q" in params and len(params["q"]) < 2:
            raise RuntimeError("Write what to search for, at least 2 characters.")

        key = json.dumps([base_url(), method, params], sort_keys=True, default=_digest)
        file = self._searches / f"{_digest(key.encode())}.json"
        if file.is_file() and time.time() - file.stat().st_mtime < SEARCHES_KEPT:
            return json.loads(file.read_text(encoding="utf-8"))

        data = self._call(method, **params)["data"]
        if method == "lines":
            data = [{**line["frame"], "line": line["text"]} for line in data]
        found = [shot for shot in data if not shot.get("placeholder")]  # a line without a clean shot
        if not found:
            raise RuntimeError("Nothing found. Try other words or fewer filters.")

        self._searches.mkdir(parents=True, exist_ok=True)
        for old in self._searches.glob("*.json"):
            if time.time() - old.stat().st_mtime > SEARCHES_KEPT:
                old.unlink(missing_ok=True)
        part = file.with_suffix(".part")
        part.write_text(json.dumps(found), encoding="utf-8")
        part.replace(file)
        return found

    def image(self, shot_id: str, width: int) -> Image.Image:
        file = self._images / f"{shot_id}-{width}.webp"
        if not file.is_file():
            self._images.mkdir(parents=True, exist_ok=True)
            link = self._call("image", shot_id, width=width)
            self._call("download", link["url"], file)
        try:
            with Image.open(file) as image:
                return image.convert("RGB")
        except OSError as error:
            file.unlink(missing_ok=True)  # or every next run would fail too
            raise RuntimeError(f"The image of shot {shot_id} is broken. Run again.") from error

    def _call(self, method: str, *args: Any, **params: Any) -> Any:
        if not self._api:
            url = base_url()
            self._api = Filmstills(api_key(self._folder), base_url=url, transport=_Transport(url))
        try:
            return getattr(self._api, method)(*args, **params)
        except AuthenticationError:
            raise RuntimeError(
                f"The filmstills API key is wrong or revoked. {_where(self._folder)}"
            ) from None
        except APIError as error:
            raise RuntimeError(f"filmstills: {error.message}") from error
        except FilmstillsError as error:
            raise RuntimeError(str(error)) from error


class _Transport(httpx.HTTPTransport):
    """Tells the API that the request comes from these nodes."""

    def __init__(self, url: str) -> None:
        # httpx ignores the proxy of the system once it is given a transport.
        address = urlsplit(url)
        proxy = urllib.request.getproxies().get(address.scheme)
        if proxy and urllib.request.proxy_bypass(address.hostname or ""):
            proxy = None
        if proxy and "://" not in proxy:
            proxy = f"http://{proxy}"
        super().__init__(proxy=proxy)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.headers["User-Agent"] = f"filmstills-comfyui/{__version__}"
        return super().handle_request(request)


def base_url() -> str:
    """Another address is only for developing these nodes."""
    return os.environ.get("FILMSTILLS_BASE_URL") or "https://filmstills.io/api/v1"


def api_key(folder: Path) -> str:
    """Never an input of a node: ComfyUI writes the inputs into workflow files and into the saved images."""
    key = os.environ.get("FILMSTILLS_API_KEY", "").strip()
    file = folder / "api_key.txt"
    if not key and file.is_file():
        key = file.read_text(encoding="utf-8-sig", errors="replace").strip()
    if not key:
        folder.mkdir(parents=True, exist_ok=True)
        raise RuntimeError(f"No filmstills API key. {_where(folder)}")
    if not re.fullmatch(r"[!-~]+", key):
        raise RuntimeError(f"The filmstills API key has characters a key cannot have. {_where(folder)}")
    return key


def _where(folder: Path) -> str:
    return (
        "Create a key at https://filmstills.io/account/api and put it into the file "
        f"{folder / 'api_key.txt'} or into the FILMSTILLS_API_KEY environment variable (then restart ComfyUI)."
    )


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def shot_id(text: str) -> str:
    """The first shot id in a text: an id, a link to a shot or a list of ids."""
    match = re.search(r"\b[0-9A-Z]{26}\b", text)
    if not match:
        raise RuntimeError("This is not a shot: paste a link to a shot on filmstills.io or its id.")
    return match[0]


def film_slug(text: str) -> str:
    """A film slug from itself or from a link to the film's page."""
    return urlsplit(text.strip()).path.rstrip("/").split("/")[-1]


def choose(found: list[Shot], pick: int, count: int) -> list[Shot]:
    if pick > len(found):
        raise RuntimeError(f"pick is {pick}, but only {len(found)} shots were found.")
    for number, shot in enumerate(found, 1):
        shot["number"] = number
    return found[pick - 1 : pick - 1 + count]


def describe(found: list[Shot]) -> str:
    """One line of text per shot."""
    lines = []
    for shot in found:
        film = shot.get("film") or {}
        title = film.get("title") or "Unknown film"
        if film.get("year"):
            title += f" ({film['year']})"
        if episode := shot.get("episode"):
            title += f" S{episode['season']:02}E{episode['episode']:02}"
        parts = [f"{shot['number']}. {title}", shot["timecode"], shot["id"], shot["url"]]
        if "line" in shot:
            parts.append(f'"{shot["line"]}"')
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def to_batch(images: list[Image.Image], fit: str) -> torch.Tensor:
    """A ComfyUI IMAGE: batch, height, width, RGB from 0 to 1. All images get one size."""
    if fit == "pad":
        size = (max(image.width for image in images), max(image.height for image in images))
        images = [ImageOps.pad(image, size, Image.Resampling.LANCZOS) for image in images]
    else:
        images = [ImageOps.fit(image, images[0].size, Image.Resampling.LANCZOS) for image in images]
    return torch.from_numpy(np.stack([np.asarray(image, dtype=np.float32) / 255 for image in images]))


def to_jpeg(images: torch.Tensor) -> bytes:
    """The first image of a batch, small enough for the API."""
    pixels = (images[0, :, :, :3].cpu().numpy() * 255).clip(0, 255).round().astype(np.uint8)
    image = Image.fromarray(pixels)
    image.thumbnail((1024, 1024))
    data = io.BytesIO()
    image.save(data, "JPEG", quality=92)
    return data.getvalue()
