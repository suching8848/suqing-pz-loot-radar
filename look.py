"""Small vector symbols and native widget styles. No network fonts or icon assets."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from cartography import disk, pen

ICONS = {
    "theme": "M21 14A9 9 0 0 1 10 3A9 9 0 1 0 21 14Z",
    "sun": "M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12M12 1V4M12 20V23M1 12H4M20 12H23M4 4L6 6M18 18L20 20M4 20L6 18M18 6L20 4",
    "filter": "M3 4H21L14 12V19L10 21V12Z",
    "side": "M3 4H21V20H3ZM9 4V20M5 8H7M5 12H7",
    "compare": "M4 7H21L17 3M20 17H3L7 21",
    "history": "M4 10A9 9 0 1 1 5 18M4 4V10H9M12 7V12L16 14",
    "list": "M4 6H5M9 6H20M4 12H5M9 12H20M4 18H5M9 18H20",
    "grid": "M4 4H10V10H4ZM14 4H20V10H14ZM4 14H10V20H4ZM14 14H20V20H14Z",
    "up": "M6 15L12 9L18 15",
    "down": "M6 9L12 15L18 9",
    "undo": "M8 4L3 9L8 14M3 9H13A7 7 0 0 1 20 16V20",
    "folder": "M3 6Q3 4 5 4H10L12 7H19Q21 7 21 9V18Q21 20 19 20H5Q3 20 3 18ZM3 10H21",
    "plus": "M5 12H19M12 5V19",
    "minus": "M5 12H19",
    "import": "M12 16V3M7 8L12 3L17 8M4 14V19Q4 21 6 21H18Q20 21 20 19V14",
    "export": "M12 3V16M7 11L12 16L17 11M4 15V19Q4 21 6 21H18Q20 21 20 19V15",
    "file": "M5 3H14L19 8V21H5ZM14 3V8H19M9 12H15M9 16H13",
    "sync": "M20 10A8 8 0 0 0 6 6L3 9M3 4V9H8M4 14A8 8 0 0 0 18 18L21 15M21 20V15H16",
    "settings": "M3 6H8M12 6H21M8 4V8H12V4ZM3 17H13M17 17H21M13 15V19H17V15Z",
    "search": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10M15 15L21 21",
    "cross": "M6 6L18 18M6 18L18 6",
    "layers": "M3 8L12 3L21 8L12 13ZM3 12L12 17L21 12M3 16L12 21L21 16",
    "locate": "M20 12A8 8 0 1 1 4 12A8 8 0 1 1 20 12M12 2V6M12 18V22M2 12H6M18 12H22M14 12A2 2 0 1 1 10 12A2 2 0 1 1 14 12",
    "fit": "M4 9V4H9M15 4H20V9M4 15V20H9M15 20H20V15",
    "star": "M12 3L15 9L21 10L16.5 14.5L17.5 21L12 18L6.5 21L7.5 14.5L3 10L9 9Z",
    "copy": "M9 9H20V21H9ZM5 15H4V3H15V5",
    "check": "M4 12L10 18L20 6",
    "pin": "M12 22C9 19 4 14 4 10A8 8 0 0 1 20 10C20 14 15 19 12 22ZM15 10A3 3 0 1 1 9 10A3 3 0 1 1 15 10",
    "arrow": "M4 12H20M14 6L20 12L14 18",
    "prev": "M15 5L8 12L15 19",
    "next": "M9 5L16 12L9 19",
    "more": "M5 12H5.5M11.8 12H12.3M18.5 12H19M5 11.5V12.5M12 11.5V12.5M19 11.5V12.5",
    "info": "M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M12 11V17M12 7V7.5",
    "smallmap": "M3 6L9 3L15 6L21 3V18L15 21L9 18L3 21ZM9 3V18M15 6V21",
    "chart": "M4 19V13H8V19ZM10 19V8H14V19ZM16 19V4H20V19Z",
}


def icon(name, color="#24424a", size=18):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def logo(n=128):
    pix = QPixmap(n, n)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(n / 64, n / 64)
    p.setBrush(QColor("#12645e"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(0, 0, 64, 64), 15, 15)
    for r in (12, 22):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#98e4c8"), 2.8))
        p.drawArc(QRectF(32 - r, 32 - r, r * 2, r * 2), 85 * 16, 292 * 16)
    p.setPen(QPen(QColor("white"), 3))
    p.drawLine(32, 32, 49, 12)
    disk(p, 32, 32, 4, "white")
    disk(p, 19, 49, 4.3, "#ffd781")
    p.end()
    return pix


def btn(text="", sym="", tip="", role=""):
    b = QPushButton(text)
    b.setObjectName(role)
    b.setProperty("symbol", sym)
    if sym:
        b.setIcon(icon(sym, "#ffffff" if role in ("teal", "dark") else "#27474b"))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if not text:
        b.setProperty("iconOnly", True)
        b.setFixedSize(34, 34)
    return b


def txt(text="", role="", wrap=False):
    a = QLabel(text)
    a.setTextFormat(Qt.TextFormat.PlainText)
    a.setObjectName(role)
    a.setWordWrap(wrap)
    a.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    return a


def row(*widgets, gap=8):
    box = QHBoxLayout()
    box.setSpacing(gap)
    box.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        if isinstance(w, int):
            box.addStretch(w)
        elif isinstance(w, QBoxLayout):
            box.addLayout(w)
        else:
            box.addWidget(w)
    return box


def col(parent=None, pad=0, gap=0):
    box = QVBoxLayout(parent)
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(gap)
    return box


class Motif(QWidget):
    """Decorative contour lines for the empty import view."""

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#143e42"))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipRect(self.rect().adjusted(16, 6, -10, -6))
        w, h = self.width(), self.height()
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(24):
            p.setPen(pen("#296062" if i % 5 else "#367370", 1.2))
            dx = i * 14
            path = QPainterPath(QPointF(w - 85 - dx, -10))
            path.cubicTo(
                w + 35 - dx,
                90,
                w - 255 - dx * 0.58,
                62 + dx * 0.25,
                w - 120 - dx * 0.86,
                158 + dx * 0.26,
            )
            path.cubicTo(
                w - 25 - dx * 0.92,
                216 + dx * 0.28,
                w + 11 - dx * 0.7,
                210 + dx * 0.15,
                w + 20 - dx * 0.6,
                h + 30,
            )
            p.drawPath(path)
        x = w - 161
        y = h * 0.5
        for r in (96, 67, 40):
            disk(p, x, y, r, "#222c8e84", "#498d82", 1.1)
        p.setPen(pen("#80dec2", 2))
        p.drawLine(QPointF(x, y), QPointF(x + 74, y - 61))
        disk(p, x, y, 10, "#86e4c6", "#233f43", 3)
        disk(p, x - 48, y + 42, 7, "#f7be5f", "white", 2)
        disk(p, x + 49, y + 5, 5, "#c294ec", "white", 1.5)
        p.end()


BASE = """
QWidget { font-family:"Microsoft YaHei UI","Microsoft YaHei","Segoe UI";font-size:13px;color:#203a41; }
QMainWindow,QDialog,QWidget#landing { background:#f1f5f4; }
QWidget#white,QFrame#white {background:#fff;}
QFrame#header {background:#112f34;border:0;}
QLabel {background:transparent;}
QLabel#brand {color:#f4fbf9;font-size:18px;font-weight:700;}
QLabel#ghost {color:#bbd4d1;font-size:12px;}
QLabel#hero {color:#fff;font-size:29px;font-weight:700;}
QLabel#heroSub {color:#c3dfda;font-size:14px;}
QLabel#heroTag {color:#8adfc2;font-size:12px;font-weight:700;}
QLabel#title {font-size:17px;font-weight:700;}
QLabel#sub {color:#637679;font-size:12px;}
QLabel#data {font-size:12px;color:#256965;font-weight:600;}
QLabel#link {color:#195f59;font-weight:600;}
QLabel#status {color:#597073;font-size:12px;}
QPushButton {background:#fff;border:1px solid #cfdbdb;padding:6px 11px;border-radius:7px;font-weight:500;min-height:19px;}
QPushButton:hover {background:#eef7f4;border-color:#9bbfbb;}
QPushButton:pressed,QPushButton:checked {background:#def3ed;color:#136557;border:1px solid #94c9bb;}
QPushButton:disabled {color:#9aa6a7;border-color:#e1e8e7;background:#edf1f0;}
QPushButton#teal {background:#137369;color:white;border:1px solid #137369;font-weight:600;}
QPushButton#teal:hover {background:#0e6057;}
QPushButton#mint {background:#95e5c9;color:#103a37;border-color:#95e5c9;font-weight:600;}
QPushButton#mint:hover {background:#b9f4db;}
QPushButton#dark {background:#24474c;color:white;border-color:#3a5d61;}
QPushButton#dark:hover {background:#375b5f;}
QPushButton#dark:disabled {color:#7d999a;background:#203e41;border-color:#2c4b4f;}
QPushButton#dark:menu-indicator,QPushButton::menu-indicator {image:none;width:0px;}
QPushButton#flat {background:transparent;border:0;color:#156b60;padding:3px 6px;}
QPushButton#flat:hover {background:#e6f4ee;}
QPushButton#chip {padding:4px 8px;font-size:12px;}
QPushButton#pad {padding:0;border:none;background:transparent;border-radius:6px;min-height:32px;min-width:32px;}
QPushButton#pad:hover {background:#e6f4ee;}
QPushButton#pad:checked {background:#def3ed;border:1px solid #94c9bb;}
QPushButton[iconOnly="true"] { padding:0px; }
QLineEdit,QComboBox,QPlainTextEdit,QSpinBox {background:white;padding:6px 8px;border:1px solid #cbd9d8;border-radius:6px;min-height:19px;selection-background-color:#2a8075;}
QLineEdit#find {font-size:14px;padding:8px 6px;}
QLineEdit:focus,QComboBox:focus,QPlainTextEdit:focus {border:1px solid #258a79;}
QComboBox:disabled {color:#99a9a9;}
QComboBox::drop-down {width:20px;border:0;}
QComboBox QAbstractItemView,QMenu {background:white;border:1px solid #cfdbd9;outline:0;selection-color:#0f584d;selection-background-color:#ddf3ee;padding:5px;}
QMenu::item {padding:7px 25px 7px 13px;border-radius:4px;}
QMenu::item:selected {background:#e1f3ed;}
QMenu::separator {background:#dae5e2;height:1px;margin:4px;}
QTableWidget {background:#fff;border:1px solid #cbd9d8;border-radius:6px;outline:0;selection-background-color:#def3ed;selection-color:#136557;}
QTableWidget::item {padding:3px 6px;}
QHeaderView::section {background:#edf1f0;color:#256965;padding:7px;border:0;font-weight:600;}
QListView {border:0;outline:0;background:white;selection-background-color:#e5f4ef;selection-color:#14554e;}
QListWidget#saves {border:1px solid #d4e0de;border-radius:10px;background:white;padding:4px;}
QListWidget#saves::item {height:40px;padding-left:10px;border-radius:6px;}
QListWidget#saves::item:hover {background:#f1f8f5;}
QListWidget#saves::item:selected {background:#deefe9;color:#10574e;}
QFrame#edge {background:white;border-top:1px solid #d5e0dc;}
QFrame#float {background:rgba(255,255,255,245);border:1px solid #c8d5d0;border-radius:9px;}
QFrame#bar {background:#f7f9f8;border-top:1px solid #dbe5e3;}
QCheckBox {spacing:6px;}
QCheckBox::indicator {width:15px;height:15px;}
QScrollBar:vertical {width:10px;background:#f6f8f7;}
QScrollBar::handle:vertical {background:#c1cfcc;border-radius:4px;min-height:32px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
QToolTip {color:white;background:#183a3e;border:0;padding:6px;font-size:12px;}
QProgressBar {background:#dce7e3;border:0;border-radius:4px;height:8px;color:transparent;}
QProgressBar::chunk {background:#19836d;border-radius:4px;}
"""


DARK_GRADES = ("#c5d2d3", "#63d6a4", "#80b8fc", "#c8a6ff", "#efc16a", "#ff8687")
LIGHT_GRADES = ("#465959", "#146047", "#155894", "#6435a1", "#894f00", "#b63137")


def grade_color(rank, dark):
    return (DARK_GRADES if dark else LIGHT_GRADES)[rank]


def theme(dark=True, size=15):
    import re

    size = max(13, min(size, 18))
    css = BASE
    css += """
    QSplitter::handle {background:#dbe5e3;width:4px;}
    QSplitter::handle:hover {background:#19836d;}
    QFrame#inspector {background:#ffffff;border:1px solid #9bbfbb;border-radius:11px;}
    QLabel#tag {font-weight:700;font-size:12px;background:#e6f4ee;color:#186656;border-radius:6px;padding:4px 9px;}
    QLabel#heading {font-weight:700;font-size:15px;}
    QLabel#footnote {font-size:11px;color:#597073;}
    QPushButton#round {background:#fff;border:0;color:#203a41;padding:4px 6px;}
    QPushButton#round:checked {background:#def3ed;color:#136557;font-weight:700;}
    QPushButton#round:hover {background:#e6f4ee;}
    QPushButton#solid {color:#162f30;background:#f3bf68;font-weight:600;border:0;}
    QPushButton#solid:hover {background:#ffd48c;}
    QCheckBox::indicator:unchecked {border:1px solid #9bbfbb;border-radius:4px;background:#fff;}
    QCheckBox::indicator:checked {border:1px solid #26836f;border-radius:4px;background:#23937c;}
    QComboBox {padding:6px 7px;}
    QComboBox QAbstractItemView {min-width:136px;}
    QComboBox::down-arrow {image:none;width:0;height:0;}
    QComboBox:hover {border-color:#62998e;}
    QLineEdit#find {placeholder-text-color:#718982;}
    QScrollArea {border:0;}
    """
    if dark:
        tones = {
            "#f1f5f4": "#10221f",
            "#fff": "#152a27",
            "#ffffff": "#1b332e",
            "#f7f9f8": "#102420",
            "#203a41": "#e5f2ec",
            "#637679": "#a2bab0",
            "#597073": "#aac2ba",
            "#256965": "#8fd9bb",
            "#195f59": "#8fd9bb",
            "#e1e8e7": "#405651",
            "#9aa6a7": "#849790",
            "#edf1f0": "#243a36",
            "#cfdbdb": "#38514b",
            "#cbd9d8": "#38514b",
            "#d5e0dc": "#304942",
            "#dbe5e3": "#29433b",
            "#eef7f4": "#253e39",
            "#9bbfbb": "#507068",
            "#def3ed": "#245247",
            "#136557": "#a4efd4",
            "#94c9bb": "#4a9279",
            "#156b60": "#93dfc1",
            "#e6f4ee": "#21473e",
            "#cfdbd9": "#34524a",
            "#0f584d": "#acf7da",
            "#ddf3ee": "#245047",
            "#e1f3ed": "#244c40",
            "#dae5e2": "#395347",
            "#f6f8f7": "#152a27",
            "#c1cfcc": "#42685d",
            "#d4e0de": "#355149",
            "#f1f8f5": "#23433c",
            "#deefe9": "#285345",
            "#10574e": "#9eeccf",
            "#186656": "#9eeccf",
            "#112f34": "#0e201e",
            "#24474c": "#1b3530",
            "#3a5d61": "#355048",
            "#375b5f": "#34584d",
            "#203e41": "#152d29",
            "#99a9a9": "#779a92",
        }
        css = re.sub(r"#[a-fA-F0-9]{3,8}(?!\w)", lambda m: tones.get(m.group(), m.group()), css)
        css = css.replace("background:white", "background:#19312c").replace(
            "background: white", "background:#19312c"
        )
        css += """
        QFrame#float {background:#19352f;border-color:#39554f;}
        QMenu,QAbstractItemView {color:#e5f2ec;}
        QCheckBox::indicator:checked {background:#79d6ad;border:1px solid #79d6ad;}
        QLineEdit,QComboBox,QPlainTextEdit {selection-color:white;}
        QPushButton#mint {color:#103a37;}
        QLineEdit#find {placeholder-text-color:#a2bab0;}
        QLabel#hero {color:#f4fbf9;}
        QComboBox:disabled {color:#8ba69a;}
        QPushButton#flat:hover {color:#c1f2dc;}
        QPushButton#pad:hover {background:#31574c;}
        """

    def resize(m):
        return "font-size:" + str(max(12, int(m[1]) + size - 13 if int(m[1]) < 19 else int(m[1]))) + "px"

    return re.sub(r"font-size:(\d+)px", resize, css)


STYLE = theme()


def recolor(parent, dark):
    for b in parent.findChildren(QPushButton):
        sym = b.property("symbol")
        if not sym:
            continue
        color = "#ddeae4" if dark or b.objectName() in ("dark", "teal") else "#304d4a"
        if b.objectName() in ("mint", "solid"):
            color = "#12382e"
        b.setIcon(icon(sym, color))
