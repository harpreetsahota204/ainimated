#!/usr/bin/env python3
"""Scene code for 000-smoke: draws the bakery short as 180x320 pixel-art frames.

Reads ``build/clock.json`` for the film's frame count and the frames of every
shot and pin, then writes one PNG per film frame to ``build/frames/``. The
pipeline (``studio render``) validates the grid, upscales nearest 6x and
encodes. Animation runs on twos: poses change every second film frame.

Run from the repo root:  uv run python episodes/000-smoke/scenes/render.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
W, H = 180, 320

# --- palette (any colour allowed; these are the smoke film's picks) ----------
INK = (20, 18, 22)
NIGHT = (28, 22, 26)
WALL = (60, 45, 48)
WALL_D = (44, 33, 37)
BRICK = (138, 59, 42)
BRICK_D = (104, 42, 32)
WOOD = (110, 76, 51)
WOOD_D = (86, 58, 40)
WOOD_L = (146, 104, 68)
CREAM = (242, 226, 196)
WHITE = (255, 246, 229)
SKIN = (185, 131, 90)
SKIN_D = (150, 101, 68)
HAIR = (204, 204, 210)
HAIR_D = (146, 146, 156)
TEAL = (46, 196, 182)
TEAL_D = (30, 122, 112)
ORANGE = (226, 87, 31)
GLOW = (242, 163, 61)
YELLOW = (255, 209, 102)
SMOKE = (40, 40, 44)
SMOKE_L = (78, 76, 82)
CHAR = (40, 32, 34)
CHAR_L = (76, 60, 55)
SKY = (176, 200, 212)
SKY_D = (128, 160, 182)

BAYER = np.array(
    [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32
) / 16.0


def new_frame(color: tuple[int, int, int]) -> np.ndarray:
    """Returns a blank logical frame filled with ``color``."""
    buf = np.empty((H, W, 3), dtype=np.uint8)
    buf[:, :] = color
    return buf


def rect(buf: np.ndarray, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
    """Fills the half-open rectangle ``[x0, x1) x [y0, y1)``, clipped to the frame."""
    xa, xb = max(0, x0), min(W, x1)
    ya, yb = max(0, y0), min(H, y1)
    if xa < xb and ya < yb:
        buf[ya:yb, xa:xb] = color


def px(buf: np.ndarray, x: int, y: int, color: tuple[int, int, int]) -> None:
    """Sets one pixel if it is inside the frame."""
    if 0 <= x < W and 0 <= y < H:
        buf[y, x] = color


def disc(buf: np.ndarray, cx: int, cy: int, r: int, color: tuple[int, int, int]) -> None:
    """Fills a pixel disc of radius ``r``."""
    for y in range(max(0, cy - r), min(H, cy + r + 1)):
        for x in range(max(0, cx - r), min(W, cx + r + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                buf[y, x] = color


def line(buf: np.ndarray, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
    """Draws a Bresenham pixel line."""
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx - dy
    while True:
        px(buf, x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy


def dither_rect(
    buf: np.ndarray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color_a: tuple[int, int, int],
    color_b: tuple[int, int, int],
    ratio: float,
) -> None:
    """Fills a rectangle with an ordered dither blend: ``ratio`` share of ``color_b``."""
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            buf[y, x] = color_b if BAYER[y & 3, x & 3] < ratio else color_a


def dither_gradient(
    buf: np.ndarray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color_a: tuple[int, int, int],
    color_b: tuple[int, int, int],
    vertical: bool = True,
) -> None:
    """Fills a rectangle with a dithered gradient from ``color_a`` to ``color_b``."""
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            t = (y - y0) / max(1, y1 - y0 - 1) if vertical else (x - x0) / max(1, x1 - x0 - 1)
            buf[y, x] = color_b if BAYER[y & 3, x & 3] < t else color_a


# --- characters ---------------------------------------------------------------


def draw_rosa(buf: np.ndarray, cx: int, feet: int, pose: str = "proud") -> None:
    """Draws Rosa at medium distance: feet on ``feet``, centered on ``cx``."""
    # Shoes and dress: a teal trapezoid with a cream apron.
    rect(buf, cx - 14, feet - 6, cx - 4, feet, INK)
    rect(buf, cx + 4, feet - 6, cx + 14, feet, INK)
    for row in range(40):
        half = 13 + row // 4
        rect(buf, cx - half, feet - 44 + row, cx + half, feet - 43 + row, TEAL)
    rect(buf, cx - 13, feet - 40, cx - 11, feet - 26, TEAL_D)
    rect(buf, cx + 11, feet - 40, cx + 13, feet - 26, TEAL_D)
    rect(buf, cx - 8, feet - 36, cx + 8, feet - 10, CREAM)
    rect(buf, cx - 8, feet - 22, cx + 8, feet - 21, WOOD_L)
    # Head, grey hair bun, face.
    disc(buf, cx, feet - 54, 11, SKIN)
    disc(buf, cx, feet - 63, 9, HAIR)
    disc(buf, cx, feet - 74, 5, HAIR)
    rect(buf, cx - 11, feet - 60, cx - 8, feet - 54, HAIR)
    rect(buf, cx + 8, feet - 60, cx + 11, feet - 54, HAIR)
    rect(buf, cx - 5, feet - 56, cx - 3, feet - 54, INK)
    rect(buf, cx + 3, feet - 56, cx + 5, feet - 54, INK)
    # Arms by pose.
    if pose == "proud":
        rect(buf, cx - 10, feet - 38, cx + 10, feet - 33, TEAL)
        rect(buf, cx - 4, feet - 35, cx + 4, feet - 32, SKIN)
        rect(buf, cx - 12, feet - 37, cx - 9, feet - 33, SKIN_D)
        rect(buf, cx + 9, feet - 37, cx + 12, feet - 33, SKIN_D)
        rect(buf, cx - 2, feet - 51, cx + 2, feet - 50, SKIN_D)
    elif pose == "shock":
        line(buf, cx - 12, feet - 38, cx - 22, feet - 52, TEAL)
        line(buf, cx - 21, feet - 52, cx - 25, feet - 60, SKIN)
        line(buf, cx + 12, feet - 38, cx + 22, feet - 52, TEAL)
        line(buf, cx + 21, feet - 52, cx + 25, feet - 60, SKIN)
        rect(buf, cx - 3, feet - 52, cx + 3, feet - 46, INK)
        rect(buf, cx - 5, feet - 54, cx - 3, feet - 52, INK)
        rect(buf, cx + 3, feet - 54, cx + 5, feet - 52, INK)
    elif pose == "selling":
        rect(buf, cx - 10, feet - 38, cx + 10, feet - 33, TEAL)
        line(buf, cx + 10, feet - 36, cx + 26, feet - 42, TEAL)
        line(buf, cx + 26, feet - 42, cx + 30, feet - 44, SKIN)
        # The burnt loaf held up in her hand.
        disc(buf, cx + 32, feet - 50, 6, CHAR)
        rect(buf, cx + 28, feet - 56, cx + 34, feet - 54, CHAR_L)
        rect(buf, cx - 2, feet - 51, cx + 2, feet - 50, SKIN_D)


def draw_rosa_close(buf: np.ndarray, cx: int, cy: int, raise_brow: bool = True) -> None:
    """Draws Rosa's face large for the close-up: one eyebrow raised, utterly sure."""
    disc(buf, cx, cy, 46, SKIN)
    rect(buf, cx - 40, cy - 40, cx + 40, cy - 14, HAIR)
    rect(buf, cx - 34, cy - 46, cx + 34, cy - 34, HAIR)
    disc(buf, cx, cy - 62, 16, HAIR)
    rect(buf, cx - 48, cy - 26, cx - 38, cy + 6, HAIR)
    rect(buf, cx + 38, cy - 26, cx + 48, cy + 6, HAIR)
    # Eyes: the left one narrowed under a raised brow.
    rect(buf, cx - 26, cy - 4, cx - 10, cy + 8, WHITE)
    rect(buf, cx + 10, cy - 4, cx + 26, cy + 8, WHITE)
    rect(buf, cx - 20, cy - 2, cx - 14, cy + 6, INK)
    rect(buf, cx + 14, cy - 2, cx + 20, cy + 6, INK)
    rect(buf, cx - 26, cy - 4, cx - 10, cy + 1, INK)
    rect(buf, cx + 10, cy - 4, cx + 26, cy + 1, INK)
    if raise_brow:
        rect(buf, cx - 30, cy - 14, cx - 8, cy - 11, HAIR_D)
        rect(buf, cx + 8, cy - 9, cx + 30, cy - 6, HAIR_D)
    else:
        rect(buf, cx - 30, cy - 10, cx - 8, cy - 7, HAIR_D)
        rect(buf, cx + 8, cy - 10, cx + 30, cy - 7, HAIR_D)
    # Nose and a small, sure smile.
    rect(buf, cx - 2, cy + 8, cx + 2, cy + 16, SKIN_D)
    rect(buf, cx - 12, cy + 22, cx + 12, cy + 25, INK)
    rect(buf, cx - 14, cy + 20, cx - 12, cy + 22, INK)
    rect(buf, cx + 12, cy + 20, cx + 14, cy + 22, INK)


def draw_host(buf: np.ndarray, cx: int, feet: int) -> None:
    """Draws the host as a small cameo: cap, glasses, dark hoodie, hands in pocket."""
    rect(buf, cx - 4, feet - 4, cx + 4, feet, INK)
    rect(buf, cx - 6, feet - 16, cx + 6, feet - 4, (48, 46, 51))
    rect(buf, cx - 7, feet - 24, cx + 7, feet - 16, (48, 46, 51))
    disc(buf, cx, feet - 27, 5, SKIN)
    rect(buf, cx - 6, feet - 33, cx + 6, feet - 29, (44, 42, 46))
    rect(buf, cx - 8, feet - 29, cx + 8, feet - 28, (44, 42, 46))
    rect(buf, cx - 3, feet - 28, cx - 2, feet - 27, INK)
    rect(buf, cx + 2, feet - 28, cx + 3, feet - 27, INK)


# --- sets ----------------------------------------------------------------------


def draw_bakery_back(buf: np.ndarray, glow_phase: int) -> None:
    """Draws the bakery wall: brick oven right, window left, counter along the bottom."""
    buf[:, :] = WALL
    dither_gradient(buf, 0, 0, W, 90, WALL_D, WALL, vertical=True)
    for row in range(0, 200, 14):
        rect(buf, 0, row, W, row + 1, WALL_D)
    # Window on the left, dawn sky and a dither sill.
    rect(buf, 10, 42, 62, 108, INK)
    rect(buf, 14, 46, 58, 104, SKY)
    dither_gradient(buf, 14, 78, 58, 104, SKY, SKY_D, vertical=True)
    rect(buf, 34, 46, 36, 104, INK)
    rect(buf, 14, 74, 58, 76, INK)
    rect(buf, 8, 108, 64, 112, WOOD_L)
    # Brick oven on the right.
    rect(buf, 108, 70, 174, 196, BRICK)
    for row in range(70, 196, 12):
        rect(buf, 108, row, 174, row + 1, BRICK_D)
        for x in range(108 + (6 if (row // 12) % 2 else 0), 174, 18):
            rect(buf, x, row, x + 1, row + 12, BRICK_D)
    rect(buf, 108, 64, 174, 72, BRICK_D)
    rect(buf, 118, 118, 164, 160, INK)
    dither_gradient(buf, 120, 128, 162, 158, ORANGE, YELLOW, vertical=True)
    if glow_phase % 2 == 0:
        rect(buf, 128, 140, 154, 152, YELLOW)
    # Counter along the bottom.
    rect(buf, 0, 226, W, 240, WOOD_L)
    rect(buf, 0, 240, W, 320, WOOD)
    for x in range(0, W, 36):
        rect(buf, x, 240, x + 1, 320, WOOD_D)
    rect(buf, 0, 262, W, 263, WOOD_D)


def draw_smoke(buf: np.ndarray, origin: tuple[int, int], t: int) -> None:
    """Draws billowing pixel smoke rising from ``origin``; ``t`` is the 12 fps pose."""
    ox, oy = origin
    for i in range(9):
        phase = (t + i * 2) % 12
        cx = ox + int(10 * np.sin((t + i * 3) * 0.5)) + (i % 3 - 1) * 12
        cy = oy - phase * 9 - 6
        r = 9 + (phase // 2)
        if cy + r < 0:
            continue
        disc(buf, cx, cy, r, SMOKE)
        disc(buf, cx - 2, cy - 2, max(1, r - 4), SMOKE_L)


def draw_stall_back(buf: np.ndarray, anim: int) -> None:
    """Draws the market street: cobbles, sky band, a striped stall on the left."""
    dither_gradient(buf, 0, 0, W, 120, SKY, SKY_D, vertical=True)
    # Clouds drift slowly across the sky band.
    for cx, cy, width in ((24, 20, 26), (88, 36, 20), (146, 14, 18)):
        x = (cx + anim // 2) % (W + 40) - 20
        rect(buf, x, cy, x + width, cy + 6, CREAM)
        rect(buf, x + 4, cy - 3, x + width - 6, cy + 3, CREAM)
    # Distant roofs.
    rect(buf, 0, 96, 70, 130, (92, 80, 88))
    rect(buf, 110, 88, W, 130, (84, 72, 82))
    rect(buf, 0, 130, W, 230, (120, 104, 96))
    # Cobbles.
    for y in range(230, H, 10):
        rect(buf, 0, y, W, y + 1, (98, 84, 78))
        for x in range(0, W, 16):
            rect(buf, x + (8 if (y // 10) % 2 else 0), y, x + (9 if (y // 10) % 2 else 0), y + 10, (98, 84, 78))
    # Stall: posts, counter, striped awning that sways one pixel every few poses.
    rect(buf, 14, 120, 100, 126, WOOD_D)
    rect(buf, 14, 126, 20, 250, WOOD_D)
    rect(buf, 94, 126, 100, 250, WOOD_D)
    for x in range(14, 100, 14):
        sway = 1 if ((x // 14) + anim // 2) % 2 == 0 else 0
        rect(buf, x, 120 + sway, x + 7, 132 + sway, ORANGE if (x // 14) % 2 == 0 else CREAM)
    rect(buf, 14, 196, 100, 206, WOOD_L)
    rect(buf, 14, 206, 100, 250, WOOD)


# --- compositions ---------------------------------------------------------------


def comp_medium(anim: int) -> np.ndarray:
    """S1.1: Rosa at the counter, proud; the oven open behind her; the host at the window."""
    buf = new_frame(WALL)
    draw_bakery_back(buf, anim)
    draw_host(buf, 36, 112)
    # Warm dither glow spilling from the oven.
    dither_rect(buf, 100, 140, 180, 220, WALL, ORANGE, 0.18 if anim % 2 else 0.12)
    draw_rosa(buf, 78, 226, "proud")
    return buf


def comp_close(anim: int) -> np.ndarray:
    """S1.2: close-up on Rosa's face, eyebrow raised."""
    buf = new_frame(WALL)
    dither_gradient(buf, 0, 0, W, H, WALL, WALL_D, vertical=True)
    dither_rect(buf, 0, 40, W, 280, WALL, ORANGE, 0.10 if anim % 2 else 0.16)
    rect(buf, 0, 286, W, H, WOOD)
    draw_rosa_close(buf, 90, 168, raise_brow=True)
    return buf


def comp_oven(anim: int) -> np.ndarray:
    """S2.1: the oven belches black smoke; Rosa foreground, arms up, mouth open."""
    buf = new_frame(NIGHT)
    draw_bakery_back(buf, 1)
    # A bigger, darker oven mouth filling the middle of the frame.
    rect(buf, 52, 92, 148, 168, INK)
    dither_gradient(buf, 56, 104, 144, 166, ORANGE, YELLOW, vertical=True)
    rect(buf, 72, 126, 128, 142, YELLOW)
    draw_smoke(buf, (100, 96), anim)
    draw_rosa(buf, 44, 268, "shock")
    return buf


def comp_stall(anim: int) -> np.ndarray:
    """S3.1: Rosa behind her stall, holding up a burnt-black loaf to a customer."""
    buf = new_frame(SKY)
    draw_stall_back(buf, anim)
    draw_rosa(buf, 58, 250, "selling")
    # A customer from behind at the stall, shifting weight side to side.
    sway = anim % 2
    rect(buf, 112 + sway, 214, 138 + sway, 258, (86, 98, 132))
    disc(buf, 125 + sway, 202, 11, (70, 60, 58))
    rect(buf, 112 + sway, 258, 118 + sway, 274, INK)
    rect(buf, 130 + sway, 258, 136 + sway, 274, INK)
    # The burnt loaf on the counter gives off a rising dither of smoke.
    disc(buf, 128, 190, 5, CHAR)
    if anim % 2:
        rect(buf, 126, 187, 130, 189, CHAR_L)
    for i in range(3):
        rise = (anim + i * 2) % 6
        px(buf, 126 + (i % 2) * 4, 183 - rise * 2, SMOKE_L)
        px(buf, 129 - (i % 2) * 3, 181 - rise * 2, SMOKE)
    return buf


def comp_queue(anim: int) -> np.ndarray:
    """S3.2: wide shot; a long queue in front of the stall, the host among them."""
    buf = new_frame(SKY)
    draw_stall_back(buf, anim)
    draw_rosa(buf, 56, 236, "selling")
    # The queue, nearest first; customers bob in a wave and wave their loaves.
    bodies = [(108, 246, (86, 98, 132)), (128, 240, (132, 98, 86)), (148, 234, (98, 122, 92)), (168, 228, (122, 86, 112))]
    for index, (cx, feet, color) in enumerate(bodies):
        bob = 1 if (anim // 2 + index) % 2 == 0 else 0
        rect(buf, cx - 9, feet - 34 + bob, cx + 9, feet - 10 + bob, color)
        disc(buf, cx, feet - 42 + bob, 8, SKIN if index != 2 else (70, 60, 58))
        rect(buf, cx - 6, feet - 10 + bob, cx - 2, feet + bob, INK)
        rect(buf, cx + 2, feet - 10 + bob, cx + 6, feet + bob, INK)
        # Each customer holds a burnt loaf, raised on alternate poses.
        raise_loaf = 3 if (anim + index) % 2 == 0 else 0
        disc(buf, cx + 12, feet - 24 + bob - raise_loaf, 4, CHAR)
    draw_host(buf, 168, 228 + (1 if anim % 2 == 0 else 0))
    return buf


def compose(frame: int, shots: dict[str, tuple[int, int]], pins: dict[str, int]) -> np.ndarray:
    """Returns the logical frame for film frame ``frame``."""
    anim = frame // 2  # animation on twos: 12 poses per second on a 24 fps timeline
    s1, s2, s3 = shots["S1"], shots["S2"], shots["S3"]
    if s1[0] <= frame < s1[1]:
        if frame < pins["S1.2"]:
            return comp_medium(anim)
        return comp_close(anim)
    if s2[0] <= frame < s2[1]:
        buf = comp_oven(anim)
        # Whip join out of T1: a four-frame horizontal shake across the cut.
        if frame < s2[0] + 2:
            shift = 14 if frame == s2[0] else -10
            return np.roll(buf, shift, axis=1)
        if frame < s2[0] + 4:
            shift = 6 if frame == s2[0] + 2 else -3
            return np.roll(buf, shift, axis=1)
        return buf
    if frame < pins["S3.2"]:
        return comp_stall(anim)
    return comp_queue(anim)


def main() -> None:
    """Renders every frame of the film into ``build/frames/``."""
    clock = json.loads((ROOT / "build" / "clock.json").read_text())
    shots: dict[str, tuple[int, int]] = {}
    pins: dict[str, int] = {}
    for take in clock["takes"]:
        for shot in take["shots"]:
            shots[shot["id"]] = (shot["start"], shot["end"])
            for number, pin in enumerate(shot["pins"], start=1):
                pins[f"{shot['id']}.{number}"] = pin["frame"]
    frames_dir = ROOT / "build" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.png"):
        old.unlink()
    for frame in range(clock["duration_frames"]):
        Image.fromarray(compose(frame, shots, pins), mode="RGB").save(
            frames_dir / f"{frame:05d}.png"
        )
    print(f"wrote {clock['duration_frames']} frames to {frames_dir}")


if __name__ == "__main__":
    main()
