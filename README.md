# ainimated

*pronounced "animated" — the AI is silent.*

The shorts studio: turns one true story into a vertical (1080x1920) pixel-art short film,
drawn entirely by code. An episode carries its own scene code; a small Python package —
`studio` — does the voice, timing, frame validation, upscaling, captions, sound and QA
around it.

Studio is **standalone and self-contained**. It has no API keys, no account and no
dependency on Nexus or any hosted service. The only model it uses is a local voice model
(Qwen3-TTS CustomVoice), which runs on your machine and costs nothing; the picture is
drawn by code. It runs offline once its dependencies are installed.

## Start here

Want your coding agent to walk you through it? Paste the prompt in
[`START_HERE.md`](START_HERE.md) into Claude Code (or another coding agent). It
clones this repo and raceway, interviews you about the story, models and look,
and runs a race for you. The prompt is editor-agnostic, but racing still needs
the Claude Code CLI and a Nexus account — see
[Racing models](#racing-models-on-the-studio-optional). For a film without
either, use the by-hand path in this README.

## Requirements

- Python 3.12+, [`uv`](https://docs.astral.sh/uv/), and `ffmpeg` on `PATH`
- For the voice: `uv sync --extra voice` pulls in `qwen-tts`, `soundfile`, `torch`
  and `faster-whisper`; `uv run studio setup` then downloads the ~4.5 GB model
  once. The model runs locally and costs $0. It defaults to Apple Silicon (`mps`);
  `studio voice --device cpu` runs it on other hardware. To pin a model revision,
  pass the same `--revision <commit>` to `studio setup` and `studio voice`. Without the
  extra, `studio voice --mock` gives a free stand-in voice and the whole pipeline still
  runs.

## Layout

```
studio/            the pipeline: Python package + `studio` CLI
  plan.py          schema of an episode's single planning file (plan.yaml)
  series.py        schema of a series (look, grid, palette, cast, sets)
  clock.py         plan + measured voice word timings -> build/clock.json (the only time source)
  voice.py         per-shot narration: mock stand-in or local TTS + word timings
  providers/       gateway providers (qwen_tts.py: Qwen3-TTS CustomVoice, 9 preset speakers)
  render.py        validates logical frames (180x320, one per film frame), 6x nearest upscale
  finish.py        burns captions, mixes sound, encodes episode.mp4
  captions.py      caption timing/wrapping; pixelfont.py: 5x7 bitmap font
  sound.py         cue synthesis, voice ducking, -14 LUFS loudnorm
  qa.py            format / motion / audio checks -> build/qa.json
  transcribe.py    faster-whisper word timings (optional `voice` extra)
  gateway.py, cache.py, ledger.py   the only path to model calls (dry-run, cache, ledger)
  cli.py           `studio setup | check | voice | clock | render | finish | qa | spend`
series/shorts/     the series: look contract, grid, palette, recurring cast and sets
episodes/000-smoke/ working reference episode: plan and scenes/render.py
raceway-pack/shorts/ task pack for the raceway harness (brief, gate, world with a studio copy)
skill/             the shorts-studio skill (symlinked to ~/.claude/skills/shorts-studio)
tests/             pytest suite for the pipeline
```

## Install and test

```sh
uv sync --extra voice                # full install: pipeline + local voice
uv run studio setup                  # fetch the voice model weights once (~4.5 GB)
uv run pytest
uv run ruff check studio tests
```

A plain `uv sync` installs the pipeline without the voice stack; `studio voice --mock`
still exercises every stage there.

## Make an episode

An episode is a folder `episodes/<name>/` with `script.md`, `sources.md`, `plan.yaml`, and
`scenes/` — scene code in any language. Run from the repo root:

```sh
uv run studio check  episodes/<name>                  # validate plan against series
uv run studio voice  episodes/<name>                  # real local TTS (free)
uv run studio voice  episodes/<name> --dry-run        # price/validate without the model
uv run studio voice  episodes/<name> --mock           # free stand-in voice
uv run studio clock  episodes/<name>                  # -> build/clock.json
# run episodes/<name>/scenes/ ... -> build/frames/*.png or build/logical.mp4 at 180x320
uv run studio render episodes/<name>                  # check grid + count, 6x nearest -> build/picture.mp4
uv run studio finish episodes/<name>                  # captions + sound -> episodes/<name>/episode.mp4
uv run studio qa     episodes/<name>                  # format / motion / audio; exits 1 on failure
```

`episodes/000-smoke/` is the reference: read its `plan.yaml` and `scenes/render.py`.

## Who does what

- **The agent (following the skill)** does the creative work: research, script, narration,
  `plan.yaml` (shots, pins, sound cues, voices, cast, sets), and the scene code that draws
  every frame. It may use any language or stack.
- **`studio`** does everything deterministic or mechanical: voice synthesis, the clock,
  frame-contract checks, nearest upscale and encode, captions, sound mix, QA numbers,
  caching and budget. It imposes format and timing, not aesthetics.
- **You** approve gates: script before drawing, film after watching.

Scene code reads `build/clock.json` and writes 180x320 frames, one per film frame, to
`build/frames/*.png` or `build/logical.mp4`. Never draw at 1080x1920; the pipeline upscales.

## Voices

`plan.yaml` has a `voices:` block; each entry picks one of nine preset speakers
(`vivian`, `serena`, `uncle_fu`, `dylan`, `eric`, `ryan`, `aiden`, `ono_anna`, `sohee`)
with an optional natural-language `instruct:`. Each shot names its `speaker:` (default
`narrator`). There is no fixed default speaker — the episode's author chooses.

## Racing models on the studio (optional)

Studio itself does not call any hosted model. To compare how different coding models
direct an episode, use the separate **raceway** harness
(https://github.com/harpreetsahota204/raceway) with the task pack in this repo.

Racing needs a little more than the studio does:

- the [Claude Code CLI](https://claude.com/claude-code) 2.1.281+ on `PATH`
  (`claude update` upgrades it). Every lane is a headless `claude -p` process,
  so this is independent of the editor or agent you drive the race from.
- a [Fireworks Nexus](https://fireworks.ai/) account, signed in with
  `nexus login`, with each model you want to race registered via
  `nexus claude on --model <id>` (check with `nexus claude status --json`).

Neither is needed for the studio itself.

```sh
cd ../raceway
uv run raceway doctor --task ../ainimated/raceway-pack/shorts
uv run raceway run "<idea>" --task ../ainimated/raceway-pack/shorts \
  --models 'model-a[1m],model-b[1m]' --budget 2 --yes
```

Raceway runs each model in a sandboxed lane seeded from `raceway-pack/shorts/world/` (a
copy of `studio/`, the demo series and the example episode), enforces a budget, and checks
each lane's `episode.mp4` with the studio QA. Raceway routes its model calls through
Nexus for routing and list-price spend metering.

### Make it your own

Copy `raceway-pack/shorts/` to your own folder and edit the copy — leave the
repo untouched. The main file to change is `world/series/demo/series.yaml`:
rewrite `look`, `lens`, `palette`, `cast` and `sets` for your own aesthetic,
but keep `grid: [180, 320]` and the series name `demo` (the brief and gate
expect it). You can also adjust `brief.md` wording, keeping its pipeline
commands and hard rules. Pass the copy with `--task path/to/your-pack`.

The race lanes use the free mock voice, so a race costs only the models' own
tokens.

When `studio/` changes, re-copy it into `raceway-pack/shorts/world/studio/` so the pack's
lanes run the current pipeline.
