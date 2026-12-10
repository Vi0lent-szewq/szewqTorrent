"""Tema oscuro moderno e iconos vectoriales (sin archivos externos)."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

ACCENT = "#4f8cff"
ACCENT_2 = "#7c5cff"
DOWN = "#3ddc97"
UP = "#ff9f43"
ERROR = "#ff5c6c"
WARN = "#ffcc4d"
BG = "#14161c"
BG_2 = "#1b1e26"
BG_3 = "#232733"
BORDER = "#2c3140"
TEXT = "#e6e9f0"
TEXT_DIM = "#8b93a7"

STATUS_COLORS = {
    "downloading": DOWN,
    "seeding": ACCENT,
    "paused": TEXT_DIM,
    "error": ERROR,
}

# Trazos estilo "lucide" (24x24, stroke). {c} = color.
_ICONS = {
    "add": '<path d="M12 5v14M5 12h14"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11v6M9 14h6"/>',
    "magnet": '<path d="M6 15V9a6 6 0 0 1 12 0v6"/><path d="M6 15a6 6 0 0 0 12 0"/><path d="M6 9h4M14 9h4"/>',
    "play": '<path d="M7 4.5v15l12-7.5z" fill="{c}"/>',
    "pause": '<rect x="6" y="5" width="4" height="14" rx="1" fill="{c}"/><rect x="14" y="5" width="4" height="14" rx="1" fill="{c}"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "down": '<path d="M12 5v14M19 12l-7 7-7-7"/>',
    "top": '<path d="M5 4h14M12 20V9M6 14l6-6 6 6"/>',
    "bottom": '<path d="M5 20h14M12 4v11M6 10l6 6 6-6"/>',
    "all": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
    "error": '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.5"/>',
    "seed": '<path d="M12 20V10M7 14l5-5 5 5M5 4h14"/>',
    "bolt": '<path d="M13 2L4 14h7l-1 8 9-12h-7z" fill="{c}" fill-opacity=".15"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    "link": '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
    "refresh": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
    "speed": '<path d="M12 14l4-4"/><path d="M3.3 17a9 9 0 1 1 17.4 0"/>',
    "power": '<path d="M12 3v9"/><path d="M6.3 6.3a8 8 0 1 0 11.4 0"/>',
    "window": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "users": '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-4-6.3"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
}

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
<defs>
 <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#4f8cff"/><stop offset="1" stop-color="#7c5cff"/>
 </linearGradient>
</defs>
<rect x="8" y="8" width="240" height="240" rx="56" fill="url(#g)"/>
<path d="M146 40 L74 140 h46 l-12 76 l74 -104 h-48 z" fill="#ffffff"/>
</svg>"""


def _svg(name: str, color: str) -> bytes:
    body = _ICONS[name].replace("{c}", color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    ).encode()


def render_svg(data: bytes, size: int) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(data))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


@lru_cache(maxsize=256)
def icon(name: str, color: str = TEXT) -> QIcon:
    ic = QIcon()
    for size in (16, 20, 24, 32, 48):
        ic.addPixmap(render_svg(_svg(name, color), size), QIcon.Normal)
        ic.addPixmap(render_svg(_svg(name, TEXT_DIM if color == TEXT else color), size), QIcon.Disabled)
    return ic


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    ic = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(render_svg(LOGO_SVG.encode(), size))
    return ic


@lru_cache(maxsize=16)
def dot(color: str, size: int = 10) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return pm


def apply_theme(app) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.WindowText, QColor(TEXT))
    pal.setColor(QPalette.Base, QColor(BG_2))
    pal.setColor(QPalette.AlternateBase, QColor("#1f232c"))
    pal.setColor(QPalette.ToolTipBase, QColor(BG_3))
    pal.setColor(QPalette.ToolTipText, QColor(TEXT))
    pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.Button, QColor(BG_3))
    pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.Link, QColor(ACCENT))
    pal.setColor(QPalette.PlaceholderText, QColor(TEXT_DIM))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#5b6275"))
    app.setPalette(pal)
    app.setStyleSheet(QSS + _checkmark_qss())


def _checkmark_qss() -> str:
    """Las hojas de estilo Qt solo aceptan imágenes desde archivo: generamos la marca una vez."""
    import os
    import tempfile

    path = os.path.join(tempfile.gettempdir(), "szewqTorrent_check_v1.png")
    try:
        if not os.path.isfile(path):
            svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                   b'stroke="#ffffff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">'
                   b'<path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')
            if not render_svg(svg, 32).save(path, "PNG"):
                return ""
    except OSError:
        return ""
    url = path.replace("\\", "/")
    return (
        f"QCheckBox::indicator:checked, QTreeView::indicator:checked "
        f"{{ image: url({url}); }}"
    )


QSS = f"""
* {{ outline: 0; }}
QWidget {{ font-size: 10pt; }}
QMainWindow, QDialog {{ background: {BG}; }}
QToolTip {{ background: {BG_3}; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px 8px; border-radius: 6px; }}

QToolBar {{ background: {BG}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px 10px; spacing: 4px; }}
QToolBar::separator {{ background: {BORDER}; width: 1px; margin: 6px 6px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 6px 9px; color: {TEXT}; }}
QToolButton:hover {{ background: {BG_3}; border-color: {BORDER}; }}
QToolButton:pressed {{ background: #2b3040; }}
QToolButton:disabled {{ color: #5b6275; }}
QToolButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT}, stop:1 {ACCENT_2}); color: white; font-weight: 600; padding: 6px 12px; }}
QToolButton#primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #6a9dff, stop:1 #8f74ff); }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {BG_2}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 8px;
    color: {TEXT}; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit#search {{ border-radius: 15px; padding: 5px 12px; min-width: 220px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {BG_2}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 16px; border: none; }}

QPushButton {{ background: {BG_3}; border: 1px solid {BORDER}; border-radius: 8px; padding: 7px 16px; color: {TEXT}; }}
QPushButton:hover {{ background: #2b3040; border-color: #3a4155; }}
QPushButton:pressed {{ background: #323848; }}
QPushButton:default, QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton:default:hover, QPushButton#primary:hover {{ background: #6a9dff; }}
QPushButton#danger {{ background: {ERROR}; border-color: {ERROR}; color: white; font-weight: 600; }}
QPushButton:disabled {{ color: #5b6275; background: {BG_2}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTreeView::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a5168; background: {BG_2}; }}
QCheckBox::indicator:checked, QTreeView::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox::indicator:indeterminate, QTreeView::indicator:indeterminate {{ background: #33507f; border-color: {ACCENT}; }}

QTableView, QTreeView, QListView {{
    background: {BG_2}; alternate-background-color: #1e2129; border: none; color: {TEXT};
    selection-background-color: #2a3b5e; selection-color: {TEXT}; gridline-color: transparent;
}}
QTableView::item, QTreeView::item {{ padding: 0 6px; border: none; }}
QTableView::item:selected, QTreeView::item:selected {{ background: #2a3b5e; }}
QTableView::item:hover, QTreeView::item:hover {{ background: #232a3a; }}
QHeaderView {{ background: {BG_2}; border: none; }}
QHeaderView::section {{ background: {BG_2}; color: {TEXT_DIM}; border: none; border-bottom: 1px solid {BORDER};
    padding: 7px 8px; font-weight: 600; font-size: 9pt; }}
QHeaderView::section:hover {{ color: {TEXT}; }}
QTableCornerButton::section {{ background: {BG_2}; border: none; }}

QListWidget#sidebar {{ background: {BG}; border: none; border-right: 1px solid {BORDER}; padding: 10px 8px; }}
QListWidget#sidebar::item {{ padding: 8px 10px; border-radius: 8px; margin: 1px 0; color: {TEXT_DIM}; }}
QListWidget#sidebar::item:hover {{ background: {BG_3}; color: {TEXT}; }}
QListWidget#sidebar::item:selected {{ background: #243250; color: white; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {BORDER}; background: {BG_2}; }}
QTabBar::tab {{ background: transparent; color: {TEXT_DIM}; padding: 8px 14px; border: none; border-bottom: 2px solid transparent; margin-right: 2px; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}

QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:vertical {{ height: 1px; }}
QSplitter::handle:horizontal {{ width: 1px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3a4155; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #4a5370; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #3a4155; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background: {BG_3}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 6px 22px 6px 10px; border-radius: 6px; }}
QMenu::item:selected {{ background: #2f3a55; }}
QMenu::item:disabled {{ color: #5b6275; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 4px; }}
QMenu::icon {{ padding-left: 6px; }}

QStatusBar {{ background: {BG}; border-top: 1px solid {BORDER}; color: {TEXT_DIM}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {TEXT_DIM}; padding: 0 8px; }}
QLabel#statDown {{ color: {DOWN}; font-weight: 600; }}
QLabel#statUp {{ color: {UP}; font-weight: 600; }}

QGroupBox {{ border: 1px solid {BORDER}; border-radius: 10px; margin-top: 14px; padding: 12px 10px 10px 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {TEXT_DIM}; font-weight: 600; }}
QLabel#h1 {{ font-size: 14pt; font-weight: 700; }}
QLabel#dim {{ color: {TEXT_DIM}; }}
QLabel#key {{ color: {TEXT_DIM}; }}
QFrame#emptyState QLabel {{ color: {TEXT_DIM}; }}
QProgressBar {{ background: {BG_3}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
"""


@lru_cache(maxsize=16)
def icon_from_pixmap(color: str) -> QIcon:
    ic = QIcon(dot(color, 10))
    ic.addPixmap(dot(color, 20))
    return ic
