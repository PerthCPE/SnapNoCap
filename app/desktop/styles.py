"""SnapNoCap Qt Stylesheet (QSS) and tilted SVG mascot definitions."""

from __future__ import annotations

APP_QSS = """
QWidget {
    font-family: "Prompt", "Tahoma", "Noto Sans Thai", "Segoe UI", sans-serif;
    color: #43405f;
}

QMainWindow, QWidget#RootWindow {
    background-color: #d9ebfa;
}

QFrame#OperatorBar {
    background-color: #fffdf7;
    border-bottom: 2px solid #c5ddf2;
}

QFrame#StageCard {
    background-color: #fffdf7;
    border-radius: 28px;
    border: 2px solid #c5ddf2;
}

QLabel#ScreenHeading {
    font-size: 28px;
    font-weight: 700;
    color: #43405f;
}

QLabel#ScreenBrand {
    font-size: 16px;
    font-weight: 600;
    color: #56719f;
}

QLabel#LockedPill {
    background-color: #ffd3de;
    color: #43405f;
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 13px;
    font-weight: 700;
}

QLabel#LiveViewFrame {
    background-color: #eef6fd;
    border: 7px solid #cfe6fb;
    border-radius: 24px;
}

/* Tactile 3D Pill Buttons */
QPushButton.PinkBtn {
    background-color: #ffadc4;
    color: #43405f;
    border: none;
    border-bottom: 5px solid #e58aa5;
    border-radius: 28px;
    font-size: 20px;
    font-weight: 700;
    padding: 10px 24px;
}
QPushButton.PinkBtn:hover { background-color: #ffb8cc; }
QPushButton.PinkBtn:pressed { border-bottom: 2px solid #e58aa5; padding-top: 13px; }
QPushButton.PinkBtn:disabled { background-color: #f3d5df; border-bottom: 3px solid #dec0cb; color: #8c879e; }

QPushButton.YellowBtn {
    background-color: #ffeaa0;
    color: #43405f;
    border: none;
    border-bottom: 5px solid #e3c558;
    border-radius: 24px;
    font-size: 22px;
    font-weight: 700;
}
QPushButton.YellowBtn:hover { background-color: #fff0b8; }
QPushButton.YellowBtn:disabled { background-color: #f4edd4; border-bottom: 3px solid #dfd7ba; color: #a09986; }

QPushButton.OpBtn {
    background-color: #eef6fd;
    color: #43405f;
    border: none;
    border-bottom: 3px solid #c5ddf2;
    border-radius: 16px;
    font-size: 13px;
    font-weight: 600;
    padding: 6px 14px;
}
QPushButton.OpBtn:hover { background-color: #e2f0fc; }

QPushButton.OpPinkBtn {
    background-color: #ffadc4;
    color: #43405f;
    border: none;
    border-bottom: 3px solid #e58aa5;
    border-radius: 16px;
    font-size: 13px;
    font-weight: 700;
    padding: 6px 14px;
}
QPushButton.OpPinkBtn:hover { background-color: #ffb8cc; }

QPushButton.OpMintBtn {
    background-color: #c9f0dd;
    color: #43405f;
    border: none;
    border-bottom: 3px solid #8fd4b4;
    border-radius: 14px;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 11px;
}

QComboBox#CameraSelect {
    background-color: #eef6fd;
    border: 2px solid #cfe6fb;
    border-radius: 14px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 600;
    min-width: 170px;
}
"""

# Inline SVG artwork from SnapNoCap UI (rendered once to rotated QPixmap -> zero CPU overhead on Pi 3!)
SVG_ASSETS: dict[str, str] = {
    "bow_pink": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 72 52">
      <g fill="#ff8fae" stroke="#43405f" stroke-width="2" stroke-linejoin="round">
        <path d="M32 22L22 45l8-3 4 7 4-25zM40 22l10 23-8-3-4 7-4-25z"/>
        <path d="M36 20C26 4 6 2 7 17s19 14 29 3zM36 20C46 4 66 2 65 17s-19 14-29 3z"/>
        <rect x="29" y="13" width="14" height="15" rx="6"/>
      </g></svg>""",
    "bow_blue": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 72 52">
      <g fill="#8fc1ee" stroke="#43405f" stroke-width="2" stroke-linejoin="round">
        <path d="M32 22L22 45l8-3 4 7 4-25zM40 22l10 23-8-3-4 7-4-25z"/>
        <path d="M36 20C26 4 6 2 7 17s19 14 29 3zM36 20C46 4 66 2 65 17s-19 14-29 3z"/>
        <rect x="29" y="13" width="14" height="15" rx="6"/>
      </g></svg>""",
    "camera": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 156 108">
      <g stroke="#43405f" stroke-width="3" stroke-linejoin="round">
        <path fill="#b9dbf8" d="M34 26l10-18h38l10 18z"/>
        <rect x="6" y="24" width="122" height="78" rx="18" fill="#ffadc4"/>
        <circle cx="67" cy="64" r="29" fill="#fffdf7"/>
        <circle cx="67" cy="64" r="18" fill="#43405f"/>
        <rect x="100" y="36" width="18" height="12" rx="4" fill="#ffe79a"/>
      </g>
      <circle cx="74" cy="57" r="6" fill="#fff"/>
      <path fill="#ffc94d" d="M132 2l5 16 16 5-16 5-5 16-5-16-16-5 16-5z"/></svg>""",
    "cloud": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 90">
      <path fill="#cfe6fb" stroke="#43405f" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" d="M28 74C2 74 2 40 30 40 32 10 72 6 80 34c28-6 34 40 2 40z"/>
      <g fill="#43405f"><circle cx="39" cy="52" r="3.5"/><circle cx="69" cy="52" r="3.5"/></g>
      <path d="M48 58q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="30" cy="61" r="6"/><circle cx="78" cy="61" r="6"/></g></svg>""",
    "heart": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 96">
      <path fill="#ffadc4" stroke="#43405f" stroke-width="3" stroke-linejoin="round" d="M52 90C-18 46 22-6 52 26 82-6 122 46 52 90z"/>
      <g fill="#43405f"><circle cx="37" cy="40" r="3.5"/><circle cx="67" cy="40" r="3.5"/></g>
      <path d="M46 46q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="28" cy="49" r="6"/><circle cx="76" cy="49" r="6"/></g></svg>""",
    "cat": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 104">
      <path fill="#ffeaa0" stroke="#43405f" stroke-width="3" stroke-linejoin="round" d="M14 50L18 10l24 16q10-3 20 0l24-16 4 40c8 30-12 48-38 48S6 80 14 50z"/>
      <g fill="#43405f"><circle cx="37" cy="62" r="3.5"/><circle cx="67" cy="62" r="3.5"/></g>
      <path d="M46 68q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="28" cy="71" r="6"/><circle cx="76" cy="71" r="6"/></g></svg>""",
    "bunny": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 116">
      <g fill="#fff" stroke="#43405f" stroke-width="3" stroke-linejoin="round">
        <ellipse cx="36" cy="30" rx="12" ry="28"/><ellipse cx="68" cy="30" rx="12" ry="28"/><ellipse cx="52" cy="78" rx="42" ry="34"/>
      </g>
      <g fill="#43405f"><circle cx="37" cy="74" r="3.5"/><circle cx="67" cy="74" r="3.5"/></g>
      <path d="M46 80q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="28" cy="83" r="6"/><circle cx="76" cy="83" r="6"/></g></svg>""",
    "balloon": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 134">
      <path fill="#ffadc4" stroke="#43405f" stroke-width="3" stroke-linejoin="round" d="M40 70C-12 36 18-6 40 20 62-6 92 36 40 70z"/>
      <path fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round" d="M40 70q-14 18 0 32t-4 30"/></svg>""",
    "star": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 100">
      <path fill="#ffeaa0" stroke="#43405f" stroke-width="3" stroke-linejoin="round" d="M52 6l13 28 31 4-23 21 6 31-27-15-27 15 6-31L8 38l31-4z"/>
      <g fill="#43405f"><circle cx="37" cy="52" r="3.5"/><circle cx="67" cy="52" r="3.5"/></g>
      <path d="M46 58q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="28" cy="61" r="6"/><circle cx="76" cy="61" r="6"/></g></svg>""",
    "bear": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 102">
      <g fill="#f4d7bc" stroke="#43405f" stroke-width="3" stroke-linejoin="round">
        <circle cx="22" cy="24" r="17"/><circle cx="82" cy="24" r="17"/><circle cx="52" cy="58" r="42"/>
      </g>
      <g fill="#43405f"><circle cx="37" cy="54" r="3.5"/><circle cx="67" cy="54" r="3.5"/></g>
      <path d="M46 60q6 7 12 0" fill="none" stroke="#43405f" stroke-width="3" stroke-linecap="round"/>
      <g fill="#ff8fae" opacity=".55"><circle cx="28" cy="63" r="6"/><circle cx="76" cy="63" r="6"/></g></svg>""",
}
