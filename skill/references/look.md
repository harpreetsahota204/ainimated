# Look — hi-bit pixel-art story films

The series is **hi-bit pixel-art story films**: modern pixel art with readable faces,
richer colour, cel-shaded volume, and local pixel glow. "8-bit" is only a public
shorthand for crisp squares. The contract lives in `series/shorts/series.yaml`
(`look`, `lens`, `grid`). Read it before drawing.

## The contract

- **Grid:** 180x320 logical pixels, upscaled 6x nearest-neighbour to 1080x1920. One logical
  pixel is one visible square; draw at logical resolution and let the pipeline upscale.
- **No anti-aliasing, no blur, no smooth resampling.** Every edge is a hard pixel edge.
- **Any colour may be used.** The series palette (orange `#E2571F`, teal `#2EC4B6`, magenta
  `#D6286E`, charcoal `#252425`) is the house accent set, not a lock.
- **Hi-bit detail.** Faces, gears, and machines stay readable on a phone. Geometric bodies
  with no facial acting miss the look.
- **Characters read as people.** 1-pixel outlines, a readable face, and a silhouette that
  holds on a phone.
- **Cel-shaded volume.** Hard bands of light and shadow. Lighting may step through many
  colours so it feels smooth; every step stays a hard pixel. Glow is local bright pixels
  around a source. Dither is optional texture on a form, never a full-frame checkerboard.
- **Motion:** camera, machines, and lighting may move every frame. Character acting stays
  readable, with holds and snaps. Sound hits land with the moving part they belong to.
- **Cutaways:** when a story needs a machine, a pixelated cutaway may fill the frame. A 3D
  scene is allowed when it is rasterized onto this grid with hard pixel edges.
- **Type:** bitmap type only (the pipeline burns captions in a 5x7 pixel font). No text baked
  into the picture unless it is an in-world prop.

## What makes it look amateur (avoid)

- Subject tiny in a huge empty frame; text dumped in a corner; no focal hierarchy.
- Flat two-tone fills with no value structure; the accent colour used everywhere (if
  everything glows, nothing does).
- A checkerboard over the whole frame instead of deliberate shade on forms.
- Shapes drawn as plain rectangles/circles with no small detail, silhouette or outline.
- Faces too small or too crude to read: eyes, brows, and mouth missing.
- Linear interpolation between poses. Real pixel animation is pose-to-pose: anticipation,
  snap, overshoot, squash/stretch, holds, contrast between stillness and sudden action.
- A thin tiny font for the hook line; no hierarchy or weight.
- Dead air: a shot that sits still for more than half a second with nothing moving. Give
  every scene ambient life (drift, flicker, bob, smoke) even when the character holds.

## What makes it land (aim for)

- **Big readable silhouettes** and deliberate negative space; the idea reads in one glance
  on a phone.
- **Three values per scene:** background, mid-ground, accent. One reserved accent for the
  story beat.
- **Composition per pin:** each pin's `shot:` describes a specific frame — close-up, wide,
  reaction, reveal. Draw each as its own composition, not a zoom on the same layout.
- **Close-ups** (`close: true`) are their own composition: larger sprite, simpler background,
  local glow or shade so the face reads on a phone.
- **Pixel-level craft:** 1-pixel outlines, cel bands, small detail clusters, a sprite with
  personality.
- **Ambient motion** in every shot: smoke, glow flicker, clouds, sway, blink, bob.
- **Sound on the moving part:** a hit, tick, or whoosh lands on the frame the part moves.
- **Transitions** that fit the join type in `plan.yaml`: `whip` = fast horizontal shake,
  `zin`/`zout` = push/pull, `cut` = hard cut, `match` = shared shape across the cut.
