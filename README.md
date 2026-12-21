# ainimated

*pronounced "animated" — the AI is silent.*

The shorts studio: turns one true story into a vertical (1080x1920) pixel-art short film,
drawn entirely by code. An episode carries its own scene code; a small Python package —
`studio` — does the voice, timing, frame validation, upscaling, captions, sound, review
and QA around it.

Studio is **standalone and self-contained**. It has no API keys, no account and no
dependency on Nexus or any hosted service. The only model it can use is a local voice
model (Qwen3-TTS CustomVoice), which runs on your machine and costs nothing; you may also
choose a film with no narration. The picture is drawn by code. Apart from the one-time
voice-model download and the optional `studio music search|fetch` step, it runs offline;
the music step only saves a local file.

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
- For narration, choose one:
  - **Local model (default):** `uv sync --extra voice` pulls in `qwen-tts`, `soundfile`,
    `torch` and `faster-whisper`; `uv run studio setup` then downloads the ~4.5 GB model
    once. The model runs locally and costs $0. It defaults to Apple Silicon (`mps`);
    `studio voice --device cpu` runs it on other hardware. To pin a model revision,
    pass the same `--revision <commit>` to `studio setup` and `studio voice`.
  - **No narration:** `studio voice --silent` needs no extra and no download. It writes a
    silent narration track, so the film is its score and sound effects; the plan's words
    still time the clock and burn as captions.

## Choose the voice

Before the voice stage, decide how the film speaks — your agent should ask, not assume:

- **Narrate with the local Qwen3-TTS model.** What a bare `studio voice` runs: free and
  on-device, but needs the `voice` extra and the one-time ~4.5 GB download above.
- **Make the film without narration.** Run `studio voice --silent`: the score and sound
  effects carry the film, and captions still appear. No model, no download.

`--mock` is neither choice: it is an audible per-word tone used by tests and races, so
every audio stage has a signal to check. The plan keeps a `voices:` block either way;
`--silent` ignores the speakers, because each shot's words are still the clock and the
caption text. The rest of the pipeline is identical.

## Choose the captions

The burned on-screen text has a size choice, and it is the user's, not the agent's:

- **`normal` (default):** the 5x7 pixel font at **42 px** cap height on a 1080x1920 film, up
  to six words per caption. Compact; leaves the art visible.
- **`large`:** the same font at **84 px**, up to three words per caption. Reads at arm's
  length and matches the look contract's hook size, at the cost of more lines and more of
  the frame covered.

Record it in `plan.yaml`:

```yaml
captions:
  size: large        # or normal
```

`studio finish` burns the chosen size (and the ASS copy follows it), and `studio review`
measures that size rather than assuming the default. Ask the user before the finish stage;
both options are valid finished films.

## Layout

```
studio/            the pipeline: Python package + `studio` CLI
  plan.py          schema of an episode's single planning file (plan.yaml)
  series.py        schema of a series (look, grid, palette, cast, sets)
  clock.py         plan + measured voice word timings -> build/clock.json (the only time source)
  voice.py         per-shot narration: local TTS, silent, or mock stand-in + word timings
  music.py         Openverse CC0 search/fetch (network; one-time asset step)
  providers/       gateway providers (qwen_tts.py: Qwen3-TTS CustomVoice, 9 preset speakers)
  render.py        validates logical frames (180x320, one per film frame), 6x nearest upscale
  finish.py        burns captions, mixes sound, encodes episode.mp4
  lookproof.py     tiles the early proof frames into full-scale and phone sheets
  captions.py      caption timing/wrapping; pixelfont.py: 5x7 bitmap font
  sound.py         cue synthesis, voice ducking, -14 LUFS loudnorm
  qa.py            format / motion / audio checks -> build/qa.json
  review.py        measured craft review (motion, cadence, composition, text) -> build/review
  transcribe.py    faster-whisper word timings (optional `voice` extra)
  gateway.py, cache.py, ledger.py   the only path to model calls (dry-run, cache, ledger)
  cli.py           `studio setup | check | voice | clock | lookproof | render | finish | review | qa | spend`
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

A plain `uv sync` installs the pipeline without the voice stack. There,
`studio voice --silent` makes the film with score and sound effects only, and
`studio voice --mock` (an audible tone) still exercises every stage.

## Make an episode

An episode is a folder `episodes/<name>/` with `script.md`, `sources.md`, `plan.yaml`, and
`scenes/` — scene code in any language. Run from the repo root:

```sh
uv run studio check  episodes/<name>                  # validate plan against series
uv run studio voice  episodes/<name>                  # real local TTS (free)
uv run studio voice  episodes/<name> --silent         # no narration: score + sound effects
uv run studio voice  episodes/<name> --dry-run        # price/validate without the model
uv run studio voice  episodes/<name> --mock           # audible stand-in (tests, races)
uv run studio clock  episodes/<name>                  # -> build/clock.json
# render the proof frames (frame 0, spread pins, last) -> build/frames/*.png
uv run studio lookproof episodes/<name>               # full + 360 px sheets; inspect before the full render
# render every frame -> build/frames/*.png or build/logical.mp4 at 180x320
uv run studio render episodes/<name>                  # check grid + count, 6x nearest -> build/picture.mp4
uv run studio finish episodes/<name>                  # captions + sound -> episodes/<name>/episode.mp4
uv run studio review episodes/<name>                  # craft evidence + report -> build/review
uv run studio qa     episodes/<name>                  # format / motion / audio; exits 1 on failure
```

`episodes/000-smoke/` is the reference: read its `plan.yaml` and `scenes/render.py`.

## Look proof

Before rendering every frame, `studio lookproof episodes/<name>` tiles frame 0, a settled pin
from up to four spread shots and the last frame into a delivery-scale sheet and a 360 px phone
sheet, with a checklist at `build/lookproof/lookproof.md`. Read both sheets and answer the
checklist (focus, read, action, ambient motion, text protection, identity, joins); fix the
scene code and re-run. Scene code must be able to render a single frame or a short frame list.
This is the cheapest place to catch an aesthetic problem: one image read, before the full
render. `--list` prints the default proof frames; `--frames 0,120,300` overrides them.

## Review

`studio qa` proves the film is technically valid; `studio review` asks whether it reads.
It is deterministic and offline — measurements plus retained stills, not opinions:

```sh
uv run studio review episodes/<name>            # writes build/review/report.md
uv run studio review episodes/<name> --strict   # exit 1 on warnings too
```

It writes `poster.png`, one still per pin, contact sheets with `manifest.txt`, an
`overview.png` rhythm sheet and transition strips, all under `build/review/`, for the agent
and the human to inspect. The checks:

- **Motion:** coherent movement vs high-frequency churn (animated dither/redrawing), the
  share of shots that redraw most of the frame, and a film with no motion at all.
- **Cadence:** long pin gaps and overlong shots.
- **Composition:** near-duplicate pin stills, reported rather than failed (callbacks are
  legitimate).
- **Captions:** overflow past the safe margin, contrast against the pixels behind the text,
  delivered cap height, and whether the opening carries text.

Failures exit nonzero; warnings are advisory unless `--strict`. Read `report.md` and the
sheets, fix the failures, then run the independent critic in `skill/references/qa.md`
before the human watch. The report is the floor, not the verdict.

## Who does what

- **The agent (following the skill)** does the creative work: research, script, narration,
  `plan.yaml` (shots, pins, sound cues, voices, cast, sets), and the scene code that draws
  every frame. It may use any language or stack.
- **`studio`** does everything deterministic or mechanical: voice synthesis, the clock,
  frame-contract checks, nearest upscale and encode, captions, sound mix, review evidence
  and measurements, QA numbers, caching and budget. It imposes format, timing and measured
  craft floors, not aesthetics.
- **You** approve gates and choices: the script before drawing, the voice route (local
  model or no narration) and caption size before the voice/finish stages, and the film
  after watching.

Scene code reads `build/clock.json` and writes 180x320 frames, one per film frame, to
`build/frames/*.png` or `build/logical.mp4`. Never draw at 1080x1920; the pipeline upscales.

## Voices

`plan.yaml` has a `voices:` block; each entry picks one of nine preset speakers
(`vivian`, `serena`, `uncle_fu`, `dylan`, `eric`, `ryan`, `aiden`, `ono_anna`, `sohee`)
with an optional natural-language `instruct:`. Each shot names its `speaker:` (default
`narrator`). There is no fixed default speaker — the episode's author chooses.

The `voices:` block is part of the plan even when you chose no narration
(`studio voice --silent`); the silent route ignores the speakers but keeps each shot's
words for the clock and the captions.

## Music

By default the film's bed is the synthesized synthwave score (`studio/sound.py`), so an
episode needs nothing else and the pipeline never touches the network. To use a real
track instead, fetch a CC0 one once:

```sh
uv run studio music search "cinematic ambient" --min-seconds 60 --limit 5
uv run studio music fetch <id> --out episodes/<name>/assets/music
```

`search` queries [Openverse](https://api.openverse.org/); only CC0 results are accepted,
so the finished film needs no attribution. Anonymous search is limited to **10 requests a
day** — set `OPENVERSE_TOKEN` to an Openverse OAuth token for more. Track downloads come
from the provider's CDN, not from Openverse. `fetch` writes the audio and a `CREDITS.md`
(title, creator, license URL, source, Openverse id) into the folder.

Then declare the track in `plan.yaml`:

```yaml
music:
  track: assets/music/<file>.mp3   # relative to the episode folder
  gain_db: -20                     # bed level under the voice
  loop: true                       # repeat with a crossfade if shorter than the film
  fade_in: 1.0
  fade_out: 2.0
```

`studio finish` mixes the track with the same voice ducking and cue carving as the
synthesized score; it is trimmed to the clock or looped with a short crossfade. With no
`music:` block the synth bed is used, so existing episodes and every race lane keep
working offline. Apart from this step and the one-time voice model download, the toolkit
is offline: never make `render`, `finish` or `qa` depend on the network.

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
