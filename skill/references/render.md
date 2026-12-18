# Render — scene code and the frame contract

The episode's picture is drawn by **the episode's own scene code**, in whatever language or
stack you choose: Python/numpy/Pillow, three.js, Lua, Lisp, Haskell — anything that can write
PNG frames or an MP4. There is no shared drawing toolkit; the pipeline only owns the contract
around the frames.

## Where it lives

`episodes/<name>/scenes/` — any files you want, plus a way to run them (documented in a
comment or README at the top of the main file). Example: `episodes/000-smoke/scenes/render.py`.

## The contract

1. **Read `build/clock.json`** (written by `studio clock`). It gives:
   - `fps`, `size`, `duration_frames` — the film's total frame count;
   - per take: `id`, `set`, `start`, `end`, `join_out`, and its `shots`;
   - per shot: `id`, `start`, `end`, `pins` (each with `frame`, `shot`, `anchor`, `heard`) and
     `sfx` (`frame`, `cue`, `heard`).
   Times are frames from film start; seconds = frame / fps. Never hard-code times.
2. **Write the frames** to one of:
   - `build/frames/00000.png`, `00001.png`, … — one PNG per film frame, in playback order,
     **180x320 RGB** (the series grid), or
   - `build/logical.mp4` — a video at **180x320**, one frame per film frame.

   The frame count must equal `duration_frames` exactly. One frame per film frame at the
   plan's fps; to animate on twos, hold each pose for two frames (frame `i` uses pose
   `i // 2`).
3. **Run the pipeline:**

   ```bash
   uv run studio render episodes/<name>   # validates grid + count, 6x nearest upscale, build/picture.mp4
   ```

   `studio render` refuses off-grid frames, the wrong frame count, or a plan output size that
   isn't an integer multiple of the grid.

## Drawing rules

Follow `references/look.md`: draw at 180x320, hard pixel edges, no anti-aliasing, dither for
shading/gradients, any colours, ambient motion in every shot. Do not draw at 1080x1920 — the
pipeline upscales nearest 6x so the pixel grid stays exact.

## Timing rules

- Shot changes at `shot.start`; each pin is a scene state that must be on screen at
  `pin.frame` (within 2 frames).
- Cues in `sfx` are placed by the sound stage on their `frame`; use them to motivate visual
  beats (e.g. a stamp lands on the cue frame).
- Joins: use `take.join_out.type` (`cut`, `zin`, `zout`, `whip`, `match`) and `frames` for
  the transition between takes.
- Re-running the clock (after a voice change) re-times the whole film — because scene code
  reads `clock.json`, no timing edits are needed.
