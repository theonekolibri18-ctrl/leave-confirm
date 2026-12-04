"""Farben und Stylesheet – dunkel, mit Kolibri-Verlauf (Türkis → Violett)."""

BG = "#0d0e13"
SIDEBAR = "#111219"
CARD = "#161821"
CARD2 = "#1d202b"
BORDER = "#262a37"
TEXT = "#e9ebf3"
MUTED = "#8b91a7"
ACC1 = "#22d3b4"
ACC2 = "#8b5cf6"
GOOD = "#3ddc84"
WARN = "#f5a524"
BAD = "#f2555a"

GRAD = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACC1}, stop:1 {ACC2})"

QSS = f"""
* {{ font-family: "Manrope", "Segoe UI"; color: {TEXT}; font-size: 13px; }}
QMainWindow, #root {{ background: {BG}; }}
QWidget#page {{ background: {BG}; }}
#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QLabel#logo {{ font-size: 19px; font-weight: 800; }}
QLabel#logosub {{ color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 2px; }}

QPushButton#nav {{
    text-align: left; padding: 11px 14px; border: none; border-radius: 10px;
    background: transparent; color: {MUTED}; font-weight: 700; font-size: 14px;
}}
QPushButton#nav:hover {{ background: {CARD}; color: {TEXT}; }}
QPushButton#nav:checked {{
    color: {TEXT};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(34,211,180,0.20), stop:1 rgba(139,92,246,0.12));
}}

#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
QLabel#h1 {{ font-size: 24px; font-weight: 800; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small {{ color: {MUTED}; font-size: 12px; }}
QLabel#cardtitle {{ color: {MUTED}; font-size: 12px; font-weight: 700; letter-spacing: 1px; }}
QLabel#big {{ font-size: 30px; font-weight: 800; }}
QLabel#rowtitle {{ font-size: 14px; font-weight: 700; }}
QLabel#value {{ font-weight: 700; }}
QLabel#chip {{
    background: {CARD2}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 2px 9px; font-size: 12px; font-weight: 700;
}}
QLabel#badge {{
    background: {CARD2}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 1px 8px; font-size: 11px; font-weight: 700; color: {MUTED};
}}
QLabel#badgeacc {{
    background: rgba(34,211,180,0.12); border: 1px solid rgba(34,211,180,0.35); border-radius: 8px;
    padding: 1px 8px; font-size: 11px; font-weight: 700; color: {ACC1};
}}
QLabel#banner {{ border-radius: 10px; padding: 10px 14px; font-weight: 600; }}
QLabel#banner[kind="ok"] {{ background: rgba(61,220,132,0.10); border: 1px solid rgba(61,220,132,0.35); color: {GOOD}; }}
QLabel#banner[kind="warn"] {{ background: rgba(245,165,36,0.10); border: 1px solid rgba(245,165,36,0.35); color: {WARN}; }}
QLabel#banner[kind="info"] {{ background: rgba(139,92,246,0.10); border: 1px solid rgba(139,92,246,0.35); color: #c4b5fd; }}

QPushButton#primary {{
    background: {GRAD}; color: #0b0c10; border: none; border-radius: 10px;
    padding: 9px 18px; font-weight: 800;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4be3c8, stop:1 #a17cf8);
}}
QPushButton#primary:disabled {{ background: #2a2e3b; color: {MUTED}; }}
QPushButton#ghost {{
    background: {CARD2}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 9px 16px; font-weight: 700;
}}
QPushButton#ghost:hover {{ border-color: {ACC1}; }}
QPushButton#ghost:disabled {{ color: {MUTED}; }}
QPushButton#seg {{
    background: transparent; border: none; border-radius: 8px; padding: 7px 16px;
    color: {MUTED}; font-weight: 700;
}}
QPushButton#seg:checked {{ background: {CARD2}; color: {TEXT}; }}
QFrame#segbar {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 11px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #363b4d; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 6px; border: 1px solid #3a3f52; background: {CARD2};
}}
QCheckBox::indicator:hover {{ border-color: {ACC1}; }}
QCheckBox::indicator:checked {{ background: {ACC1}; border-color: {ACC1}; }}

QToolTip {{ background: {CARD2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; border-radius: 6px; }}
QMessageBox {{ background: {CARD}; }}
QMessageBox QLabel {{ font-size: 13px; }}
QMessageBox QPushButton {{
    background: {CARD2}; border: 1px solid {BORDER}; border-radius: 8px; padding: 7px 16px;
    font-weight: 700; min-width: 80px;
}}
QMessageBox QPushButton:hover {{ border-color: {ACC1}; }}
"""
