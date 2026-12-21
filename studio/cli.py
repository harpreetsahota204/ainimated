"""The ``studio`` command: how the agent and you drive the pipeline.

Commands:

- ``studio setup``: downloads the local voice model's weights once, so the
  first ``voice`` run does not wait for the download.
- ``studio check EPISODE``: validates ``plan.yaml`` against its series, no voice needed.
- ``studio voice EPISODE``: narrates each shot with the local Qwen3-TTS
  CustomVoice model and writes the voice WAV and word transcript to
  ``build/voice/``. Real synthesis is the default because the model is local
  and free; ``--dry-run`` prices the clips without running the model,
  ``--mock`` writes a free stand-in voice, ``--silent`` writes a silent
  narration track (score and sound effects only, no model needed), and
  ``--device cpu`` runs off Apple Silicon.
- ``studio clock EPISODE``: times the plan against the measured voice and
  writes ``build/clock.json``.
- ``studio render EPISODE``: validates the episode's logical frames
  (``build/frames/*.png`` or ``build/logical.mp4``), upscales nearest to the
  output size and encodes ``build/picture.mp4``.
- ``studio finish EPISODE``: burns captions and muxes the sound mix into
  ``<episode>/episode.mp4``.
- ``studio qa EPISODE``: runs the format/motion/audio checks on the finished
  film and writes ``build/qa.json``.
- ``studio review EPISODE``: measures craft — motion coherence, composition
  repetition, cadence and caption legibility — and writes review evidence plus
  ``build/review/report.md`` and ``review.json``.
- ``studio lookproof EPISODE``: tiles a few first-pass frames into one
  delivery-scale sheet and one phone-size sheet, for the visual check before
  the full render.
- ``studio music search|fetch``: finds CC0 audio on Openverse and downloads one
  track plus a ``CREDITS.md``. These and the one-time voice model fetch are the
  only commands that use the network; the film pipeline itself reads local files.
- ``studio spend EPISODE``: prints the episode's spend per stage from its ledger.

This CLI is the pipeline one episode at a time; to race models on making an
episode, see the separate ``raceway`` harness and its shorts task pack.

An episode is a folder under ``episodes/`` holding ``plan.yaml`` (plus its own
scene code, in any language, that draws logical-resolution frames); its series
lives under ``series/``. Model outputs (today, the local voice) go through the
gateway to the repo-wide ``cache/``; generated files go to ``<episode>/build/``.
The renderer itself is code and spends nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml
from pydantic import ValidationError

from studio.cache import Cache
from studio.clock import Clock, build_clock, load_clock
from studio.episode import Episode, EpisodeError, load_episode
from studio.finish import FinishError, finish
from studio.ledger import Ledger
from studio.lookproof import LookProofError, default_frames, lookproof_episode
from studio.music import MusicError, fetch_music, search_music
from studio.providers.base import ProviderError
from studio.providers.qwen_tts import MODEL_ID, QwenTTSProvider
from studio.qa import qa_video
from studio.render import RenderError, render
from studio.review import ReviewError, review_episode
from studio.voice import mock_voice, real_voice, silent_voice
from studio.words import load_words

# The package is installed in editable mode from the repo, so its parent is the repo root.
REPO_ROOT = Path(__file__).resolve().parents[1]
SERIES_ROOT = REPO_ROOT / "series"

# Default transcript location written by the voice stage.
DEFAULT_WORDS = Path("build/voice/words.json")


def _load_or_exit(root: Path) -> Episode:
    """Loads an episode and its series, exiting with a readable message on any problem.

    Args:
        root: the episode folder.

    Returns:
        The validated episode.
    """
    if not (root / "plan.yaml").exists():
        sys.exit(f"no plan.yaml in {root}")
    try:
        return load_episode(root, SERIES_ROOT)
    except ValidationError as error:
        # Pydantic's message names the field path, e.g. takes.0.shots.1.pins.
        sys.exit(f"{root}: plan or series is invalid:\n{error}")
    except yaml.YAMLError as error:
        sys.exit(f"{root}: plan or series is not valid YAML:\n{error}")
    except EpisodeError as error:
        sys.exit(f"{root}: {error}")


def cmd_setup(args: argparse.Namespace) -> None:
    """Downloads the local voice model's weights for later synthesis."""
    provider = QwenTTSProvider(revision=args.revision)
    try:
        snapshot = provider.download()
    except ProviderError as error:
        sys.exit(f"setup failed: {error}")
    revision = provider.revision or "the model's default revision"
    print(f"voice model ready: {MODEL_ID} ({revision})")
    print(f"weights: {snapshot}")
    print("next: uv run studio voice episodes/<name>  (add --dry-run to price only)")


def cmd_check(args: argparse.Namespace) -> None:
    """Validates the plan against its series and prints its shape."""
    plan = _load_or_exit(args.episode).plan
    shots = plan.shots()
    pins = sum(len(shot.pins) for shot in shots)
    budget = f"${plan.budget_usd:.2f}"
    print(f"ok: {len(plan.takes)} takes, {len(shots)} shots, {pins} pins, budget {budget}")


def _load_clock_or_exit(episode: Episode) -> Clock:
    """Loads ``build/clock.json`` for an episode, exiting with a readable message.

    Args:
        episode: the validated episode.

    Returns:
        The timed film.
    """
    path = episode.build / "clock.json"
    if not path.exists():
        sys.exit(f"no clock at {path}; run studio clock first")
    try:
        return load_clock(path)
    except ValueError as error:
        sys.exit(str(error))


def cmd_voice(args: argparse.Namespace) -> None:
    """Writes the voice WAV and word transcript to ``build/voice/``.

    The routes are the real local model (default), ``--dry-run`` (price only),
    ``--mock`` (free audible stand-in for tests and races) and ``--silent``
    (no narration: score and sound effects only, no model needed).
    """
    routes = [flag for flag, on in (("--mock", args.mock), ("--silent", args.silent)) if on]
    if len(routes) > 1:
        sys.exit(f"choose one route: {' or '.join(routes)}, or the real voice (default)")
    if routes and (args.dry_run or args.spend):
        sys.exit(f"{routes[0]} cannot be combined with --dry-run or --spend; choose one route")
    if args.dry_run and args.spend:
        sys.exit("--dry-run and --spend contradict each other; real voice is the default")
    episode = _load_or_exit(args.episode)
    voice_dir = episode.build / "voice"
    if args.mock or args.silent:
        voice_path = voice_dir / "voice.wav"
        words_path = voice_dir / "words.json"
        try:
            if args.silent:
                stand_in = silent_voice(episode.plan, voice_path, words_path)
            else:
                stand_in = mock_voice(episode.plan, voice_path, words_path)
        except ValueError as error:
            sys.exit(f"voice failed: {error}")
        label = "silent" if args.silent else "mock"
        print(
            f"wrote {stand_in.voice_path} ({label}): {stand_in.words} words, "
            f"{stand_in.duration_seconds:.2f} s"
        )
        if args.silent:
            print("no narration: the film carries the score and sound effects only")
        return
    try:
        real = real_voice(
            episode.plan,
            Cache(REPO_ROOT / "cache"),
            Ledger(episode.root / "ledger.jsonl"),
            QwenTTSProvider(device=args.device, revision=args.revision),
            spend=not args.dry_run,
            words_path=voice_dir / "words.json",
            voice_path=voice_dir / "voice.wav",
            asr_model=args.asr_model,
        )
    except (ValueError, ProviderError, ImportError) as error:
        sys.exit(f"voice failed: {error}")
    if real.dry_run:
        print(
            f"dry run: {real.shots} voice clips would be synthesized with "
            f"{', '.join(real.speakers)} (local model, $0); "
            "run without --dry-run to synthesize"
        )
        return
    print(
        f"wrote {real.voice_path}: {real.shots} shots, voices {', '.join(real.speakers)}, "
        f"{real.duration_seconds:.2f} s; transcript {real.words_path}"
    )


def cmd_clock(args: argparse.Namespace) -> None:
    """Builds ``build/clock.json`` from the plan and the voice transcript."""
    plan = _load_or_exit(args.episode).plan
    words_path = args.words or args.episode / DEFAULT_WORDS
    if not words_path.exists():
        sys.exit(f"no voice transcript at {words_path}; record or synthesize the voice first")

    try:
        clock = build_clock(plan, load_words(words_path))
    except ValueError as error:
        # Covers ClockError (plan and voice disagree) and malformed transcript JSON.
        sys.exit(f"clock failed: {error}")

    out = args.episode / "build" / "clock.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(clock.to_json(), indent=2))

    seconds = clock.duration_frames / clock.fps
    print(
        f"wrote {out}: {seconds:.2f} s, {clock.duration_frames} frames, "
        f"{clock.match_ratio:.0%} of words heard verbatim"
    )
    for warning in clock.warnings:
        print(f"warning: {warning}")


def cmd_render(args: argparse.Namespace) -> None:
    """Encodes the episode's logical frames into ``build/picture.mp4``."""
    episode = _load_or_exit(args.episode)
    clock = _load_clock_or_exit(episode)
    try:
        result = render(episode, clock)
    except RenderError as error:
        sys.exit(f"render failed: {error}")
    print(
        f"wrote {result.path}: {result.frames} frames, logical {result.logical[0]}x"
        f"{result.logical[1]} -> {result.size[0]}x{result.size[1]} (x{result.scale}), "
        f"{result.fps} fps"
    )


def cmd_finish(args: argparse.Namespace) -> None:
    """Burns captions and muxes the sound mix into ``<episode>/episode.mp4``."""
    episode = _load_or_exit(args.episode)
    clock = _load_clock_or_exit(episode)
    words_path = args.words or episode.root / DEFAULT_WORDS
    if not words_path.exists():
        sys.exit(f"no voice transcript at {words_path}; run studio voice first")
    try:
        heard = load_words(words_path)
        result = finish(episode, clock, heard, episode.build / "voice" / "voice.wav")
    except (FinishError, ValueError) as error:
        sys.exit(f"finish failed: {error}")
    print(
        f"wrote {result.path}: {result.captions} captions, "
        f"mix {result.mix.mix_path} ({result.mix.duration_seconds:.2f} s)"
    )


def cmd_qa(args: argparse.Namespace) -> None:
    """Runs format, motion and audio checks on the finished film."""
    episode = _load_or_exit(args.episode)
    clock = _load_clock_or_exit(episode)
    video = args.video or episode.root / "episode.mp4"
    if not video.exists():
        sys.exit(f"no film at {video}; run studio finish first")
    try:
        report = qa_video(
            video,
            fps=clock.fps,
            size=episode.plan.size,
            duration_frames=clock.duration_frames,
        )
    except (ValueError, RuntimeError) as error:
        sys.exit(f"qa failed: {error}")
    out = episode.build / "qa.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report.to_json(), indent=2))

    fmt, motion, audio = report.format, report.motion, report.audio
    print(
        f"format: {fmt.width}x{fmt.height} {fmt.fps:.2f} fps {fmt.duration:.2f} s "
        f"audio={'yes' if fmt.has_audio else 'no'} -> {'pass' if fmt.passed else 'FAIL'}"
    )
    print(
        f"motion: {motion.frames} frames, median step {motion.median_step:.2f}, "
        f"{len(motion.frozen)} frozen, {len(motion.flashes)} flashes, "
        f"{len(motion.cuts)} cuts -> {'pass' if motion.passed else 'FAIL'}"
    )
    if audio is not None:
        lufs = "n/a" if audio.lufs is None else f"{audio.lufs:.1f}"
        peak = "n/a" if audio.true_peak is None else f"{audio.true_peak:.1f}"
        print(
            f"audio: {lufs} LUFS, true peak {peak} dBTP -> "
            f"{'pass' if audio.passed else 'FAIL'}"
        )
    print(f"wrote {out}: {'pass' if report.passed else 'FAIL'}")
    if not report.passed:
        sys.exit(1)


def cmd_lookproof(args: argparse.Namespace) -> None:
    """Tiles a few first-pass frames for the pre-render visual check."""
    episode = _load_or_exit(args.episode)
    clock = _load_clock_or_exit(episode)
    if args.list:
        print(" ".join(str(frame) for frame in default_frames(clock)))
        return
    frames = None
    if args.frames:
        try:
            frames = [int(part) for part in args.frames.split(",") if part.strip()]
        except ValueError:
            sys.exit("--frames must be comma-separated frame numbers")
    try:
        result = lookproof_episode(episode, clock, frames)
    except (LookProofError, OSError, ValueError) as error:
        sys.exit(f"look proof failed: {error}")
    print(f"frames: {', '.join(str(frame) for frame in result.frames)}")
    print(f"full: {result.full_path}")
    print(f"phone: {result.phone_path}")
    print(f"checklist: {result.readme_path}")


def cmd_review(args: argparse.Namespace) -> None:
    """Measures craft, writes review evidence, and exits nonzero on a failure."""
    episode = _load_or_exit(args.episode)
    clock = _load_clock_or_exit(episode)
    try:
        result = review_episode(episode, clock)
    except (ReviewError, OSError, RuntimeError, ValueError) as error:
        sys.exit(f"review failed: {error}")
    report = result.report
    print(
        f"review: {len(report.findings)} checks, {len(report.failures)} failed, "
        f"{len(report.warnings)} warnings"
    )
    for finding in report.failures:
        print(f"FAIL {finding.check}: {finding.detail}")
    for finding in report.warnings:
        print(f"WARN {finding.check}: {finding.detail}")
    print(f"evidence: {result.report_path}")
    if report.failures or (args.strict and report.warnings):
        sys.exit(1)


def cmd_music_search(args: argparse.Namespace) -> None:
    """Prints CC0 tracks from Openverse for a query."""
    try:
        tracks = search_music(args.query, min_seconds=args.min_seconds, limit=args.limit)
    except MusicError as error:
        sys.exit(f"music search failed: {error}")
    if not tracks:
        print("no CC0 tracks matched; try a broader query or a lower --min-seconds")
        return
    for track in tracks:
        print(f"{track.duration_label:>6}  {track.title} — {track.creator} [{track.source}]")
        print(f"        id {track.id}")
    print("next: uv run studio music fetch <id> --out episodes/<name>/assets/music")


def cmd_music_fetch(args: argparse.Namespace) -> None:
    """Downloads one CC0 track and writes its credits beside it."""
    try:
        result = fetch_music(args.track_id, args.out)
    except MusicError as error:
        sys.exit(f"music fetch failed: {error}")
    print(f"wrote {result.path}")
    print(f"credits: {result.credits_path}")
    print(f"next: point plan.yaml's music.track at {result.path.name} (episode-relative)")


def cmd_spend(args: argparse.Namespace) -> None:
    """Prints spend per stage and the total against the plan's budget."""
    plan = _load_or_exit(args.episode).plan
    ledger = Ledger(args.episode / "ledger.jsonl")
    for stage, total in sorted(ledger.spend_by_stage().items()):
        print(f"{stage:<12} ${total:.2f}")
    print(f"{'total':<12} ${ledger.spent_usd():.2f} of ${plan.budget_usd:.2f}")


def build_parser() -> argparse.ArgumentParser:
    """Returns the argument parser for every ``studio`` subcommand."""
    parser = argparse.ArgumentParser(prog="studio", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(required=True, dest="command")

    setup = commands.add_parser("setup", help="download the local voice model's weights")
    setup.add_argument(
        "--revision",
        help="Hugging Face commit, branch or tag to fetch (default: model's default revision)",
    )
    setup.set_defaults(handler=cmd_setup)

    check = commands.add_parser("check", help="validate an episode's plan.yaml")
    check.add_argument("episode", type=Path)
    check.set_defaults(handler=cmd_check)

    voice = commands.add_parser(
        "voice", help="write the narration (or silent) WAV and transcript"
    )
    voice.add_argument("episode", type=Path)
    voice.add_argument(
        "--mock", action="store_true", help="use the deterministic stand-in voice"
    )
    voice.add_argument(
        "--silent",
        action="store_true",
        help="no narration: a silent voice track, so the film is score and sound effects only",
    )
    voice.add_argument(
        "--dry-run",
        action="store_true",
        help="price the voice clips without running the local model",
    )
    voice.add_argument(
        "--spend",
        action="store_true",
        help="deprecated: real synthesis is already the default",
    )
    voice.add_argument(
        "--device",
        choices=("mps", "cpu"),
        default="mps",
        help="torch device for the local model (default: mps; use cpu off Apple Silicon)",
    )
    voice.add_argument(
        "--revision",
        help="Hugging Face commit, branch or tag to load (default: model's default revision)",
    )
    voice.add_argument(
        "--asr-model",
        default="small",
        help="faster-whisper model for word timings (default: small)",
    )
    voice.set_defaults(handler=cmd_voice)

    clock = commands.add_parser("clock", help="time the plan against the voice")
    clock.add_argument("episode", type=Path)
    clock.add_argument("--words", type=Path, help=f"transcript (default: EPISODE/{DEFAULT_WORDS})")
    clock.set_defaults(handler=cmd_clock)

    render_cmd = commands.add_parser("render", help="upscale logical frames into picture.mp4")
    render_cmd.add_argument("episode", type=Path)
    render_cmd.set_defaults(handler=cmd_render)

    finish_cmd = commands.add_parser("finish", help="burn captions and mux sound into episode.mp4")
    finish_cmd.add_argument("episode", type=Path)
    finish_cmd.add_argument(
        "--words", type=Path, help=f"transcript (default: EPISODE/{DEFAULT_WORDS})"
    )
    finish_cmd.set_defaults(handler=cmd_finish)

    qa_cmd = commands.add_parser("qa", help="check the finished film and write build/qa.json")
    qa_cmd.add_argument("episode", type=Path)
    qa_cmd.add_argument("--video", type=Path, help="film to check (default: EPISODE/episode.mp4)")
    qa_cmd.set_defaults(handler=cmd_qa)

    lookproof_cmd = commands.add_parser(
        "lookproof", help="tile a few frames for the visual check before the full render"
    )
    lookproof_cmd.add_argument("episode", type=Path)
    lookproof_cmd.add_argument(
        "--frames",
        help="comma-separated frame numbers (default: frame 0, four spread pins, last frame)",
    )
    lookproof_cmd.add_argument(
        "--list",
        action="store_true",
        help="print the default proof frame numbers and exit",
    )
    lookproof_cmd.set_defaults(handler=cmd_lookproof)

    review_cmd = commands.add_parser(
        "review", help="measure craft and write review evidence to build/review"
    )
    review_cmd.add_argument("episode", type=Path)
    review_cmd.add_argument(
        "--strict",
        action="store_true",
        help="exit nonzero on warnings as well as failures",
    )
    review_cmd.set_defaults(handler=cmd_review)

    music = commands.add_parser("music", help="find and fetch a CC0 music bed (network)")
    music_commands = music.add_subparsers(required=True, dest="music_command")
    search = music_commands.add_parser("search", help="search Openverse for CC0 audio")
    search.add_argument("query", help="free-text search, e.g. 'cinematic ambient'")
    search.add_argument(
        "--min-seconds",
        type=float,
        default=0.0,
        help="drop tracks shorter than this, so the bed can cover the film",
    )
    search.add_argument("--limit", type=int, default=5, help="results to ask Openverse for")
    search.set_defaults(handler=cmd_music_search)
    fetch = music_commands.add_parser(
        "fetch", help="download one result and write CREDITS.md beside it"
    )
    fetch.add_argument("track_id", help="the id printed by 'music search'")
    fetch.add_argument(
        "--out",
        type=Path,
        required=True,
        help="folder for the track and CREDITS.md, e.g. episodes/<name>/assets/music",
    )
    fetch.set_defaults(handler=cmd_music_fetch)

    spend = commands.add_parser("spend", help="show spend per stage")
    spend.add_argument("episode", type=Path)
    spend.set_defaults(handler=cmd_spend)
    return parser


def main(argv: list[str] | None = None) -> None:
    """Runs the ``studio`` command line.

    Args:
        argv: arguments without the program name; defaults to ``sys.argv[1:]``.
    """
    args = build_parser().parse_args(argv)
    args.handler(args)
