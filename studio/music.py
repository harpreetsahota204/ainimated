"""Find and download a CC0 music bed from Openverse, with a credits file.

The film pipeline never touches the network: ``studio.sound.mix_sound`` reads a
local file. These functions back the one-time ``studio music search`` and
``studio music fetch`` commands, which locate a bed and save it beside the
episode. Only CC0 results are accepted, so the finished film can be published
without an attribution obligation (``CREDITS.md`` records provenance anyway).

Anonymous Openverse search is limited to 10 requests a day; set
``OPENVERSE_TOKEN`` to an Openverse OAuth token for more. Track downloads come
from the provider's CDN, not from Openverse, so they do not count against that
search limit.

Entry points: ``search_music`` and ``fetch_music``, called by ``studio music``
(``studio.cli``).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

SEARCH_URL = "https://api.openverse.org/v1/audio/"
DETAIL_URL = "https://api.openverse.org/v1/audio/{track_id}/"

# A generic client name: no account or personal detail goes to Openverse.
USER_AGENT = "ainimated-studio/0.1"
LICENSE = "cc0"
TIMEOUT_SECONDS = 30
# A music bed for a short film is a few megabytes; this stops a runaway download.
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024
# The provider's CDN file is preferred, but some results only name a type.
DEFAULT_EXTENSION = "mp3"

Downloader = Callable[[str, Path], None]


class MusicError(ValueError):
    """Raised when a search, a detail lookup or a download fails."""


@dataclass(frozen=True)
class Track:
    """One CC0 audio result from Openverse.

    Attributes:
        id: Openverse's stable audio id, the argument to ``fetch_music``.
        title: the track title as the provider lists it.
        creator: who made it, or ``"unknown"``.
        duration_seconds: length in seconds.
        source: the provider, e.g. ``freesound``.
        url: the direct audio file URL on the provider's CDN.
        license: always ``cc0`` for an accepted result.
        license_url: the CC0 deed, for the credits file.
        landing_url: the provider's page for the track, if it supplied one.
    """

    id: str
    title: str
    creator: str
    duration_seconds: float
    source: str
    url: str
    license: str
    license_url: str
    landing_url: str | None

    @property
    def duration_label(self) -> str:
        """Returns the duration as ``m:ss`` for the search table."""
        total = round(self.duration_seconds)
        return f"{total // 60}:{total % 60:02d}"

    def to_json(self) -> dict[str, object]:
        """Returns the track as plain JSON-ready data."""
        return asdict(self)


@dataclass(frozen=True)
class FetchedTrack:
    """What a fetch wrote.

    Attributes:
        track: the fetched result.
        path: the downloaded audio file.
        credits_path: the ``CREDITS.md`` recording the track's provenance.
    """

    track: Track
    path: Path
    credits_path: Path

    def to_json(self) -> dict[str, object]:
        """Returns the result as plain JSON-ready data with string paths."""
        data = asdict(self)
        data["path"] = str(self.path)
        data["credits_path"] = str(self.credits_path)
        data["track"] = self.track.to_json()
        return data


def search_music(
    query: str,
    *,
    min_seconds: float = 0.0,
    limit: int = 5,
    token: str | None = None,
) -> list[Track]:
    """Searches Openverse for CC0 audio and filters the results.

    Args:
        query: free-text search, e.g. ``"cinematic ambient"``.
        min_seconds: drop tracks shorter than this, so the bed can cover a film.
        limit: how many results to ask for.
        token: Openverse OAuth token; defaults to ``OPENVERSE_TOKEN``.

    Returns:
        Matching tracks in Openverse's order (possibly empty).

    Raises:
        MusicError: the request fails, the response is not JSON, or ``limit`` is
            not positive.
    """
    if limit < 1:
        raise MusicError("limit must be at least 1")
    params = {"q": query, "license": LICENSE, "page_size": str(limit)}
    payload = _json(_get(SEARCH_URL, params, token or _token()))
    results = payload.get("results")
    if not isinstance(results, list):
        raise MusicError("Openverse response has no results list")
    tracks: list[Track] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        track = _track_from(item)
        if track is not None and track.duration_seconds >= min_seconds:
            tracks.append(track)
    return tracks


def fetch_music(
    track_id: str,
    out_dir: Path,
    *,
    token: str | None = None,
    downloader: Downloader | None = None,
) -> FetchedTrack:
    """Downloads one CC0 track and appends its provenance to ``CREDITS.md``.

    Args:
        track_id: Openverse's audio id, as printed by ``search_music``.
        out_dir: folder for the audio file and ``CREDITS.md``; created if missing.
        token: Openverse OAuth token for the detail lookup.
        downloader: optional ``(url, path) -> None`` override (tests use it).

    Returns:
        The fetched track and the files written.

    Raises:
        MusicError: the lookup fails, the result is not CC0, or the download fails.
    """
    detail_url = DETAIL_URL.format(track_id=quote(track_id, safe=""))
    payload = _json(_get(detail_url, None, token or _token()))
    track = _track_from(payload)
    if track is None:
        raise MusicError(f"track {track_id!r} is not a usable CC0 result")

    out_dir.mkdir(parents=True, exist_ok=True)
    extension = _extension(track, payload)
    name = f"{_slug(track.title)}-{track.id[:8]}.{extension}"
    path = out_dir / name
    (downloader or _download)(track.url, path)
    credits_path = out_dir / "CREDITS.md"
    _append_credit(credits_path, track, path.name)
    return FetchedTrack(track, path, credits_path)


def _token() -> str | None:
    """Returns the OAuth token from the environment, if the user set one."""
    return os.environ.get("OPENVERSE_TOKEN") or None


def _get(url: str, params: dict[str, str] | None, token: str | None) -> bytes:
    """Makes one Openverse request and returns the response body.

    Args:
        url: endpoint.
        params: query parameters, or None.
        token: OAuth token, or None for anonymous access.

    Returns:
        The response bytes.

    Raises:
        MusicError: the request fails.
    """
    if params:
        url = f"{url}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (https only)
            return response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise MusicError(f"Openverse request failed: {error}") from error


def _json(body: bytes) -> dict[str, object]:
    """Parses an Openverse response, turning bad JSON into a MusicError.

    Args:
        body: the response bytes.

    Returns:
        The decoded JSON object.

    Raises:
        MusicError: the body is not a JSON object.
    """
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise MusicError("Openverse returned invalid JSON") from error
    if not isinstance(payload, dict):
        raise MusicError("Openverse returned an unexpected JSON shape")
    return payload


def _track_from(item: dict[str, object]) -> Track | None:
    """Builds a Track from one Openverse result, or None when it is unusable.

    The license is checked here as well as in the query, so a provider's bad
    metadata can never smuggle a non-CC0 track into a film.

    Args:
        item: one result object.

    Returns:
        The track, or None if the result is not CC0 or has no audio URL.

    Raises:
        MusicError: the result is CC0 but has no id.
    """
    license_id = str(item.get("license") or "").lower()
    url = item.get("url")
    if license_id != LICENSE or not isinstance(url, str):
        return None
    if urlparse(url).scheme not in ("http", "https"):
        return None
    track_id = item.get("id")
    if not isinstance(track_id, str) or not track_id:
        raise MusicError("Openverse result has no id")
    duration = item.get("duration")
    seconds = float(duration) / 1000.0 if isinstance(duration, (int, float)) else 0.0
    landing = item.get("foreign_landing_url")
    return Track(
        id=track_id,
        title=str(item.get("title") or "untitled"),
        creator=str(item.get("creator") or "unknown"),
        duration_seconds=round(seconds, 3),
        source=str(item.get("source") or "unknown"),
        url=url,
        license=license_id,
        license_url=str(item.get("license_url") or "https://creativecommons.org/publicdomain/zero/1.0/"),
        landing_url=str(landing) if isinstance(landing, str) else None,
    )


def _extension(track: Track, payload: dict[str, object]) -> str:
    """Returns a safe file extension from the result's type or URL.

    Args:
        track: the fetched track.
        payload: the raw detail object (it carries ``filetype``).

    Returns:
        A lowercase alphanumeric extension without a dot.
    """
    filetype = payload.get("filetype")
    if isinstance(filetype, str) and filetype.isalnum():
        return filetype.lower()
    suffix = Path(urlparse(track.url).path).suffix.lstrip(".").lower()
    return suffix if suffix.isalnum() else DEFAULT_EXTENSION


def _slug(text: str, limit: int = 60) -> str:
    """Turns a title into a short, filesystem-safe name stem.

    Args:
        text: the track title.
        limit: maximum length of the stem.

    Returns:
        Lowercase words joined by hyphens; ``track`` when nothing survives.
    """
    stem = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (stem[:limit].rstrip("-") or "track")


def _download(url: str, path: Path) -> None:
    """Streams an audio file to disk with a size cap.

    No Openverse token is sent: the URL is the provider's CDN, a third party
    that has no business seeing the user's Openverse credentials.

    Args:
        url: the provider's direct file URL.
        path: destination file; parent folders are created.

    Raises:
        MusicError: the URL is not HTTP(S), the file is too large, or the
            transfer fails. A partial file is removed.
    """
    if urlparse(url).scheme not in ("http", "https"):
        raise MusicError(f"refusing to download a non-HTTP URL: {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            declared = response.headers.get("Content-Length")
            if declared is not None and declared.isdigit() and int(declared) > MAX_DOWNLOAD_BYTES:
                raise MusicError(
                    f"track is larger than {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB"
                )
            total = 0
            with path.open("wb") as destination:
                while chunk := response.read(64 * 1024):
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise MusicError(
                            f"track is larger than {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB"
                        )
                    destination.write(chunk)
    except MusicError:
        path.unlink(missing_ok=True)
        raise
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        path.unlink(missing_ok=True)
        raise MusicError(f"download failed: {error}") from error
    if not path.is_file() or path.stat().st_size == 0:
        path.unlink(missing_ok=True)
        raise MusicError("download produced an empty file")


def _append_credit(path: Path, track: Track, filename: str) -> None:
    """Appends one track's provenance to ``CREDITS.md``, once.

    Args:
        path: the credits file; created with a short header if missing.
        track: the fetched track.
        filename: the audio file's name, as written beside the credits.
    """
    heading = f"## {track.title}"
    marker = f"- Openverse ID: `{track.id}`"
    existing = path.read_text() if path.is_file() else ""
    if marker in existing:
        return
    if not path.is_file():
        path.write_text(
            "# Music credits\n\n"
            "Every track here is CC0 (public-domain dedication): no attribution is\n"
            "required, but its provenance is recorded so the film can be traced.\n"
        )
    source = track.source.title()
    if track.landing_url:
        source = f"[{source}]({track.landing_url})"
    lines = [
        "",
        heading,
        "",
        f"- File: `{filename}`",
        f"- Creator: {track.creator}",
        f"- License: [CC0 1.0]({track.license_url})",
        f"- Source: {source}",
        f"- Openverse ID: `{track.id}`",
        "",
    ]
    with path.open("a") as credits:
        credits.write("\n".join(lines))
