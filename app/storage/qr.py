"""QR Code generator and Raspberry Pi LAN IP auto-detection."""

from __future__ import annotations

import socket
from pathlib import Path

import qrcode


def detect_local_ip() -> str:
    """Detect the primary LAN IP address of this machine (Raspberry Pi or PC)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def build_local_gallery_url(session_id: str, port: int, public_base_url: str = "") -> str:
    """Return the URL guests scan to download photos from this Pi."""
    if public_base_url:
        return f"{public_base_url.rstrip('/')}/s/{session_id}"
    ip = detect_local_ip()
    return f"http://{ip}:{port}/s/{session_id}"


def generate_qr_png(url: str, output_path: Path) -> Path:
    """Generate a high-contrast, easy-to-scan QR Code PNG."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#3D2C4E", back_color="#FFFFFF")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)
    return output_path
