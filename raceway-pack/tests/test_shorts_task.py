"""The shorts task pack, end to end: seed a workspace and pass its own gate.

This pack lives outside the raceway repo (in ainimated), so its smoke
test does too. If the example episode, its scene code, the gate or the brief
drifts out of sync, this fails. It runs ``uv sync`` and the full pipeline in a
temporary workspace (ffmpeg required) and never calls a model.

Run it from the raceway repo so its venv supplies the engine:

    cd ../raceway && uv run pytest ../ainimated/raceway-pack/tests
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml
from raceway import race
from raceway.task import load_task

PACK = Path(__file__).resolve().parents[1] / "shorts"


def _run(workspace: Path, *args: str) -> None:
    """Runs one pipeline command in the lane workspace, failing loudly on error."""
    subprocess.run(["uv", "run", *args], cwd=workspace, check=True, capture_output=True, text=True)


def _add_review_evidence(workspace: Path, *, blank: bool = False) -> None:
    """Adds the gate's required review artifacts from an already rendered frame.

    Uses ffmpeg rather than Pillow so the test runs in the raceway venv, which
    supplies the engine but not the lane's studio dependencies.

    Args:
        workspace: seeded lane workspace containing the example's rendered frames.
        blank: write flat placeholder images instead, to exercise integrity checks.
    """
    plan = yaml.safe_load((workspace / "episodes" / "race" / "plan.yaml").read_text())
    size = tuple(plan.get("size") or (1080, 1920))
    pins = [
        (shot["id"], index)
        for take in plan["takes"]
        for shot in take["shots"]
        for index, _ in enumerate(shot["pins"], 1)
    ]
    review = workspace / "episodes" / "race" / "build" / "review"
    source = workspace / "episodes" / "race" / "build" / "frames" / "00000.png"
    frames = sorted((workspace / "episodes" / "race" / "build" / "frames").glob("*.png"))

    def write(path: Path, origin: Path | None = None) -> None:
        """Writes one artifact, flat if ``blank`` was requested."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if blank:
            command = [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c=black:s={size[0]}x{size[1]}",
                "-frames:v",
                "1",
                str(path),
            ]
        else:
            command = [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(origin or source),
                "-vf",
                f"scale={size[0]}:{size[1]}:flags=neighbor",
                "-frames:v",
                "1",
                str(path),
            ]
        subprocess.run(command, check=True, capture_output=True)

    for name in ("poster.png", "overview.png", "sheet_00.png", "transitions/T1-T2-01.png"):
        write(review / name)
    manifest: list[str] = []
    for offset, (shot_id, index) in enumerate(pins):
        # Spread the stills across the film: consecutive frames can be identical
        # while a pose holds on twos, which would trip the duplicate check.
        frame = frames[(offset * len(frames)) // max(1, len(pins))]
        write(review / "pins" / f"{shot_id}-{index}.png", frame)
        manifest.append(f"{shot_id}.{index} frame 0")
    (review / "manifest.txt").write_text("\n".join(manifest) + "\n")


def test_shorts_gate_passes_on_a_valid_episode(tmp_path: Path) -> None:
    """The rendered example passes; missing or blank review evidence does not."""
    workspace = tmp_path / "ws"
    pack = load_task(PACK)
    config = race.RaceConfig(idea="the clockmaker's race", task=pack, models=("a", "b"))
    race.seed_workspace(config, workspace)
    shutil.copytree(workspace / "episodes" / "example", workspace / "episodes" / "race")

    _run(workspace, "studio", "voice", "episodes/race", "--mock")
    _run(workspace, "studio", "clock", "episodes/race")
    _run(workspace, "python", "episodes/race/scenes/render.py")
    _run(workspace, "studio", "render", "episodes/race")
    _run(workspace, "studio", "finish", "episodes/race")
    _add_review_evidence(workspace)

    result = race.gate(workspace, pack)
    assert result.passed, result.detail

    review = workspace / "episodes" / "race" / "build" / "review"
    shutil.rmtree(review)
    missing = race.gate(workspace, pack)
    assert not missing.passed
    assert "missing review evidence" in missing.detail

    _add_review_evidence(workspace, blank=True)
    blank = race.gate(workspace, pack)
    assert not blank.passed
    assert "is blank" in blank.detail

    _add_review_evidence(workspace)
    pin_stills = sorted((review / "pins").glob("*.png"))
    for still in pin_stills[1:]:
        shutil.copy(pin_stills[0], still)
    repeated = race.gate(workspace, pack)
    assert not repeated.passed
    assert "repeats the same still" in repeated.detail


def test_shorts_gate_requires_the_rendered_film(tmp_path: Path) -> None:
    """The example's text files alone fail: scene code and the QA-passing film are required."""
    workspace = tmp_path / "ws"
    pack = load_task(PACK)
    config = race.RaceConfig(idea="the clockmaker's race", task=pack, models=("a", "b"))
    race.seed_workspace(config, workspace)
    shutil.copytree(workspace / "episodes" / "example", workspace / "episodes" / "race")

    result = race.gate(workspace, pack)
    assert not result.passed
    assert "episode.mp4" in result.detail


def test_shorts_gate_fails_without_the_episode(tmp_path: Path) -> None:
    """An empty workspace fails every gate command with readable output."""
    pack = load_task(PACK)
    config = race.RaceConfig(idea="x", task=pack, models=("a", "b"))
    workspace = tmp_path / "ws"
    race.seed_workspace(config, workspace)

    result = race.gate(workspace, pack)
    assert not result.passed
    assert "missing or empty" in result.detail
