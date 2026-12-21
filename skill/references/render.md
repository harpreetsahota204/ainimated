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

## Deterministic motion

A frame is a pure function of its clock frame. Rendering the same frame twice, or rendering
frames out of order, must produce identical pixels.

- Do not use wall-clock time, timers, carried animation state, or unseeded randomness. Derive
  variation from a seeded hash of the object id and frame.
- Pass each composition its shot/pin start, end, elapsed frames, and normalized progress.
  A plan's "push in", "snap", or "rack focus" is not implemented until code changes the frame.
- Keep simulations precomputed and seekable. If a frame can only be produced by rendering all
  preceding frames, the renderer is carrying hidden state.
- Render a small sample forward and backward and compare pixels before the full render.

## Look proof and frame lists

The scene renderer must be able to draw a single frame or a short frame list, not only the
whole film. `uv run studio lookproof episodes/<name>` renders nothing itself; it reads the
proof frames (frame zero, a settled pin from up to four spread shots, the last frame) from
`build/frames/` and tiles them into `build/lookproof/sheet_full.png` and `sheet_phone.png`.
Accept something like `render.py --frames 0,72,150` (or an environment variable) so the proof
and the review strips never need the full render.

## Review outputs

`uv run studio review episodes/<name>` generates these from the rendered frames, so review
does not depend on reconstructing a film from its MP4. Under `build/review/`:

- `poster.png` — frame zero at delivery resolution, nearest-neighbour upscaled.
- `pins/` — one settled delivery-resolution PNG per pin, named by shot and pin (e.g. `S1-1.png`).
- `sheet_*.png` — contact sheets, with `manifest.txt` mapping tiles to shots and frames, one
  line per tile: `<shot>.<pin> frame <n>`.
- `overview.png` — a one-frame-per-second rhythm overview.
- `transitions/` — frame strips across every take join and each fast, information-bearing move.

The race gate rejects blank, unreadable, wrong-size, or duplicated poster and pin stills, and
requires a still for every pin in the plan, so placeholder evidence does not pass.

Sample pins after their entrance has settled, not at the first frame of a move. Keep the logical
frames as well; they let a reviewer distinguish source-art defects from encoder artifacts.
