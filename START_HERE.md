# Start here

Want to make a pixel-art short film with your coding agent — and race two models
on the same idea? Paste this prompt into Claude Code (or any coding agent that
can run shell commands and talk to you).

Racing needs three things beyond the studio itself: the Claude Code CLI
(2.1.281+) on your `PATH`, a Fireworks Nexus account, and at least one model
registered with Nexus. The CLI requirement is raceway's, not your editor's —
every race lane is a headless `claude -p` process — so it applies even when you
paste this prompt into Cursor, Windsurf or another agent. Without Nexus or the
CLI, skip the race: the by-hand studio path in the [README](README.md) makes a
film with local narration and needs neither.

```text
I want to race two or more AI coding models on making a pixel-art short film, using the ainimated studio and the raceway harness.

1. Set up. If they are not already present in my current directory, clone these two public repos side by side:
   - https://github.com/harpreetsahota204/ainimated
   - https://github.com/harpreetsahota204/raceway
   Then read ainimated/README.md, ainimated/START_HERE.md, raceway/README.md, and the task pack at ainimated/raceway-pack/shorts (brief.md, task.yaml, and world/series/demo/series.yaml). Treat ainimated/ and raceway/ as read-only references for this run — you may git pull updates, but don't edit them.

2. Check prerequisites: uv, ffmpeg, git, the Claude Code CLI 2.1.281+ (`claude --version`; run `claude update` if older — raceway runs each lane as a headless `claude -p`, whatever agent or editor you are using), and `nexus claude status --json`. If a model I want to race isn't registered, tell me the exact `nexus claude on --model <id>` command to run myself. Never spend money without my explicit go-ahead.

3. Interview me one topic at a time, waiting for my answer before asking the next:
   - which two (or more) models to race (model ids as registered with Nexus, e.g. kimi-latest[1m], glm-latest[1m])
   - the story or idea for the film (one sentence or a few; it must be a true story we can source)
   - how long the film should be (default 30 seconds)
   - the aesthetic: the look, palette, recurring cast and sets I want
   - the voice for the final film: narrate with the local Qwen3-TTS model (free,
     on-device, one-time ~4.5 GB download) or no narration at all (score and sound
     effects only). The race itself always uses the free mock voice either way.
   - the caption size for the final film: normal (42 px cap, up to six words per caption)
     or large (84 px, up to three words and more of the frame). Race lanes use normal.
   - the budget per lane and the total (default $2 per lane). Get an explicit yes from me before running anything that spends.

4. Make a custom pack. Copy ainimated/raceway-pack/shorts to a folder I own, e.g. ~/raceway-packs/<slug>/, and edit only that copy:
   - rewrite world/series/demo/series.yaml (look, lens, palette, cast, sets) to match my aesthetic. Keep grid: [180, 320] and keep the series name demo, because the pack's brief and gate expect it.
   - optionally adjust brief.md wording, but keep the pipeline commands and hard rules intact.

5. Validate without spending. From the raceway repo run:
   uv run raceway doctor --task <path-to-my-pack>
   Fix any "fix:" lines it prints, or tell me what I need to do.

6. Run the race. Raceway itself launches the racing agents — each model gets its own headless `claude -p` lane in a sandbox. Do NOT spawn subagents to do the racing yourself. From the raceway repo run:
   uv run raceway run "<the idea>" --task <path-to-my-pack> --models '<model-a>[1m],<model-b>[1m]' --budget <per-lane> --yes
   Add --var seconds=<N> if the film isn't 30 seconds, and adjust --max-turns or --wall-cap if we agreed. You may run it in the background and monitor the logs, or just wait.

7. When it finishes, report each lane's model, stop reason, spend, turns and gate result, and give me the path to runs/<run-id>/compare.html so I can open it and watch the films side by side. Then offer the next step: making a polished final episode by hand with ainimated and its skill.
```

## What this does

- Clones `ainimated` (the studio) and `raceway` (the race harness) next to each
  other, and checks that your tools and Nexus model routes are ready.
- Asks you about the models, story, length, look, voice route, caption size and
  budget before anything spends. Nothing runs until you say yes.
- Copies the task pack into a folder you own and rewrites its series file with
  your look, palette, cast and sets.
- Runs the race: each model gets an identical workspace and budget, directs the
  film itself, and is checked against the studio's plan, review evidence and QA
  after every turn.
- Hands you a `compare.html` page with each model's film, transcript and cost
  side by side.

The race uses the free mock voice, so it costs only the models' own tokens. For
a polished final film, use the `ainimated` by-hand path in the
[README](README.md) — there you make the voice and caption choices for real: the
local Qwen3-TTS model or `studio voice --silent`, and normal or large captions.
