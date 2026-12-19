"""Barvy, ikony a styl aplikace (stejný vzhled jako Strážce)."""
import os
import tempfile
import zlib
from functools import lru_cache

from PyQt6.QtCore import Qt, QByteArray
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt6.QtSvg import QSvgRenderer

THEMES = {
    "dark": {
        "bg": "#0d1014", "side": "#11151a", "surface": "#161b21", "surface2": "#1c222a",
        "hover": "#232a33", "border": "#262d36", "text": "#e8ebf0", "muted": "#8a94a3",
        "accent": "#14b8a6", "accent2": "#0ea5e9", "ok": "#22c55e", "warn": "#f59e0b",
        "danger": "#ef4444",
    },
    "light": {
        "bg": "#f3f5f8", "side": "#ffffff", "surface": "#ffffff", "surface2": "#f0f3f6",
        "hover": "#e8edf2", "border": "#dde3ea", "text": "#141a22", "muted": "#5f6b7a",
        "accent": "#0d9488", "accent2": "#0284c7", "ok": "#16a34a", "warn": "#d97706",
        "danger": "#dc2626",
    },
    "mussel": {
        "bg": "#f4f2f8", "side": "#ece9f4", "surface": "#ffffff", "surface2": "#f4f1f9",
        "hover": "#e8e3f2", "border": "#ddd7e8", "text": "#1c1e35", "muted": "#6a6782",
        "accent": "#3d4a8f", "accent2": "#7b5aa6", "ok": "#17876a", "warn": "#c07812",
        "danger": "#c0334f",
    },
}
THEME_NAMES = {"dark": "Tmavý", "light": "Světlý", "mussel": "Mušle"}
T = dict(THEMES["dark"])


def set_theme(name):
    T.clear()
    T.update(THEMES.get(name, THEMES["dark"]))
    _render.cache_clear()


ICONS = {
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "dup": '<rect x="8.5" y="8.5" width="12" height="12" rx="2"/><path d="M15.5 8.5V5.5a2 2 0 0 0-2-2h-8a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h3"/>',
    "list": '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><circle cx="4.75" cy="6.5" r=".9"/><circle cx="4.75" cy="12" r=".9"/><circle cx="4.75" cy="17.5" r=".9"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/>',
    "trash": '<path d="M4 6.5h16M9.5 6.5V4h5v2.5M6 6.5l1 14h10l1-14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "play": '<path d="M7 4.5v15l12-7.5z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "export": '<path d="M12 3v12M7 8l5-5 5 5"/><path d="M5 14v5h14v-5"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.7h.01"/>',
    "alert": '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.2h.01"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "tools": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "pie": '<path d="M12 3v9h9"/><path d="M20.5 15A9 9 0 1 1 9 3.5"/>',
    "image": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m4 18 5-5 4 4 3-3 4 4"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "shield": '<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8 7.5 9.5 4.4-1.5 7.5-4.9 7.5-9.5V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
}


@lru_cache(maxsize=256)
def _render(name, color, size, stroke):
    body = ICONS.get(name, ICONS["info"])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
           'stroke-width="%s" stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (color, stroke, body))
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


APP_ICON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#14b8a6"/><stop offset="1" stop-color="#0ea5e9"/></linearGradient><linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity=".30"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient></defs><rect width="128" height="128" rx="30" fill="url(#bg)"/><path d="M0 30A30 30 0 0 1 30 0H98A30 30 0 0 1 128 30V66H0Z" fill="url(#gl)"/><path d="M60 28C66.4 55.2 72.8 61.6 100 68C72.8 74.4 66.4 80.8 60 108C53.6 80.8 47.2 74.4 20 68C47.2 61.6 53.6 55.2 60 28Z" fill="#ffffff"/><path d="M100 15C102.4 25.2 104.8 27.6 115 30C104.8 32.4 102.4 34.8 100 45C97.6 34.8 95.2 32.4 85 30C95.2 27.6 97.6 25.2 100 15Z" fill="#ffffff" fill-opacity=".92"/><path d="M26 89C27.8 96.5 29.5 98.2 37 100C29.5 101.8 27.8 103.5 26 111C24.2 103.5 22.5 101.8 15 100C22.5 98.2 24.2 96.5 26 89Z" fill="#ffffff" fill-opacity=".8"/></svg>'


def render_svg(svg, size):
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def app_pixmap(size=32):
    return render_svg(APP_ICON_SVG, size)


def app_icon():
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128):
        ic.addPixmap(app_pixmap(s))
    return ic


def lighten(color, amt=0.14):
    h = color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return "#%02x%02x%02x" % (int(r + (255 - r) * amt), int(g + (255 - g) * amt), int(b + (255 - b) * amt))


def pixmap(name, color=None, size=20, stroke=1.8):
    return _render(name, color or T["text"], size, stroke)


def icon(name, color=None, size=20, stroke=1.8):
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size, stroke))
    return ic


def qc(key, alpha=None):
    c = QColor(T.get(key, key))
    if alpha is not None:
        c.setAlpha(alpha)
    return c


CHECK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ARROW_R = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M6 3.5l4.5 4.5L6 12.5" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ARROW_D = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 6l4.5 4.5L12.5 6" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def _asset(name, svg):
    """Uloží SVG do dočasné složky (pro url() ve stylu) a vrátí cestu."""
    d = os.path.join(tempfile.gettempdir(), "cistic-assets-%s" % (os.getuid() if hasattr(os, "getuid") else "win"))
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(name)
    p = os.path.join(d, "%s-%08x%s" % (stem, zlib.crc32(svg.encode()), ext))
    if not os.path.exists(p):
        with open(p, "w") as f:
            f.write(svg)
    return p.replace("\\", "/")


FONTS = '"Segoe UI Variable Text", "Segoe UI", ' if os.name == "nt" else ""


def stylesheet():
    t = T
    return f"""
* {{ font-family: {FONTS}"Inter", "Noto Sans", "Cantarell", "DejaVu Sans", sans-serif; }}
QWidget {{ color: {t['text']}; font-size: 13px; }}
QMainWindow, #Root {{ background: {t['bg']}; }}
#Sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
#Brand {{ font-size: 18px; font-weight: 700; letter-spacing: .3px; }}
#BrandSub {{ color: {t['muted']}; font-size: 11px; }}
QLabel#H1 {{ font-size: 26px; font-weight: 700; }}
QLabel#H2 {{ font-size: 17px; font-weight: 600; }}
QLabel#H3 {{ font-size: 14px; font-weight: 600; }}
QLabel#Muted {{ color: {t['muted']}; }}
QLabel#Big {{ font-size: 36px; font-weight: 700; color: {t['accent']}; }}
QLabel#Caption {{ color: {t['muted']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#Toast {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['accent']}; border-radius: 12px; padding: 12px 20px; font-weight: 600; }}
QLabel#Version {{ color: {t['muted']}; font-size: 11px; }}
#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}
#Hero {{ border-radius: 18px; border: 1px solid {t['border']};
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['surface']}, stop:1 {t['surface2']}); }}
QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 9px;
    padding: 8px 16px; font-weight: 600; outline: 0; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:disabled {{ color: {t['muted']}; }}
QPushButton#Primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']});
    color: white; border: none; }}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {lighten(t['accent'])}, stop:1 {lighten(t['accent2'])}); }}
QPushButton#Primary:disabled {{ background: {t['border']}; color: {t['muted']}; }}
QPushButton#Danger {{ background: {t['danger']}; color: white; border: none; }}
QPushButton#Danger:hover {{ background: {lighten(t['danger'], 0.12)}; }}
QPushButton#Danger:disabled {{ background: {t['border']}; color: {t['muted']}; }}
QPushButton#Ghost {{ background: transparent; border: none; color: {t['accent']}; padding: 6px 8px; }}
QPushButton#Ghost:hover {{ background: {t['hover']}; }}
QTreeWidget QPushButton#Ghost {{ padding: 0 8px; }}
QPushButton#Nav {{ background: transparent; border: none; border-left: 3px solid transparent; text-align: left;
    padding: 10px 14px; border-radius: 10px; color: {t['muted']}; font-weight: 600; }}
QPushButton#Nav:hover {{ background: {t['hover']}; color: {t['text']}; }}
QPushButton#Nav:checked {{ background: {t['hover']}; color: {t['accent']}; border-left: 3px solid {t['accent']}; }}
QLineEdit, QComboBox, QSpinBox {{ background: {t['surface2']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 6px 9px; selection-background-color: {t['accent']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({_asset('arrow-down.svg', ARROW_D.replace('COLOR', t['muted']))}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
    selection-background-color: {t['hover']}; selection-color: {t['text']}; outline: 0; }}
QTreeWidget, QListWidget {{ background: {t['surface']}; border: 1px solid {t['border']};
    border-radius: 10px; alternate-background-color: {t['surface2']};
    selection-background-color: {t['hover']}; selection-color: {t['text']}; outline: 0; }}
QTreeWidget::item {{ padding: 7px 2px; }}
QTreeWidget::item:hover {{ background: {t['hover']}; }}
QListWidget::item {{ padding: 6px; }}
QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none;
    border-bottom: 1px solid {t['border']}; padding: 8px 6px; font-weight: 600; font-size: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator, QTreeView::indicator {{ width: 16px; height: 16px; border: 2px solid {t['muted']}; border-radius: 5px; background: {t['surface2']}; }}
QCheckBox::indicator:hover, QTreeView::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked, QTreeView::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({_asset('check.svg', CHECK)}); }}
QCheckBox::indicator:disabled, QTreeView::indicator:disabled {{ border-color: {t['border']}; background: {t['bg']}; }}
QTreeView::branch {{ background: transparent; border-image: none; image: none; }}
QTreeView::branch:has-children:closed {{ image: url({_asset('arrow-right.svg', ARROW_R.replace('COLOR', t['muted']))}); }}
QTreeView::branch:has-children:open {{ image: url({_asset('arrow-down.svg', ARROW_D.replace('COLOR', t['muted']))}); }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; border-radius: 6px; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['hover']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}
QProgressBar {{ background: {t['border']}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QDialog, QMessageBox {{ background: {t['bg']}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 9px 16px; margin-right: 4px;
    border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; }}
QTabBar::tab:hover {{ color: {t['text']}; }}
QPlainTextEdit {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px; }}
QSplitter::handle {{ background: transparent; width: 8px; }}
QLabel#Preview {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 10px; }}
"""