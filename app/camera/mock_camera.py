"""Mock camera driver for Windows development & automated testing.

Generates lively Pastel Pop animated Live View frames and distinct 3:2 studio
portrait cards for each of the 10 shots so the full Photo Booth workflow
(including 1.4x BTS GIF recording and frame compositing) can be verified
without a physical Sony ZV-E10 attached.
"""

from __future__ import annotations

import io
import math
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.camera.base import BaseCamera

# Cheerful pastel palettes for the 10 simulated shots
_SHOT_PALETTES = [
    ((255, 209, 220), (255, 138, 171), "Peace & Smile!"),
    ((199, 240, 232), (96, 198, 180), "Heart Hands!"),
    ((255, 235, 183), (247, 178, 103), "Big Laugh!"),
    ((218, 204, 255), (155, 126, 222), "Cool Pose!"),
    ((198, 229, 255), (108, 179, 242), "Wink Shot!"),
    ((255, 214, 196), (242, 132, 130), "Party Time!"),
    ((224, 245, 200), (132, 195, 110), "Jump High!"),
    ((255, 204, 240), (229, 115, 188), "Besties!"),
    ((255, 240, 210), (235, 160, 90), "Silly Face!"),
    ((205, 235, 245), (90, 165, 205), "Final Finale!"),
]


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


class MockCamera(BaseCamera):
    """Simulated Sony ZV-E10 camera for local testing and CI."""

    def __init__(self) -> None:
        self._start_ts = time.monotonic()

    @property
    def driver_name(self) -> str:
        return "mock (Simulated ZV-E10)"

    def is_connected(self) -> bool:
        return True

    def _draw_character(
        self,
        draw: ImageDraw.ImageDraw,
        cx: int,
        cy: int,
        scale: float,
        accent: tuple[int, int, int],
        phase: float,
    ) -> None:
        """Draw a cute smiling studio character that gently bobs in Live View."""
        bob = int(math.sin(phase * 2.5) * 14 * scale)
        cy = cy + bob

        # Shoulders
        sw = int(170 * scale)
        sh = int(120 * scale)
        draw.rounded_rectangle(
            [cx - sw, cy + int(70 * scale), cx + sw, cy + int(70 * scale) + sh],
            radius=int(60 * scale),
            fill=accent,
        )
        # Head
        hr = int(95 * scale)
        draw.ellipse(
            [cx - hr, cy - hr, cx + hr, cy + hr],
            fill=(255, 246, 238),
            outline=(70, 60, 80),
            width=max(2, int(4 * scale)),
        )
        # Rosy cheeks
        cr = int(16 * scale)
        draw.ellipse(
            [cx - int(58 * scale) - cr, cy + int(10 * scale) - cr, cx - int(58 * scale) + cr, cy + int(10 * scale) + cr],
            fill=(255, 175, 195),
        )
        draw.ellipse(
            [cx + int(58 * scale) - cr, cy + int(10 * scale) - cr, cx + int(58 * scale) + cr, cy + int(10 * scale) + cr],
            fill=(255, 175, 195),
        )
        # Eyes
        er = int(10 * scale)
        draw.ellipse([cx - int(36 * scale) - er, cy - int(18 * scale) - er, cx - int(36 * scale) + er, cy - int(18 * scale) + er], fill=(55, 45, 65))
        draw.ellipse([cx + int(36 * scale) - er, cy - int(18 * scale) - er, cx + int(36 * scale) + er, cy - int(18 * scale) + er], fill=(55, 45, 65))
        # Smile arc
        draw.arc(
            [cx - int(32 * scale), cy - int(2 * scale), cx + int(32 * scale), cy + int(42 * scale)],
            start=15,
            end=165,
            fill=(55, 45, 65),
            width=max(2, int(5 * scale)),
        )

    def get_preview_frame(self) -> bytes | None:
        """Render a smooth animated 640x426 Live View JPEG frame."""
        t = time.monotonic() - self._start_ts
        w, h = 640, 426
        img = Image.new("RGB", (w, h), (255, 238, 245))
        draw = ImageDraw.Draw(img)

        # Animated pastel bubbles in background
        bubble_colors = [(255, 214, 230), (206, 242, 235), (255, 241, 198), (225, 214, 255)]
        for i, col in enumerate(bubble_colors):
            bx = int((w * (0.18 + 0.22 * i)) + math.sin(t * (1.1 + i * 0.3) + i) * 35)
            by = int((h * (0.28 + 0.14 * (i % 2))) + math.cos(t * (1.3 + i * 0.2) + i) * 28)
            r = 52 + (i % 3) * 14
            draw.ellipse([bx - r, by - r, bx + r, by + r], fill=col)

        self._draw_character(draw, w // 2, h // 2 + 15, scale=0.85, accent=(255, 143, 171), phase=t)

        # HUD badge
        font_sm = _load_font(18)
        now_str = datetime.now().strftime("%H:%M:%S.%f")[:-4]
        draw.rounded_rectangle([16, 16, 285, 50], radius=12, fill=(55, 45, 70))
        draw.text((28, 23), f"ZV-E10 MOCK LIVE  {now_str}", fill=(255, 255, 255), font=font_sm)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=78)
        return buf.getvalue()

    def capture_image(self, output_path: Path, shot_index: int = 1) -> Path:
        """Generate a crisp 1500x1000 (3:2) simulated full-res photo."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        bg, accent, caption = _SHOT_PALETTES[(shot_index - 1) % len(_SHOT_PALETTES)]
        w, h = 1500, 1000
        img = Image.new("RGB", (w, h), bg)
        draw = ImageDraw.Draw(img)

        # Decorative pastel confetti circles
        for i in range(14):
            angle = (i / 14.0) * math.tau + shot_index * 0.5
            cx = int(w / 2 + math.cos(angle) * (480 + (i % 3) * 70))
            cy = int(h / 2 + math.sin(angle) * (310 + (i % 2) * 55))
            r = 32 + (i % 4) * 14
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255))

        # Subtle inner card border
        draw.rounded_rectangle([40, 40, w - 40, h - 40], radius=36, outline=(255, 255, 255), width=8)

        # Character with slight pose shift per shot
        self._draw_character(draw, w // 2, h // 2 - 10, scale=2.0, accent=accent, phase=shot_index * 0.9)

        # Shot badge & caption
        font_lg = _load_font(56)
        font_md = _load_font(36)
        draw.rounded_rectangle([75, 72, 370, 152], radius=24, fill=accent)
        draw.text((112, 88), f"SHOT #{shot_index:02d}", fill=(255, 255, 255), font=font_lg)
        draw.text((75, h - 125), f"{caption}  •  Sony ZV-E10 Mock", fill=(65, 55, 78), font=font_md)

        img.save(output_path, format="JPEG", quality=92)
        return output_path
