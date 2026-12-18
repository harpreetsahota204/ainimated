# Look — pixel art animation

The series is **pixel art animation**: procedural pixel art / pixelated motion graphics.
The contract lives in `series/shorts/series.yaml` (`look`, `lens`, `grid`). Read it before
drawing.

## The contract

- **Grid:** 180x320 logical pixels, upscaled 6x nearest-neighbour to 1080x1920. One logical
  pixel is one visible square; draw at logical resolution and let the pipeline upscale.
- **No anti-aliasing, no blur, no smooth resampling.** Every edge is a hard pixel edge.
- **"8-bit" is the aesthetic, not a hardware limit.** Any colour may be used at any time; the
  series palette (orange `#E2571F`, teal `#2EC4B6`, magenta `#D6286E`, charcoal `#252425`)
  is the house accent set, not a lock.
- **Dither is the shading language.** Faked gradients, glow falloff, shadows and material
  blends are checkerboard or patterned pixel dots (ordered/Bayer dither), never smooth colour
  blends. Use dither to describe form and material — metal, glass, heat, shadow — not as a
  global noise texture over everything.
- **Motion:** 24 fps timeline. Character and pose animation runs **on twos** (12 poses per
  second — hold each pose for two film frames); camera moves and dither transitions may use
  every frame.
- **Type:** bitmap type only (the pipeline burns captions in a 5x7 pixel font). No text baked
  into the picture unless it is an in-world prop.

## What makes it look amateur (avoid)

- Subject tiny in a huge empty frame; text dumped in a corner; no focal hierarchy.
- Flat two-tone fills with no value structure; the accent colour used everywhere (if
  everything glows, nothing does).
- A checkerboard over the whole frame instead of deliberate dither on forms.
- Shapes drawn as plain rectangles/circles with no small detail, silhouette or outline.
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
- **Close-ups** (`close: true`) are their own composition: larger sprite, simpler two- or
  three-value background, a dither gradient behind the subject.
- **Pixel-level craft:** outlines/rim light, small detail clusters, a sprite with personality.
- **Ambient motion** in every shot: smoke, glow flicker, clouds, sway, blink, bob.
- **Transitions** that fit the join type in `plan.yaml`: `whip` = fast horizontal shake,
  `zin`/`zout` = push/pull, `cut` = hard cut, `match` = shared shape across the cut.
