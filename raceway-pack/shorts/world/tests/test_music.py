"""Tests the Openverse music step offline: search parsing, fetch, credits, CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio import cli, music
from studio.music import FetchedTrack, MusicError, fetch_music, search_music
from studio.plan import Plan
from studio.providers.base import JSONValue


def _result(**overrides: object) -> dict[str, object]:
    """Returns one Openverse audio result, with fields a test may override."""
    item: dict[str, object] = {
        "id": "6486614e-01f3-4fdc-8498-68fe70b4837d",
        "title": "Night Drive",
        "creator": "Elektrocell",
        "duration": 82_000,
        "source": "freesound",
        "url": "https://cdn.example.test/night-drive.mp3",
        "license": "cc0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "foreign_landing_url": "https://freesound.org/s/1/",
        "filetype": "mp3",
    }
    item.update(overrides)
    return item


def _payload(*results: dict[str, object]) -> bytes:
    """Returns a search body wrapping the given results."""
    return json.dumps({"results": list(results)}).encode()


def _detail(item: dict[str, object]) -> bytes:
    """Returns a detail body: the audio object itself."""
    return json.dumps(item).encode()


def test_search_asks_for_cc0_and_drops_short_and_non_cc0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The query carries the CC0 filter, and only long CC0 tracks come back."""
    seen: dict[str, object] = {}

    def fake_get(url: str, params: dict[str, str] | None, token: str | None) -> bytes:
        """Records the request and returns one good, one short and one BY track."""
        seen.update(url=url, params=params, token=token)
        return _payload(
            _result(),
            _result(id="short", duration=1000),
            _result(id="nc", license="by"),
        )

    monkeypatch.setattr(music, "_get", fake_get)

    tracks = search_music("night drive", min_seconds=30, limit=3)

    assert [track.id for track in tracks] == ["6486614e-01f3-4fdc-8498-68fe70b4837d"]
    assert seen["url"] == music.SEARCH_URL
    params = seen["params"]
    assert isinstance(params, dict)
    assert params["q"] == "night drive"
    assert params["license"] == "cc0"
    assert params["page_size"] == "3"
    assert tracks[0].duration_seconds == 82.0
    assert tracks[0].duration_label == "1:22"


def test_search_uses_the_openverse_token_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An OAuth token in ``OPENVERSE_TOKEN`` raises the anonymous search limit."""
    seen: dict[str, object] = {}

    def fake_get(url: str, params: dict[str, str] | None, token: str | None) -> bytes:
        """Records the token the search sent."""
        seen["token"] = token
        return _payload(_result())

    monkeypatch.setattr(music, "_get", fake_get)
    monkeypatch.setenv("OPENVERSE_TOKEN", "secret-token")

    search_music("ambient")

    assert seen["token"] == "secret-token"


def test_search_refuses_a_bad_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A non-positive limit fails before any request."""
    with pytest.raises(MusicError, match="limit must be at least 1"):
        search_music("ambient", limit=0)


def test_fetch_downloads_the_file_and_writes_credits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fetch writes the bytes under a safe name and records provenance once."""
    monkeypatch.setattr(music, "_get", lambda *args, **kwargs: _detail(_result()))
    downloaded: dict[str, Path] = {}

    def fake_download(url: str, path: Path) -> None:
        """Writes a stand-in MP3 and records where it went."""
        downloaded["path"] = path
        path.write_bytes(b"ID3-fake")

    result = fetch_music("6486614e", tmp_path, downloader=fake_download)

    assert result.path == downloaded["path"]
    assert result.path.name == "night-drive-6486614e.mp3"
    assert result.path.read_bytes() == b"ID3-fake"
    credits = result.credits_path.read_text()
    assert "## Night Drive" in credits
    assert "- Creator: Elektrocell" in credits
    assert "CC0 1.0" in credits
    assert "freesound.org/s/1/" in credits
    assert "6486614e-01f3-4fdc-8498-68fe70b4837d" in credits

    # Fetching the same track again does not duplicate its credit entry.
    fetch_music("6486614e", tmp_path, downloader=fake_download)
    assert result.credits_path.read_text().count("## Night Drive") == 1


def test_fetch_refuses_a_non_cc0_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A provider result that is not CC0 never reaches the disk."""
    monkeypatch.setattr(music, "_get", lambda *args, **kwargs: _detail(_result(license="by")))

    with pytest.raises(MusicError, match="not a usable CC0 result"):
        fetch_music("x", tmp_path, downloader=lambda *args: None)


def test_fetch_refuses_a_non_http_audio_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file:// URL is rejected rather than read from disk."""
    payload = _detail(_result(url="file:///etc/passwd"))
    monkeypatch.setattr(music, "_get", lambda *args, **kwargs: payload)

    with pytest.raises(MusicError, match="not a usable CC0 result"):
        fetch_music("x", tmp_path, downloader=lambda *args: None)


def test_download_never_sends_the_openverse_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The provider's CDN is a third party; the Openverse token stays home."""
    seen: dict[str, object] = {}

    class FakeResponse:
        """A one-chunk response object with a context manager."""

        headers: dict[str, str] = {}

        def read(self, size: int = -1) -> bytes:
            """Returns the track once, then EOF."""
            data = getattr(self, "_sent", False)
            self._sent = True
            return b"" if data else b"ID3"

        def __enter__(self) -> FakeResponse:
            """Returns self for the with statement."""
            return self

        def __exit__(self, *args: object) -> None:
            """Closes nothing; the fake holds no resource."""

    def fake_urlopen(request: object, timeout: int) -> FakeResponse:
        """Records the request's Authorization header."""
        seen["auth"] = request.get_header("Authorization")  # type: ignore[attr-defined]
        return FakeResponse()

    monkeypatch.setattr(music, "urlopen", fake_urlopen)
    music._download("https://cdn.example.test/track.mp3", tmp_path / "track.mp3")

    assert seen["auth"] is None
    assert (tmp_path / "track.mp3").read_bytes() == b"ID3"


def test_cli_search_prints_the_track_and_its_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The search handler prints duration, title, creator, source and id."""
    track = music.Track(
        id="abc123",
        title="Night Drive",
        creator="Elektrocell",
        duration_seconds=82.0,
        source="freesound",
        url="https://cdn.example.test/a.mp3",
        license="cc0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        landing_url=None,
    )
    monkeypatch.setattr(cli, "search_music", lambda *args, **kwargs: [track])

    cli.cmd_music_search(argparse.Namespace(query="ambient", min_seconds=0.0, limit=5))

    out = capsys.readouterr().out
    assert "1:22" in out and "Night Drive" in out and "Elektrocell" in out
    assert "id abc123" in out


def test_cli_fetch_reports_a_music_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failed fetch exits with the failure in the message."""
    monkeypatch.setattr(
        cli, "fetch_music", lambda *args, **kwargs: (_ for _ in ()).throw(MusicError("nope"))
    )

    with pytest.raises(SystemExit, match="music fetch failed: nope"):
        cli.cmd_music_fetch(argparse.Namespace(track_id="x", out=tmp_path))


def test_cli_fetch_prints_the_written_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The fetch handler names the track and credits files it wrote."""
    result = FetchedTrack(
        track=music.Track(
            id="x",
            title="T",
            creator="C",
            duration_seconds=1.0,
            source="freesound",
            url="https://cdn.example.test/t.mp3",
            license="cc0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            landing_url=None,
        ),
        path=tmp_path / "t.mp3",
        credits_path=tmp_path / "CREDITS.md",
    )
    monkeypatch.setattr(cli, "fetch_music", lambda *args, **kwargs: result)

    cli.cmd_music_fetch(argparse.Namespace(track_id="x", out=tmp_path))

    out = capsys.readouterr().out
    assert "t.mp3" in out and "CREDITS.md" in out


def test_music_parser_defaults() -> None:
    """The nested music subcommands parse without a handler call."""
    parser = cli.build_parser()
    search = parser.parse_args(["music", "search", "ambient", "--min-seconds", "30"])
    assert (search.query, search.min_seconds, search.limit) == ("ambient", 30.0, 5)
    fetch = parser.parse_args(["music", "fetch", "abc", "--out", "episodes/x/assets"])
    assert (fetch.track_id, str(fetch.out)) == ("abc", "episodes/x/assets")


def test_plan_music_defaults_and_relative_path(
    plan_data: dict[str, JSONValue],
) -> None:
    """A music block defaults to a -20 dB looped bed and stays inside the episode."""
    plan_data["music"] = {"track": "assets/music/bed.mp3"}
    plan = Plan.model_validate(plan_data)
    assert plan.music is not None
    assert (plan.music.gain_db, plan.music.loop) == (-20.0, True)
    assert (plan.music.fade_in, plan.music.fade_out) == (1.0, 2.0)

    plan_data["music"] = {"track": "../outside.mp3"}
    with pytest.raises(ValidationError, match="relative to the episode folder"):
        Plan.model_validate(plan_data)

    plan_data["music"] = {"track": "assets/music/bed.mp3", "gain_db": 6.0}
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_data)


def test_plan_without_music_uses_the_synth_bed(plan_data: dict[str, JSONValue]) -> None:
    """No music block means no external bed, keeping the offline default."""
    plan = Plan.model_validate(plan_data)
    assert plan.music is None
