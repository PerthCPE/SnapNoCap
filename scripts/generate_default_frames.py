"""Generate 4 built-in Pastel Pop digital frame PNG overlays + frames.json.

Users can easily add more custom frames later by placing a transparent PNG in
app/web/static/frames/ and adding an entry to frames.json.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FRAMES_DIR = Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "frames"


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "arialbd.ttf",
        "arial.ttf",
        "DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _draw_sparkle(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: tuple[int, int, int, int]) -> None:
    pts = [
        (cx, cy - size),
        (cx + size // 3, cy - size // 3),
        (cx + size, cy),
        (cx + size // 3, cy + size // 3),
        (cx, cy + size),
        (cx - size // 3, cy + size // 3),
        (cx - size, cy),
        (cx - size // 3, cy - size // 3),
    ]
    draw.polygon(pts, fill=color)


def _draw_heart(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: tuple[int, int, int, int]) -> None:
    r = size // 2
    draw.ellipse([cx - size, cy - r, cx, cy + r], fill=color)
    draw.ellipse([cx, cy - r, cx + size, cy + r], fill=color)
    draw.polygon([(cx - size, cy + r // 4), (cx + size, cy + r // 4), (cx, cy + size + r // 2)], fill=color)


def _cut_transparent_slots(img: Image.Image, slots: list[dict], radius: int = 24, border_color: tuple[int, int, int, int] = (255, 255, 255, 255)) -> Image.Image:
    """Punch rounded transparent holes for each photo slot and draw a crisp inner frame border."""
    mask = Image.new("L", img.size, 255)
    mdraw = ImageDraw.Draw(mask)
    for s in slots:
        mdraw.rounded_rectangle(
            [s["x"], s["y"], s["x"] + s["w"], s["y"] + s["h"]],
            radius=radius,
            fill=0,
        )
    # Apply cutout mask to alpha channel
    r, g, b, a = img.split()
    new_alpha = Image.composite(a, Image.new("L", img.size, 0), mask)
    img.putalpha(new_alpha)

    # Draw crisp border around each cutout
    draw = ImageDraw.Draw(img)
    for s in slots:
        draw.rounded_rectangle(
            [s["x"] - 3, s["y"] - 3, s["x"] + s["w"] + 3, s["y"] + s["h"] + 3],
            radius=radius + 2,
            outline=border_color,
            width=6,
        )
    return img


def build_frames() -> None:
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    font_title = _load_font(44)
    font_sub = _load_font(24)
    font_big = _load_font(54)

    manifest = []

    # ------------------------------------------------------------------
    # 1. Pastel Pink 4-Cut Strip (680 x 1800, 4 slots)
    # ------------------------------------------------------------------
    w, h = 680, 1800
    slots_1 = [
        {"x": 55, "y": 140 + i * 375, "w": 570, "h": 345}
        for i in range(4)
    ]
    img1 = Image.new("RGBA", (w, h), (255, 214, 229, 255))
    d1 = ImageDraw.Draw(img1)
    # Subtle polka dots
    for y in range(20, h, 70):
        for x in range(20, w, 70):
            d1.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(255, 232, 241, 255))
    d1.rounded_rectangle([24, 24, w - 24, h - 24], radius=36, outline=(255, 143, 171, 255), width=8)
    _draw_heart(d1, 88, 72, 22, (255, 117, 151, 255))
    _draw_sparkle(d1, w - 85, 76, 24, (255, 196, 86, 255))
    d1.text((145, 52), "PASTEL 4-CUT", fill=(102, 51, 82, 255), font=font_title)
    d1.text((155, h - 110), "MEMORY PHOTO BOOTH", fill=(140, 74, 110, 255), font=font_sub)
    _draw_sparkle(d1, 100, h - 95, 18, (114, 239, 221, 255))
    _draw_heart(d1, w - 95, h - 98, 18, (255, 117, 151, 255))
    img1 = _cut_transparent_slots(img1, slots_1, radius=22, border_color=(255, 255, 255, 255))
    img1.save(FRAMES_DIR / "pastel_4cut.png")
    manifest.append(
        {
            "id": "pastel_4cut",
            "name": "Pastel Pink 4-Cut",
            "name_th": "แถบ 4 ช่อง พาสเทลชมพู",
            "canvas_w": w,
            "canvas_h": h,
            "overlay_file": "pastel_4cut.png",
            "preview_url": "/static/frames/pastel_4cut.png",
            "slots": slots_1,
            "accent_color": "#FF8FAB",
        }
    )

    # ------------------------------------------------------------------
    # 2. Mint Party 2x2 Grid (1200 x 1500, 4 slots)
    # ------------------------------------------------------------------
    w, h = 1200, 1500
    slots_2 = [
        {"x": 65, "y": 190, "w": 510, "h": 510},
        {"x": 625, "y": 190, "w": 510, "h": 510},
        {"x": 65, "y": 745, "w": 510, "h": 510},
        {"x": 625, "y": 745, "w": 510, "h": 510},
    ]
    img2 = Image.new("RGBA", (w, h), (206, 246, 238, 255))
    d2 = ImageDraw.Draw(img2)
    # Pastel confetti stripes
    for i in range(0, w + h, 140):
        d2.line([(i, 0), (0, i)], fill=(225, 252, 246, 255), width=26)
    d2.rounded_rectangle([28, 28, w - 28, h - 28], radius=44, outline=(86, 207, 189, 255), width=10)
    d2.rounded_rectangle([270, 58, w - 270, 148], radius=34, fill=(255, 255, 255, 255), outline=(86, 207, 189, 255), width=5)
    d2.text((355, 74), "MINT POP PARTY!", fill=(34, 116, 108, 255), font=font_big)
    _draw_sparkle(d2, 160, 102, 28, (255, 196, 86, 255))
    _draw_sparkle(d2, w - 160, 102, 28, (255, 143, 171, 255))
    d2.text((400, h - 135), "GOOD VIBES  •  SMILE BIG!", fill=(45, 128, 120, 255), font=font_sub)
    img2 = _cut_transparent_slots(img2, slots_2, radius=28, border_color=(255, 255, 255, 255))
    img2.save(FRAMES_DIR / "mint_grid_2x2.png")
    manifest.append(
        {
            "id": "mint_grid_2x2",
            "name": "Mint Party 2x2",
            "name_th": "ตาราง 2x2 มิ้นต์ปาร์ตี้",
            "canvas_w": w,
            "canvas_h": h,
            "overlay_file": "mint_grid_2x2.png",
            "preview_url": "/static/frames/mint_grid_2x2.png",
            "slots": slots_2,
            "accent_color": "#56CFBD",
        }
    )

    # ------------------------------------------------------------------
    # 3. Sunny Peach 3-Cut Polaroid (740 x 1800, 3 slots)
    # ------------------------------------------------------------------
    w, h = 740, 1800
    slots_3 = [
        {"x": 65, "y": 150 + i * 485, "w": 610, "h": 440}
        for i in range(3)
    ]
    img3 = Image.new("RGBA", (w, h), (255, 243, 214, 255))
    d3 = ImageDraw.Draw(img3)
    d3.rounded_rectangle([26, 26, w - 26, h - 26], radius=40, outline=(255, 181, 107, 255), width=10)
    d3.text((155, 58), "SUNNY 3-CUT", fill=(168, 86, 36, 255), font=font_big)
    _draw_sparkle(d3, 95, 86, 24, (255, 143, 171, 255))
    _draw_sparkle(d3, w - 95, 86, 24, (255, 143, 171, 255))
    d3.text((195, h - 120), "BEST DAY EVER  •  ZV-E10", fill=(168, 98, 48, 255), font=font_sub)
    img3 = _cut_transparent_slots(img3, slots_3, radius=26, border_color=(255, 255, 255, 255))
    img3.save(FRAMES_DIR / "sunny_3cut.png")
    manifest.append(
        {
            "id": "sunny_3cut",
            "name": "Sunny 3-Cut",
            "name_th": "แถบ 3 ช่อง ซันนี่พีช",
            "canvas_w": w,
            "canvas_h": h,
            "overlay_file": "sunny_3cut.png",
            "preview_url": "/static/frames/sunny_3cut.png",
            "slots": slots_3,
            "accent_color": "#FFB56B",
        }
    )

    # ------------------------------------------------------------------
    # 4. Lavender Dream 2x2 (1200 x 1500, 4 slots)
    # ------------------------------------------------------------------
    w, h = 1200, 1500
    slots_4 = [
        {"x": 65, "y": 190, "w": 510, "h": 510},
        {"x": 625, "y": 190, "w": 510, "h": 510},
        {"x": 65, "y": 745, "w": 510, "h": 510},
        {"x": 625, "y": 745, "w": 510, "h": 510},
    ]
    img4 = Image.new("RGBA", (w, h), (233, 222, 255, 255))
    d4 = ImageDraw.Draw(img4)
    # Starry lavender background
    for i in range(28):
        angle = i * 1.15
        sx = int((i * 97) % (w - 80) + 40)
        sy = int((math.sin(angle) * 0.5 + 0.5) * (h - 80) + 40)
        _draw_sparkle(d4, sx, sy, 14 + (i % 3) * 5, (255, 255, 255, 200))
    d4.rounded_rectangle([28, 28, w - 28, h - 28], radius=44, outline=(168, 139, 250, 255), width=10)
    d4.text((325, 72), "LAVENDER DREAM", fill=(91, 61, 158, 255), font=font_big)
    _draw_heart(d4, 240, 96, 24, (255, 143, 171, 255))
    _draw_heart(d4, w - 240, 96, 24, (255, 143, 171, 255))
    d4.text((420, h - 135), "SWEET MEMORIES FOREVER", fill=(108, 78, 175, 255), font=font_sub)
    img4 = _cut_transparent_slots(img4, slots_4, radius=28, border_color=(255, 255, 255, 255))
    img4.save(FRAMES_DIR / "lavender_4cut.png")
    manifest.append(
        {
            "id": "lavender_4cut",
            "name": "Lavender Dream",
            "name_th": "ตาราง 2x2 ลาเวนเดอร์ดรีม",
            "canvas_w": w,
            "canvas_h": h,
            "overlay_file": "lavender_4cut.png",
            "preview_url": "/static/frames/lavender_4cut.png",
            "slots": slots_4,
            "accent_color": "#A88BFA",
        }
    )

    (FRAMES_DIR / "frames.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Generated {len(manifest)} Pastel Pop digital frames in {FRAMES_DIR}")


if __name__ == "__main__":
    build_frames()
