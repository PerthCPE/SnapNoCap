"""300 DPI Photobooth Frame Builder (Tactile Keepsake Series — All 10 Frames).

Builds print-ready RGBA PNG frames at exact 300 DPI:
  - 2x6 inch =  600 x 1800 px
  - 4x6 inch = 1200 x 1800 px
With true transparency (alpha = 0) inside every photo window, 3x supersampling
for razor-sharp anti-aliasing, strict <=4 colors & <=2 fonts per frame, and
cleanly reserved sticker zones where hand-drawn organic illustrations belong.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "photobooth_frames_final"
PREVIEWS_DIR = OUT_DIR / "previews"
SAMPLES_DIR = PREVIEWS_DIR / "_samples"
APP_FRAMES_DIR = BASE_DIR / "app" / "web" / "static" / "frames"

CANVAS_FONTS = Path(r"C:\Users\perth\.agents\skills\canvas-design\canvas-fonts")
WIN_FONTS = Path(r"C:\Windows\Fonts")

DPI = (300, 300)
SCALE = 3  # 3x supersampling -> crisp curves, hairlines & typography


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    if not path.exists():
        raise FileNotFoundError(f"Font not found: {path}")
    return ImageFont.truetype(str(path), size=size)


def add_subtle_paper_grain(img: Image.Image, amplitude: float = 2.2, seed: int = 42) -> Image.Image:
    """Add tactile cotton-paper micro-grain without speckling."""
    arr = np.array(img, dtype=np.int16)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, amplitude, size=(arr.shape[0], arr.shape[1], 1)).astype(np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), mode=img.mode)


def make_crumpled_paper(w: int, h: int, base_rgb: tuple[int, int, int], seed: int = 21) -> Image.Image:
    """Generate realistic multi-scale folded/crumpled cotton paper texture."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xx_n = xx / max(1, w)
    yy_n = yy / max(1, h)

    # Multi-frequency directional paper creases (faceted crease planes)
    crease_field = np.zeros((h, w), dtype=np.float32)
    for _ in range(18):
        angle = rng.uniform(0, math.pi)
        nx, ny = math.cos(angle), math.sin(angle)
        offset = rng.uniform(-0.8, 1.2)
        freq = rng.uniform(3.5, 9.5)
        proj = (xx_n * nx + yy_n * ny - offset) * freq
        # Sharp triangular fold ridge
        crease_field += np.abs(np.sin(proj)) * rng.uniform(0.6, 1.4)

    crease_field = (crease_field - crease_field.mean()) / (crease_field.std() + 1e-6)
    # Fine cotton fiber noise
    fiber = rng.normal(0.0, 2.8, size=(h, w)).astype(np.float32)
    delta = crease_field * 5.2 + fiber

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = np.clip(base_rgb[c] + delta, 0, 255).astype(np.uint8)
    arr[:, :, 3] = 255
    return Image.fromarray(arr, mode="RGBA")


# ---------------------------------------------------------------------------
# Parametric Geometry & Clean Craft Ornaments
# ---------------------------------------------------------------------------
def heart_polygon(cx: float, cy: float, half_w: float, half_h: float, steps: int = 720) -> list[tuple[float, float]]:
    """Mathematically smooth parametric heart normalized to exact width & height."""
    pts: list[tuple[float, float]] = []
    xs: list[float] = []
    ys: list[float] = []
    for i in range(steps):
        t = (2.0 * math.pi * i) / steps
        x = 16.0 * (math.sin(t) ** 3)
        y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        xs.append(x)
        ys.append(y)

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    mid_x = (min_x + max_x) / 2.0
    mid_y = (min_y + max_y) / 2.0
    span_x = (max_x - min_x) / 2.0
    span_y = (max_y - min_y) / 2.0

    for x, y in zip(xs, ys):
        px = cx + ((x - mid_x) / span_x) * half_w
        py = cy + ((y - mid_y) / span_y) * half_h
        pts.append((px, py))
    return pts


def cloud_mask(size: tuple[int, int], cx: float, cy: float, w: float, h: float) -> Image.Image:
    """Create a soft, balanced puffy cloud silhouette mask using overlapping ellipses."""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    # 7-lobe symmetrical editorial cloud silhouette
    lobes = [
        (0.00, -0.14, 0.56, 0.66),
        (-0.24, -0.10, 0.42, 0.54),
        (0.24, -0.10, 0.42, 0.54),
        (-0.34, 0.06, 0.34, 0.46),
        (0.34, 0.06, 0.34, 0.46),
        (-0.15, 0.16, 0.46, 0.50),
        (0.15, 0.16, 0.46, 0.50),
    ]
    for dx, dy, rw, rh in lobes:
        lx = cx + dx * w
        ly = cy + dy * h
        rx = (rw * w) / 2.0
        ry = (rh * h) / 2.0
        d.ellipse([lx - rx, ly - ry, lx + rx, ly + ry], fill=255)
    # Solid inner core so center is 100% continuous
    d.ellipse([cx - w * 0.36, cy - h * 0.28, cx + w * 0.36, cy + h * 0.28], fill=255)
    return mask


def evenly_spaced_along_closed_poly(pts: list[tuple[float, float]], count: int) -> list[tuple[float, float]]:
    """Resample a closed polygon by arc length so beaded rims stay perfectly uniform."""
    closed = pts + [pts[0]]
    cum = [0.0]
    for i in range(len(pts)):
        dx = closed[i + 1][0] - closed[i][0]
        dy = closed[i + 1][1] - closed[i][1]
        cum.append(cum[-1] + math.hypot(dx, dy))
    total = cum[-1]
    out: list[tuple[float, float]] = []
    seg = 0
    for k in range(count):
        target = (k / count) * total
        while seg < len(pts) - 1 and cum[seg + 1] < target:
            seg += 1
        seg_len = max(1e-6, cum[seg + 1] - cum[seg])
        u = (target - cum[seg]) / seg_len
        x = closed[seg][0] + u * (closed[seg + 1][0] - closed[seg][0])
        y = closed[seg][1] + u * (closed[seg + 1][1] - closed[seg][1])
        out.append((x, y))
    return out


def _cubic_bezier(p0, p1, p2, p3, n: int = 24) -> list[tuple[float, float]]:
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def draw_satin_bow(
    canvas: Image.Image,
    cx: float,
    cy: float,
    width: float,
    angle_deg: float,
    primary_rgb: tuple[int, int, int],
    shade_rgb: tuple[int, int, int],
    highlight_rgb: tuple[int, int, int],
) -> None:
    """Draw a delicate cubic-Bezier satin ribbon bow (zero rigid straight triangles)."""
    box = int(width * 2.2)
    layer = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    ox, oy = box / 2.0, box / 2.0
    s = width / 100.0

    for sign in (-1.0, 1.0):
        outer = _cubic_bezier(
            (ox + sign * 4 * s, oy + 4 * s),
            (ox + sign * 18 * s, oy + 18 * s),
            (ox + sign * 28 * s, oy + 32 * s),
            (ox + sign * 36 * s, oy + 46 * s),
        )
        notch = (ox + sign * 25 * s, oy + 41 * s)
        inner = _cubic_bezier(
            (ox + sign * 17 * s, oy + 48 * s),
            (ox + sign * 13 * s, oy + 30 * s),
            (ox + sign * 7 * s, oy + 16 * s),
            (ox + sign * 2 * s, oy + 5 * s),
        )
        tail_poly = outer + [notch] + inner
        d.polygon(tail_poly, fill=(*primary_rgb, 255))
        d.line(outer, fill=(*shade_rgb, 220), width=max(1, int(round(1.6 * s))))

    for sign in (-1.0, 1.0):
        top_c = _cubic_bezier(
            (ox + sign * 4 * s, oy - 2 * s),
            (ox + sign * 24 * s, oy - 30 * s),
            (ox + sign * 52 * s, oy - 24 * s),
            (ox + sign * 47 * s, oy + 2 * s),
        )
        bot_c = _cubic_bezier(
            (ox + sign * 47 * s, oy + 2 * s),
            (ox + sign * 44 * s, oy + 20 * s),
            (ox + sign * 18 * s, oy + 15 * s),
            (ox + sign * 4 * s, oy + 4 * s),
        )
        loop_poly = top_c + bot_c
        d.polygon(loop_poly, fill=(*primary_rgb, 255))

        fold = _cubic_bezier(
            (ox + sign * 10 * s, oy + 1 * s),
            (ox + sign * 25 * s, oy - 8 * s),
            (ox + sign * 38 * s, oy - 4 * s),
            (ox + sign * 36 * s, oy + 3 * s),
        )
        d.line(fold, fill=(*shade_rgb, 200), width=max(1, int(round(2.4 * s))))

        hi = _cubic_bezier(
            (ox + sign * 11 * s, oy - 6 * s),
            (ox + sign * 26 * s, oy - 22 * s),
            (ox + sign * 43 * s, oy - 16 * s),
            (ox + sign * 42 * s, oy - 3 * s),
        )
        d.line(hi, fill=(*highlight_rgb, 140), width=max(1, int(round(1.4 * s))))
        d.line(loop_poly + [loop_poly[0]], fill=(*shade_rgb, 210), width=max(1, int(round(1.5 * s))))

    kr = 8.2 * s
    d.rounded_rectangle(
        [ox - kr * 0.9, oy - kr * 0.85, ox + kr * 0.9, oy + kr * 0.85],
        radius=max(2, int(round(4 * s))),
        fill=(*primary_rgb, 255),
        outline=(*shade_rgb, 230),
        width=max(1, int(round(1.5 * s))),
    )

    rotated = layer.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px = int(round(cx - rotated.width / 2))
    py = int(round(cy - rotated.height / 2))
    canvas.alpha_composite(rotated, (px, py))


def draw_faceted_gold_star(
    canvas: Image.Image,
    cx: float,
    cy: float,
    outer_r: float,
    angle_deg: float = 0.0,
    light_rgb: tuple[int, int, int] = (232, 203, 128),
    mid_rgb: tuple[int, int, int] = (212, 175, 90),
    shade_rgb: tuple[int, int, int] = (158, 120, 46),
) -> None:
    """Draw a 10-facet beveled vintage brass foil 5-point star (zero glow)."""
    inner_r = outer_r * 0.40
    tips: list[tuple[float, float]] = []
    valleys: list[tuple[float, float]] = []

    for i in range(5):
        a_tip = math.radians(-90 + angle_deg + i * 72)
        a_val = math.radians(-90 + angle_deg + i * 72 + 36)
        tips.append((cx + outer_r * math.cos(a_tip), cy + outer_r * math.sin(a_tip)))
        valleys.append((cx + inner_r * math.cos(a_val), cy + inner_r * math.sin(a_val)))

    d = ImageDraw.Draw(canvas)
    center = (cx, cy)
    for i in range(5):
        prev_v = valleys[(i - 1) % 5]
        tip = tips[i]
        next_v = valleys[i]
        d.polygon([center, prev_v, tip], fill=(*light_rgb, 255))
        d.polygon([center, tip, next_v], fill=(*shade_rgb, 255))

    outline_pts: list[tuple[float, float]] = []
    for i in range(5):
        outline_pts.append(tips[i])
        outline_pts.append(valleys[i])
    outline_pts.append(tips[0])
    d.line(outline_pts, fill=(*mid_rgb, 255), width=max(1, int(round(outer_r * 0.04))))


def draw_layered_wing(
    canvas: Image.Image,
    cx: float,
    cy: float,
    width: float,
    flip_left: bool = False,
    fill_rgb: tuple[int, int, int] = (253, 252, 250),
    shade_rgb: tuple[int, int, int] = (210, 224, 226),
) -> None:
    """Draw a delicate layered 3-feather editorial wing using smooth Bezier curves."""
    box = int(width * 2.0)
    layer = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    ox, oy = box * 0.25, box * 0.50
    s = width / 100.0

    feathers = [
        (100 * s, -28 * s, 68 * s, -34 * s, 26 * s, -4 * s),
        (82 * s, -2 * s, 56 * s, -6 * s, 24 * s, 10 * s),
        (60 * s, 20 * s, 38 * s, 18 * s, 18 * s, 22 * s),
    ]
    for tip_x, tip_y, mid_x, mid_y, base_x, base_y in feathers:
        top = _cubic_bezier(
            (ox, oy),
            (ox + mid_x * 0.55, oy + mid_y - 16 * s),
            (ox + tip_x * 0.85, oy + tip_y - 10 * s),
            (ox + tip_x, oy + tip_y),
        )
        bot = _cubic_bezier(
            (ox + tip_x, oy + tip_y),
            (ox + tip_x * 0.72, oy + tip_y + 18 * s),
            (ox + base_x + 12 * s, oy + base_y + 12 * s),
            (ox, oy + 14 * s),
        )
        poly = top + bot
        d.polygon(poly, fill=(*fill_rgb, 255))
        d.line(poly + [poly[0]], fill=(*shade_rgb, 230), width=max(1, int(round(1.8 * s))))

    if flip_left:
        layer = ImageOps.mirror(layer)
    px = int(round(cx - layer.width / 2))
    py = int(round(cy - layer.height / 2))
    canvas.alpha_composite(layer, (px, py))


def punch_alpha_hole(canvas: Image.Image, hole_mask_l: Image.Image) -> None:
    """Punch true alpha=0 where hole_mask_l == 255."""
    r, g, b, a = canvas.split()
    inv_mask = ImageOps.invert(hole_mask_l)
    new_a = Image.composite(a, Image.new("L", canvas.size, 0), inv_mask)
    canvas.putalpha(new_a)


def draw_centered_text(
    d: ImageDraw.ImageDraw,
    center_x: float,
    y_top: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    shadow_fill: tuple[int, int, int, int] | None = None,
    shadow_offset: tuple[int, int] = (2, 3),
) -> tuple[int, int, int, int]:
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = center_x - tw / 2.0 - bbox[0]
    ty = y_top - bbox[1]
    if shadow_fill is not None:
        d.text((tx + shadow_offset[0], ty + shadow_offset[1]), text, font=font, fill=shadow_fill)
    d.text((tx, ty), text, font=font, fill=fill)
    return int(tx + bbox[0]), int(ty + bbox[1]), int(tw), int(th)


# ---------------------------------------------------------------------------
# Sample Studio Portrait Generator (Only for previews/preview_*.png)
# ---------------------------------------------------------------------------
def ensure_sample_portraits() -> list[Path]:
    """Create 6 clean, warm editorial studio sample portraits for preview composites."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    palettes = [
        ((244, 232, 221), (206, 152, 134), (168, 86, 94)),
        ((234, 239, 242), (218, 174, 154), (72, 104, 136)),
        ((246, 238, 228), (196, 146, 124), (124, 96, 78)),
        ((238, 234, 240), (222, 178, 162), (96, 76, 108)),
        ((232, 240, 235), (208, 160, 142), (76, 118, 102)),
        ((245, 235, 238), (216, 170, 154), (186, 106, 124)),
    ]
    paths: list[Path] = []
    for idx, (bg, skin, outfit) in enumerate(palettes, start=1):
        p = SAMPLES_DIR / f"sample_{idx:02d}.jpg"
        paths.append(p)
        if p.exists():
            continue

        w, h = 900, 750
        y_grid, x_grid = np.mgrid[0:h, 0:w]
        dist = np.sqrt(((x_grid - w * 0.5) / (w * 0.65)) ** 2 + ((y_grid - h * 0.38) / (h * 0.6)) ** 2)
        vig = np.clip(1.0 - dist * 0.24, 0.72, 1.05)[:, :, None]
        arr = np.clip(np.array(bg, dtype=np.float32)[None, None, :] * vig, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr, mode="RGB")
        d = ImageDraw.Draw(img)

        cx, cy = w // 2, int(h * 0.44)
        d.ellipse([cx - 260, cy + 95, cx + 260, cy + 490], fill=outfit)
        d.rounded_rectangle([cx - 42, cy + 45, cx + 42, cy + 150], radius=24, fill=skin)
        d.ellipse([cx - 108, cy - 130, cx + 108, cy + 105], fill=skin)
        hair = (max(25, outfit[0] - 48), max(20, outfit[1] - 42), max(20, outfit[2] - 40))
        d.pieslice([cx - 116, cy - 142, cx + 116, cy + 40], start=175, end=365, fill=hair)

        img = add_subtle_paper_grain(img, amplitude=3.0, seed=100 + idx)
        img.save(p, format="JPEG", quality=92)
    return paths


def render_preview(frame_path: Path, slot_boxes: list[tuple[int, int, int, int]], preview_path: Path) -> None:
    """Composite sample portraits behind the transparent PNG frame for visual inspection."""
    samples = ensure_sample_portraits()
    with Image.open(frame_path) as overlay_raw:
        overlay = overlay_raw.convert("RGBA")
    canvas = Image.new("RGBA", overlay.size, (255, 255, 255, 255))

    for i, (sx, sy, sw, sh) in enumerate(slot_boxes):
        with Image.open(samples[i % len(samples)]) as ph:
            fitted = ImageOps.fit(ph.convert("RGBA"), (sw, sh), method=Image.Resampling.LANCZOS)
            canvas.paste(fitted, (sx, sy))

    canvas = Image.alpha_composite(canvas, overlay)
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(preview_path, format="PNG", dpi=DPI)


# ---------------------------------------------------------------------------
# FRAME #1: Christmas 2x6 (600 x 1800 px, 4 slots)
# ---------------------------------------------------------------------------
def build_frame_01_christmas() -> tuple[Path, list[tuple[int, int, int, int]]]:
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    SKY_BLUE = (181, 205, 228)
    CREAM = (252, 248, 242)
    BERRY = (184, 59, 74)
    BERRY_DARK = (138, 38, 52)
    BERRY_LIGHT = (218, 108, 120)

    canvas = Image.new("RGBA", (W, H), (*CREAM, 255))
    d = ImageDraw.Draw(canvas)

    stripe_w = 30 * SCALE
    for i in range(0, W, stripe_w * 2):
        d.rectangle([i, 0, i + stripe_w - 1, H], fill=(*SKY_BLUE, 255))

    canvas = add_subtle_paper_grain(canvas, amplitude=1.6, seed=1)
    d = ImageDraw.Draw(canvas)

    top_bar_h = 38 * SCALE
    scallop_w = W // 6
    scallop_r = scallop_w // 2
    scallop_cy = 50 * SCALE

    for idx in range(6):
        cx = idx * scallop_w + scallop_r
        d.pieslice(
            [cx - scallop_r, scallop_cy - scallop_r + 4 * SCALE, cx + scallop_r, scallop_cy + scallop_r + 4 * SCALE],
            start=0,
            end=180,
            fill=(152, 174, 198, 140),
        )

    for idx in range(6):
        cx = idx * scallop_w + scallop_r
        col = BERRY if idx % 2 == 0 else CREAM
        d.rectangle([idx * scallop_w, top_bar_h, (idx + 1) * scallop_w, scallop_cy], fill=(*col, 255))
        d.pieslice(
            [cx - scallop_r, scallop_cy - scallop_r, cx + scallop_r, scallop_cy + scallop_r],
            start=0,
            end=180,
            fill=(*col, 255),
        )
        d.arc(
            [cx - scallop_r, scallop_cy - scallop_r, cx + scallop_r, scallop_cy + scallop_r],
            start=0,
            end=180,
            fill=(*BERRY_DARK, 90),
            width=max(1, SCALE),
        )

    d.rectangle([0, 0, W, top_bar_h], fill=(*BERRY, 255))
    dash_y = 20 * SCALE
    for x in range(18 * SCALE, W - 18 * SCALE, 22 * SCALE):
        d.line([(x, dash_y), (x + 11 * SCALE, dash_y)], fill=(*CREAM, 195), width=max(1, 2 * SCALE))

    slots_1x = [(46, 132 + i * 360, 508, 336) for i in range(4)]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)

    for sx1, sy1, sw1, sh1 in slots_1x:
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        rad = 18 * SCALE
        d.rounded_rectangle(
            [sx - 4 * SCALE, sy - 4 * SCALE, sx + sw + 4 * SCALE, sy + sh + 4 * SCALE],
            radius=rad + 4 * SCALE,
            fill=(*CREAM, 255),
        )
        hm_draw.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=rad, fill=255)

    punch_alpha_hole(canvas, hole_mask)

    draw_satin_bow(canvas, 540 * SCALE, 138 * SCALE, 90 * SCALE, angle_deg=-14, primary_rgb=BERRY, shade_rgb=BERRY_DARK, highlight_rgb=BERRY_LIGHT)
    draw_satin_bow(canvas, 60 * SCALE, 854 * SCALE, 86 * SCALE, angle_deg=12, primary_rgb=BERRY, shade_rgb=BERRY_DARK, highlight_rgb=BERRY_LIGHT)

    d = ImageDraw.Draw(canvas)
    plaque = [46 * SCALE, 1624 * SCALE, 404 * SCALE, 1720 * SCALE]
    d.rounded_rectangle(plaque, radius=48 * SCALE, fill=(*CREAM, 255), outline=(*BERRY, 195), width=2 * SCALE)

    font_title = load_font(CANVAS_FONTS / "InstrumentSerif-Italic.ttf", 46 * SCALE)
    text = "Merry & Cozy"
    bbox = d.textbbox((0, 0), text, font=font_title)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = ((plaque[0] + plaque[2]) / 2) - tw / 2 - bbox[0]
    ty = ((plaque[1] + plaque[3]) / 2) - th / 2 - bbox[1]
    d.text((tx, ty), text, font=font_title, fill=(*BERRY, 255))

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "01_christmas_2x6.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #2: Winter 4x6 (1200 x 1800 px, 4 slots: 1 Heart + 3 Rectangles)
# ---------------------------------------------------------------------------
def _draw_snowflake_doodle(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple[int, int, int, int], w: int) -> None:
    for i in range(6):
        a = math.radians(i * 60)
        x2 = cx + r * math.cos(a)
        y2 = cy + r * math.sin(a)
        d.line([(cx, cy), (x2, y2)], fill=color, width=w)
        # Small crystal branches
        bx = cx + r * 0.62 * math.cos(a)
        by = cy + r * 0.62 * math.sin(a)
        for sign in (-1, 1):
            ba = a + sign * math.radians(42)
            d.line([(bx, by), (bx + r * 0.28 * math.cos(ba), by + r * 0.28 * math.sin(ba))], fill=color, width=max(1, int(w * 0.8)))


def build_frame_02_winter() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Crumpled cotton paper, 1 heart cutout top-left, 3 clean frames, denim-blue doodles & sticker tag."""
    W1, H1 = 1200, 1800
    W, H = W1 * SCALE, H1 * SCALE

    PAPER = (237, 236, 232)
    DENIM = (96, 148, 202)
    ICE_BLUE = (158, 198, 235)
    SLATE = (74, 88, 108)

    canvas = make_crumpled_paper(W, H, PAPER, seed=202)
    d = ImageDraw.Draw(canvas)

    # Top title
    font_script = load_font(CANVAS_FONTS / "NothingYouCouldDo-Regular.ttf", 58 * SCALE)
    draw_centered_text(d, W / 2, 58 * SCALE, "cold hands, warm hearts", font_script, (*DENIM, 255))

    # Slots layout (4x6 asymmetric editorial collage: 1 heart top-left + 3 rectangles)
    heart_cx, heart_cy, heart_hw, heart_hh = 326, 495, 250, 236
    rect_tr = (636, 182, 492, 628)   # top-right
    rect_bl = (72, 874, 496, 676)    # bottom-left
    rect_br = (636, 874, 492, 676)   # bottom-right

    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)

    # 1. Heart window with crisp hand-drawn denim-blue border
    h_pts = heart_polygon(heart_cx * SCALE, heart_cy * SCALE, heart_hw * SCALE, heart_hh * SCALE)
    hm_draw.polygon(h_pts, fill=255)
    d.line(h_pts + [h_pts[0]], fill=(*DENIM, 235), width=4 * SCALE)

    # 2. Top-right rectangle with subtle blue corner photo-mounts
    rx, ry, rw, rh = [v * SCALE for v in rect_tr]
    hm_draw.rectangle([rx, ry, rx + rw, ry + rh], fill=255)
    mount_len = 96 * SCALE
    mount_w = 10 * SCALE
    d.line([(rx - 4 * SCALE, ry + mount_len), (rx - 4 * SCALE, ry - 4 * SCALE), (rx + mount_len, ry - 4 * SCALE)], fill=(*ICE_BLUE, 255), width=mount_w)
    d.line([(rx + rw - mount_len, ry + rh + 4 * SCALE), (rx + rw + 4 * SCALE, ry + rh + 4 * SCALE), (rx + rw + 4 * SCALE, ry + rh - mount_len)], fill=(*ICE_BLUE, 255), width=mount_w)

    # 3. Bottom-left clean paper cutout
    bx, by, bw, bh = [v * SCALE for v in rect_bl]
    hm_draw.rectangle([bx, by, bx + bw, by + bh], fill=255)

    # 4. Bottom-right scallop-beaded ice-blue frame (Hero secondary contrast)
    px, py, pw, ph = [v * SCALE for v in rect_br]
    hm_draw.rectangle([px, py, px + pw, py + ph], fill=255)
    bead_r = 16 * SCALE
    for x in np.linspace(px, px + pw, 14):
        d.ellipse([x - bead_r, py - bead_r, x + bead_r, py + bead_r], fill=(*ICE_BLUE, 255))
        d.ellipse([x - bead_r, py + ph - bead_r, x + bead_r, py + ph + bead_r], fill=(*ICE_BLUE, 255))
    for y in np.linspace(py, py + ph, 18):
        d.ellipse([px - bead_r, y - bead_r, px + bead_r, y + bead_r], fill=(*ICE_BLUE, 255))
        d.ellipse([px + pw - bead_r, y - bead_r, px + pw + bead_r, y + bead_r], fill=(*ICE_BLUE, 255))

    punch_alpha_hole(canvas, hole_mask)

    # Restrained blue doodle snowflakes (3 total, clean corners)
    d = ImageDraw.Draw(canvas)
    _draw_snowflake_doodle(d, 96 * SCALE, 128 * SCALE, 38 * SCALE, (*DENIM, 230), 3 * SCALE)
    _draw_snowflake_doodle(d, 602 * SCALE, 842 * SCALE, 34 * SCALE, (*DENIM, 230), 3 * SCALE)
    _draw_snowflake_doodle(d, 86 * SCALE, 1620 * SCALE, 42 * SCALE, (*DENIM, 230), 3 * SCALE)

    # Caption sticker pill ("Warm Wishes") bottom-right
    sticker_box = [820 * SCALE, 1618 * SCALE, 1126 * SCALE, 1692 * SCALE]
    d.rounded_rectangle(sticker_box, radius=14 * SCALE, fill=(*DENIM, 255))
    font_tag = load_font(CANVAS_FONTS / "DMMono-Regular.ttf", 28 * SCALE)
    draw_centered_text(d, 973 * SCALE, 1638 * SCALE, "WARM WISHES", font_tag, (255, 255, 255, 255))

    # Footer italic caption
    font_sub = load_font(CANVAS_FONTS / "InstrumentSerif-Italic.ttf", 44 * SCALE)
    draw_centered_text(d, W / 2, 1642 * SCALE, "winter days", font_sub, (*SLATE, 255))

    slot_boxes = [
        (heart_cx - heart_hw - 4, heart_cy - heart_hh - 4, heart_hw * 2 + 8, heart_hh * 2 + 8),
        rect_tr,
        rect_bl,
        rect_br,
    ]
    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "02_winter_4x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slot_boxes


# ---------------------------------------------------------------------------
# FRAME #3: New Year 2x6 (600 x 1800 px, 4 cloud slots + delicate wings)
# ---------------------------------------------------------------------------
def build_frame_03_newyear() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Teal-aqua backdrop, 4 puffy cloud windows, delicate layered wings, 'Cheers to 2027'."""
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    TEAL = (126, 196, 200)
    TEAL_DARK = (53, 114, 120)
    CLOUD_WHITE = (253, 252, 250)
    PEARL = (218, 232, 234)

    canvas = Image.new("RGBA", (W, H), (*TEAL, 255))
    canvas = add_subtle_paper_grain(canvas, amplitude=1.5, seed=3)

    cloud_centers_y = [235, 585, 935, 1285]
    cloud_w1, cloud_h1 = 492, 316

    hole_mask = Image.new("L", (W, H), 0)
    slot_boxes: list[tuple[int, int, int, int]] = []

    for cy1 in cloud_centers_y:
        cm = cloud_mask((W, H), W / 2, cy1 * SCALE, cloud_w1 * SCALE, cloud_h1 * SCALE)
        hole_mask = Image.composite(Image.new("L", (W, H), 255), hole_mask, cm)
        slot_boxes.append((
            (W1 - cloud_w1) // 2 - 4,
            cy1 - cloud_h1 // 2 - 4,
            cloud_w1 + 8,
            cloud_h1 + 8,
        ))

    punch_alpha_hole(canvas, hole_mask)

    # Delicate layered cherub wings alternating gracefully beside clouds
    for idx, cy1 in enumerate(cloud_centers_y):
        if idx % 2 == 0:
            draw_layered_wing(canvas, 534 * SCALE, (cy1 - 82) * SCALE, 84 * SCALE, flip_left=False, fill_rgb=CLOUD_WHITE, shade_rgb=PEARL)
        else:
            draw_layered_wing(canvas, 66 * SCALE, (cy1 - 82) * SCALE, 84 * SCALE, flip_left=True, fill_rgb=CLOUD_WHITE, shade_rgb=PEARL)

    # Crisp editorial "Cheers to 2027" + subtitle
    d = ImageDraw.Draw(canvas)
    font_script = load_font(WIN_FONTS / "FRSCRIPT.TTF", 80 * SCALE)
    draw_centered_text(
        d, W / 2, 1545 * SCALE, "Cheers to 2027", font_script,
        (*CLOUD_WHITE, 255), shadow_fill=(*TEAL_DARK, 230), shadow_offset=(2 * SCALE, 3 * SCALE),
    )

    font_sub = load_font(CANVAS_FONTS / "InstrumentSerif-Italic.ttf", 34 * SCALE)
    draw_centered_text(d, W / 2, 1656 * SCALE, "new beginnings", font_sub, (*CLOUD_WHITE, 235))

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "03_newyear_2x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slot_boxes


# ---------------------------------------------------------------------------
# FRAME #4: New Year's Eve 4x6 (1200 x 1800 px, 4 heart slots)
# ---------------------------------------------------------------------------
def _make_woven_tartan(w: int, h: int) -> Image.Image:
    NAVY = np.array([24, 36, 58], dtype=np.float32)
    SLATE = np.array([46, 69, 107], dtype=np.float32)
    GOLD = np.array([212, 175, 90], dtype=np.float32)
    DEEP = np.array([15, 24, 40], dtype=np.float32)

    period = 120 * SCALE

    def sett_band(coords: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        slate_w = (
            ((coords >= 12 * SCALE) & (coords < 44 * SCALE))
            | ((coords >= 66 * SCALE) & (coords < 98 * SCALE))
        ).astype(np.float32)
        deep_w = ((coords >= 50 * SCALE) & (coords < 60 * SCALE)).astype(np.float32)
        gold_w = (
            ((coords >= 27 * SCALE) & (coords < 29 * SCALE))
            | ((coords >= 81 * SCALE) & (coords < 83 * SCALE))
        ).astype(np.float32)
        return slate_w, deep_w, gold_w

    sx, dx_band, gx = sett_band(np.arange(w) % period)
    sy, dy_band, gy = sett_band(np.arange(h) % period)

    img = np.broadcast_to(NAVY, (h, w, 3)).copy()
    slate_mix = np.clip(sx[None, :] * 0.45 + sy[:, None] * 0.45, 0, 0.85)[:, :, None]
    deep_mix = np.clip(dx_band[None, :] * 0.42 + dy_band[:, None] * 0.42, 0, 0.75)[:, :, None]
    gold_mix = np.clip(gx[None, :] * 0.65 + gy[:, None] * 0.65, 0, 0.90)[:, :, None]

    img = img * (1.0 - slate_mix) + SLATE * slate_mix
    img = img * (1.0 - deep_mix) + DEEP * deep_mix
    img = img * (1.0 - gold_mix) + GOLD * gold_mix

    yy, xx = np.mgrid[0:h, 0:w]
    twill = (((xx // SCALE + yy // SCALE) % 4) < 2).astype(np.float32)
    img += (twill[:, :, None] - 0.5) * 4.5

    rgba = np.dstack([np.clip(img, 0, 255).astype(np.uint8), np.full((h, w), 255, dtype=np.uint8)])
    return Image.fromarray(rgba, mode="RGBA")


def build_frame_04_nye_plaid() -> tuple[Path, list[tuple[int, int, int, int]]]:
    W1, H1 = 1200, 1800
    W, H = W1 * SCALE, H1 * SCALE

    NAVY_DARK = (16, 25, 42)
    GOLD_BRIGHT = (232, 203, 128)
    GOLD = (212, 175, 90)
    GOLD_SHADE = (158, 120, 46)
    IVORY = (248, 244, 236)

    canvas = _make_woven_tartan(W, H)
    d = ImageDraw.Draw(canvas)

    centers_1x = [(332, 415), (868, 415), (332, 965), (868, 965)]
    outer_hw1, outer_hh1 = 238, 224
    inner_hw1, inner_hh1 = 204, 192

    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)
    slot_boxes_1x: list[tuple[int, int, int, int]] = []

    for cx1, cy1 in centers_1x:
        cx, cy = cx1 * SCALE, cy1 * SCALE
        ohw, ohh = outer_hw1 * SCALE, outer_hh1 * SCALE
        ihw, ihh = inner_hw1 * SCALE, inner_hh1 * SCALE
        mhw, mhh = (ohw + ihw) / 2.0, (ohh + ihh) / 2.0

        outer_pts = heart_polygon(cx, cy, ohw, ohh)
        mid_pts = heart_polygon(cx, cy, mhw, mhh)
        inner_pts = heart_polygon(cx, cy, ihw, ihh)

        d.polygon(outer_pts, fill=(*NAVY_DARK, 255))
        d.line(outer_pts + [outer_pts[0]], fill=(*GOLD, 255), width=4 * SCALE)
        inset_pts = heart_polygon(cx, cy, ohw * 0.976, ohh * 0.976)
        d.line(inset_pts + [inset_pts[0]], fill=(*GOLD_SHADE, 220), width=2 * SCALE)

        pearls = evenly_spaced_along_closed_poly(mid_pts, 38)
        pr = 7.5 * SCALE
        for px, py in pearls:
            d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*GOLD_SHADE, 255))
            d.ellipse([px - pr * 0.82, py - pr * 0.82, px + pr * 0.68, py + pr * 0.68], fill=(*GOLD, 255))
            d.ellipse([px - pr * 0.45, py - pr * 0.55, px + pr * 0.15, py + pr * 0.05], fill=(*GOLD_BRIGHT, 255))

        d.line(inner_pts + [inner_pts[0]], fill=(*GOLD_BRIGHT, 255), width=3 * SCALE)
        hm_draw.polygon(inner_pts, fill=255)

        slot_boxes_1x.append((
            cx1 - inner_hw1 - 4,
            cy1 - inner_hh1 - 4,
            (inner_hw1 * 2) + 8,
            (inner_hh1 * 2) + 8,
        ))

    punch_alpha_hole(canvas, hole_mask)

    draw_faceted_gold_star(canvas, 108 * SCALE, 138 * SCALE, 52 * SCALE, angle_deg=-8)
    draw_faceted_gold_star(canvas, 1106 * SCALE, 692 * SCALE, 36 * SCALE, angle_deg=12)
    draw_faceted_gold_star(canvas, 112 * SCALE, 1250 * SCALE, 44 * SCALE, angle_deg=6)

    d = ImageDraw.Draw(canvas)
    font_script = load_font(WIN_FONTS / "FRSCRIPT.TTF", 162 * SCALE)
    draw_centered_text(
        d, W / 2, 1365 * SCALE, "New Year's Eve", font_script,
        (*IVORY, 255), shadow_fill=(*NAVY_DARK, 235), shadow_offset=(3 * SCALE, 4 * SCALE),
    )

    font_year = load_font(CANVAS_FONTS / "InstrumentSerif-Italic.ttf", 74 * SCALE)
    _, _, yw, yh = draw_centered_text(
        d, W / 2, 1575 * SCALE, "2027", font_year,
        (*GOLD_BRIGHT, 255), shadow_fill=(*NAVY_DARK, 220), shadow_offset=(2 * SCALE, 3 * SCALE),
    )

    rule_y = 1575 * SCALE + yh * 0.55
    gap = 28 * SCALE
    rule_len = 130 * SCALE
    left_x2 = (W - yw) / 2 - gap
    right_x1 = (W + yw) / 2 + gap
    d.line([(left_x2 - rule_len, rule_y), (left_x2, rule_y)], fill=(*GOLD, 210), width=2 * SCALE)
    d.line([(right_x1, rule_y), (right_x1 + rule_len, rule_y)], fill=(*GOLD, 210), width=2 * SCALE)

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "04_nye_plaid_4x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slot_boxes_1x


# ---------------------------------------------------------------------------
# FRAME #5: Soft Pink Stripes 4x6 (1200 x 1800 px, 4 slots 2x2)
# ---------------------------------------------------------------------------
def build_frame_05_pink() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Pastel pink & off-white vertical stripes, clean 2x2 windows, editorial script at bottom."""
    W1, H1 = 1200, 1800
    W, H = W1 * SCALE, H1 * SCALE

    PINK_STRIPE = (247, 210, 223)
    CREAM_WHITE = (255, 253, 253)
    ROSE = (217, 118, 151)
    ROSE_SHADE = (176, 82, 114)

    canvas = Image.new("RGBA", (W, H), (*CREAM_WHITE, 255))
    d = ImageDraw.Draw(canvas)

    stripe_w = 24 * SCALE
    for x in range(0, W, stripe_w * 2):
        d.rectangle([x, 0, x + stripe_w - 1, H], fill=(*PINK_STRIPE, 255))

    canvas = add_subtle_paper_grain(canvas, amplitude=1.4, seed=5)
    d = ImageDraw.Draw(canvas)

    # 2x2 balanced cutouts with crisp off-white inner mat
    slots_1x = [
        (70, 74, 514, 706),
        (616, 74, 514, 706),
        (70, 814, 514, 706),
        (616, 814, 514, 706),
    ]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)

    for sx1, sy1, sw1, sh1 in slots_1x:
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        d.rectangle([sx - 4 * SCALE, sy - 4 * SCALE, sx + sw + 4 * SCALE, sy + sh + 4 * SCALE], fill=(*CREAM_WHITE, 255))
        hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)

    punch_alpha_hole(canvas, hole_mask)

    # Dedicated clean footer plaque so script text never collides with stripes or bows
    d = ImageDraw.Draw(canvas)
    font_script = load_font(WIN_FONTS / "FRSCRIPT.TTF", 122 * SCALE)
    draw_centered_text(
        d, W / 2, 1592 * SCALE, "sweetest days", font_script,
        (*ROSE, 255), shadow_fill=(*CREAM_WHITE, 255), shadow_offset=(3 * SCALE, 3 * SCALE),
    )

    # Two petite satin bows flanking the title cleanly without overlapping any letters
    draw_satin_bow(canvas, 178 * SCALE, 1654 * SCALE, 92 * SCALE, angle_deg=-8, primary_rgb=ROSE, shade_rgb=ROSE_SHADE, highlight_rgb=(245, 178, 200))
    draw_satin_bow(canvas, 1022 * SCALE, 1654 * SCALE, 92 * SCALE, angle_deg=8, primary_rgb=ROSE, shade_rgb=ROSE_SHADE, highlight_rgb=(245, 178, 200))

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "05_pink_4x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #6: Burgundy Maroon 2x6 (600 x 1800 px, 3 slots)
# ---------------------------------------------------------------------------
def build_frame_06_maroon() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Deep burgundy wine matte stock, italic editorial title & date at top, 3 large portraits."""
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    BURGUNDY = (107, 15, 26)
    IVORY = (246, 237, 226)

    canvas = Image.new("RGBA", (W, H), (*BURGUNDY, 255))
    canvas = add_subtle_paper_grain(canvas, amplitude=1.8, seed=6)
    d = ImageDraw.Draw(canvas)

    font_title = load_font(CANVAS_FONTS / "InstrumentSerif-Italic.ttf", 78 * SCALE)
    draw_centered_text(d, W / 2, 54 * SCALE, "december", font_title, (*IVORY, 255))

    font_date = load_font(CANVAS_FONTS / "Lora-Italic.ttf", 24 * SCALE)
    draw_centered_text(d, W / 2, 164 * SCALE, "12 . 31 . 2026", font_date, (*IVORY, 220))

    slots_1x = [
        (46, 240, 508, 480),
        (46, 756, 508, 480),
        (46, 1272, 508, 480),
    ]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)
    for sx1, sy1, sw1, sh1 in slots_1x:
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)

    punch_alpha_hole(canvas, hole_mask)

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "06_maroon_3_2x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #7: Classic Black 2x6 (600 x 1800 px, 4 slots, zero ornaments)
# ---------------------------------------------------------------------------
def build_frame_07_black() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Pure classic black film strip with crisp thin hairline dividers, zero ornaments."""
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    BLACK = (16, 16, 18)
    HAIRLINE = (62, 62, 66)

    canvas = Image.new("RGBA", (W, H), (*BLACK, 255))
    d = ImageDraw.Draw(canvas)

    slots_1x = [(36, 36 + i * 412, 528, 384) for i in range(4)]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)

    for idx, (sx1, sy1, sw1, sh1) in enumerate(slots_1x):
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)
        if idx < 3:
            # Thin, crisp horizontal divider rule between photos
            div_y = sy + sh + 14 * SCALE
            d.line([(sx, div_y), (sx + sw, div_y)], fill=(*HAIRLINE, 255), width=max(1, SCALE))

    punch_alpha_hole(canvas, hole_mask)

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "07_black_4_2x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #8: Holiday Near-Black 2x6 (600 x 1800 px, 4 slots)
# ---------------------------------------------------------------------------
def build_frame_08_holiday() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Near-black matte stock, warm cream script 'Holiday' at bottom, tiny crisp border dots."""
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    CHARCOAL = (24, 23, 26)
    CREAM = (239, 229, 212)
    MUTED_GOLD = (184, 162, 122)

    canvas = Image.new("RGBA", (W, H), (*CHARCOAL, 255))
    canvas = add_subtle_paper_grain(canvas, amplitude=1.4, seed=8)
    d = ImageDraw.Draw(canvas)

    # Tiny evenly-spaced pinpoint dots along outer perimeter (Swiss precision)
    margin = 18 * SCALE
    dot_r = 2.6 * SCALE
    for x in np.linspace(margin, W - margin, 17):
        d.ellipse([x - dot_r, margin - dot_r, x + dot_r, margin + dot_r], fill=(*MUTED_GOLD, 215))
        d.ellipse([x - dot_r, H - margin - dot_r, x + dot_r, H - margin + dot_r], fill=(*MUTED_GOLD, 215))
    for y in np.linspace(margin, H - margin, 49)[1:-1]:
        d.ellipse([margin - dot_r, y - dot_r, margin + dot_r, y + dot_r], fill=(*MUTED_GOLD, 215))
        d.ellipse([W - margin - dot_r, y - dot_r, W - margin + dot_r, y + dot_r], fill=(*MUTED_GOLD, 215))

    slots_1x = [(44, 48 + i * 394, 512, 366) for i in range(4)]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)
    for sx1, sy1, sw1, sh1 in slots_1x:
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)

    punch_alpha_hole(canvas, hole_mask)

    d = ImageDraw.Draw(canvas)
    font_script = load_font(WIN_FONTS / "FRSCRIPT.TTF", 84 * SCALE)
    draw_centered_text(d, W / 2, 1648 * SCALE, "Holiday", font_script, (*CREAM, 255))

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "08_holiday_2x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #9: Duo White 2x6 (600 x 1800 px, 2 slots)
# ---------------------------------------------------------------------------
def build_frame_09_duo() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Minimalist pure white gallery stock, 2 large portraits, understated title & date at bottom."""
    W1, H1 = 600, 1800
    W, H = W1 * SCALE, H1 * SCALE

    WHITE = (250, 250, 249)
    INK = (43, 43, 46)
    MUTED = (138, 138, 144)

    canvas = Image.new("RGBA", (W, H), (*WHITE, 255))
    d = ImageDraw.Draw(canvas)

    slots_1x = [
        (46, 56, 508, 720),
        (46, 816, 508, 720),
    ]
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)
    for sx1, sy1, sw1, sh1 in slots_1x:
        sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, sw1 * SCALE, sh1 * SCALE
        hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)

    punch_alpha_hole(canvas, hole_mask)

    font_title = load_font(CANVAS_FONTS / "Lora-Italic.ttf", 44 * SCALE)
    draw_centered_text(d, W / 2, 1612 * SCALE, "just us", font_title, (*INK, 255))

    font_date = load_font(CANVAS_FONTS / "DMMono-Regular.ttf", 20 * SCALE)
    draw_centered_text(d, W / 2, 1680 * SCALE, "2026 . 12 . 23", font_date, (*MUTED, 255))

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "09_duo_2_2x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# FRAME #10: White 6-Grid 4x6 (1200 x 1800 px, 6 slots 2x3, equal margins)
# ---------------------------------------------------------------------------
def build_frame_10_grid6() -> tuple[Path, list[tuple[int, int, int, int]]]:
    """Pure Swiss 2x3 white grid with mathematically identical outer margins and gutters."""
    W1, H1 = 1200, 1800
    W, H = W1 * SCALE, H1 * SCALE

    WHITE = (255, 255, 255)
    HAIR = (232, 232, 232)

    canvas = Image.new("RGBA", (W, H), (*WHITE, 255))
    d = ImageDraw.Draw(canvas)

    # Exact uniform margin & gutter = 48px horizontally, 48px vertically:
    # W: 48 + 528 + 48 + 528 + 48 = 1200
    # H: 48 + 536 + 48 + 536 + 48 + 536 + 48 = 1800
    margin = 48
    cell_w, cell_h = 528, 536
    slots_1x: list[tuple[int, int, int, int]] = []
    hole_mask = Image.new("L", (W, H), 0)
    hm_draw = ImageDraw.Draw(hole_mask)

    for row in range(3):
        for col in range(2):
            sx1 = margin + col * (cell_w + margin)
            sy1 = margin + row * (cell_h + margin)
            slots_1x.append((sx1, sy1, cell_w, cell_h))
            sx, sy, sw, sh = sx1 * SCALE, sy1 * SCALE, cell_w * SCALE, cell_h * SCALE
            d.rectangle([sx - SCALE, sy - SCALE, sx + sw + SCALE, sy + sh + SCALE], outline=(*HAIR, 255), width=SCALE)
            hm_draw.rectangle([sx, sy, sx + sw, sy + sh], fill=255)

    punch_alpha_hole(canvas, hole_mask)

    final = canvas.resize((W1, H1), Image.Resampling.LANCZOS)
    out_path = OUT_DIR / "10_grid_6_4x6.png"
    final.save(out_path, format="PNG", dpi=DPI)
    return out_path, slots_1x


# ---------------------------------------------------------------------------
# Automated Spec Audit & App Integration
# ---------------------------------------------------------------------------
def audit_frame(path: Path, expected_size: tuple[int, int], slot_boxes: Iterable[tuple[int, int, int, int]]) -> None:
    with Image.open(path) as im:
        assert im.size == expected_size, f"{path.name}: expected {expected_size}, got {im.size}"
        assert im.mode == "RGBA", f"{path.name}: expected RGBA, got {im.mode}"
        dpi = im.info.get("dpi", (0, 0))
        assert abs(dpi[0] - 300) < 1 and abs(dpi[1] - 300) < 1, f"{path.name}: expected 300 DPI, got {dpi}"

        alpha = np.array(im.getchannel("A"))
        for idx, (sx, sy, sw, sh) in enumerate(slot_boxes, start=1):
            cx0 = sx + int(sw * 0.30)
            cx1 = sx + int(sw * 0.70)
            cy0 = sy + int(sh * 0.30)
            cy1 = sy + int(sh * 0.70)
            center_max_alpha = int(alpha[cy0:cy1, cx0:cx1].max())
            assert center_max_alpha == 0, f"{path.name} slot #{idx}: center obstructed (max alpha={center_max_alpha})"

    print(f"[AUDIT OK] {path.name} | {expected_size[0]}x{expected_size[1]} px @ 300 DPI | all {len(list(slot_boxes))} slot centers alpha=0")


FRAME_SPECS = [
    ("01_christmas_2x6", "Christmas 2x6", "คริสต์มาส 2×6 (4 รูป)", 600, 1800, "#B83B4A", build_frame_01_christmas),
    ("02_winter_4x6", "Winter 4x6", "วินเทอร์ 4×6 (4 รูป)", 1200, 1800, "#6094CA", build_frame_02_winter),
    ("03_newyear_2x6", "New Year 2x6", "ปีใหม่ 2×6 (4 รูป)", 600, 1800, "#357278", build_frame_03_newyear),
    ("04_nye_plaid_4x6", "New Year's Eve 4x6", "New Year's Eve 4×6 (4 รูป)", 1200, 1800, "#18243A", build_frame_04_nye_plaid),
    ("05_pink_4x6", "Soft Pink 4x6", "ชมพูหวาน 4×6 (4 รูป)", 1200, 1800, "#D97697", build_frame_05_pink),
    ("06_maroon_3_2x6", "Burgundy 2x6", "แดงเบอร์กันดี 2×6 (3 รูป)", 600, 1800, "#6B0F1A", build_frame_06_maroon),
    ("07_black_4_2x6", "Classic Black 2x6", "คลาสสิกดำ 2×6 (4 รูป)", 600, 1800, "#111111", build_frame_07_black),
    ("08_holiday_2x6", "Holiday 2x6", "Holiday 2×6 (4 รูป)", 600, 1800, "#18171A", build_frame_08_holiday),
    ("09_duo_2_2x6", "Minimal Duo 2x6", "Duo ขาว 2×6 (2 รูป)", 600, 1800, "#2B2B2E", build_frame_09_duo),
    ("10_grid_6_4x6", "Swiss Grid 4x6", "กริดขาว 4×6 (6 รูป)", 1200, 1800, "#94A3B8", build_frame_10_grid6),
]


def install_into_photobooth_app(manifest: list[dict]) -> None:
    """Remove old 4 starter frames and install all 10 new 300 DPI frames into app/web/static/frames/."""
    APP_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    for old_name in ("pastel_4cut.png", "mint_grid_2x2.png", "sunny_3cut.png", "lavender_4cut.png"):
        old_file = APP_FRAMES_DIR / old_name
        if old_file.exists():
            old_file.unlink()
            print(f"[REMOVED OLD] {old_name}")

    for item in manifest:
        src = OUT_DIR / item["overlay_file"]
        dst = APP_FRAMES_DIR / item["overlay_file"]
        shutil.copy2(src, dst)

    (APP_FRAMES_DIR / "frames.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[APP UPDATED] Installed {len(manifest)} frames into {APP_FRAMES_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["a", "all"], default="all")
    parser.add_argument("--install-app", action="store_true")
    args = parser.parse_args()

    selected = [s for s in FRAME_SPECS if args.phase == "all" or s[0] in ("01_christmas_2x6", "04_nye_plaid_4x6")]
    manifest: list[dict] = []

    for fid, name, name_th, w, h, accent, builder in selected:
        out_path, slots = builder()
        audit_frame(out_path, (w, h), slots)
        render_preview(out_path, slots, PREVIEWS_DIR / f"preview_{fid}.png")
        manifest.append(
            {
                "id": fid,
                "name": name,
                "name_th": name_th,
                "canvas_w": w,
                "canvas_h": h,
                "overlay_file": out_path.name,
                "preview_url": f"/static/frames/{out_path.name}",
                "slots": [{"x": s[0], "y": s[1], "w": s[2], "h": s[3]} for s in slots],
                "accent_color": accent,
            }
        )

    if args.install_app:
        install_into_photobooth_app(manifest)


if __name__ == "__main__":
    main()
