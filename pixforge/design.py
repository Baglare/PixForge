"""Qt denetimleri, tema ve PixForge çizgisel simgeleri."""

from PySide6.QtCore import Qt, QSize, QByteArray, QPointF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPalette
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QPushButton,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QSpinBox,
    QSizePolicy,
    QFrame,
    QScrollArea,
)

EN = False
LIGHT = False
INK = {}
PATHS = {
    "open": "M3 18V5h7l2 3h9v3M3 19l3-8h16l-3 8z",
    "add": "M12 4v16M4 12h16",
    "minus": "M4 12h16",
    "files": "M6 4h14v14H6zM3 8v13h13M9 14l3-4 3 2 2-2",
    "undo": "M8 5l-5 5 5 5M4 10h10a6 6 0 010 12",
    "redo": "M16 5l5 5-5 5M20 10H10a6 6 0 000 12",
    "export": "M12 3v12M7 10l5 5 5-5M4 14v6h16v-6",
    "save": "M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h9v8",
    "model": "M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M8 5l9 5",
    "up": "M3 11v10h10V11zM12 12l9-9M14 3h7v7",
    "enhance": "M10 3Q9 11 2 12q7 1 8 9 1-8 8-9-7-1-8-9zM19 2v6M16 5h6",
    "face": "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M9 9v1M15 9v1M9 14q3 4 6 0",
    "smart": "M12 2l2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6z",
    "light": "M7 12a5 5 0 1010 0a5 5 0 10-10 0M12 2v2M2 12h2M20 12h2M12 20v2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1",
    "letters": "M3 8V4h18v4M12 4v16M8 20h8",
    "optics": "M4 4h16v16H4zM9 4L7 20M15 4l2 16M4 9h16M4 15h16",
    "grade": "M4 7h16M4 17h16M9 4v6M15 14v6",
    "repair": "M5 15l10-10a3 3 0 0 1 4 4L9 19a3 3 0 0 1-4-4M9 11l4 4M5 3v5M2.5 5.5h5M18 15v6M15 18h6",
    "restore": "M5 7a9 9 0 11-1 8M5 2v6h6M12 7v5l3 2",
    "color": "M12 3a9 9 0 100 18c5 0-2-6 3-6h2c8 0 4-12-5-12M7 11h.3M10 7h.3M15 7h.3M18 11h.3",
    "mask": "M3 4h7M15 4h5v4M4 9v6M4 19h6M19 12l3 3-7 7h-3v-3z",
    "extend": "M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5M8 8h8v8H8z",
    "adjust": "M3 6h5m4 0h9M8 4h4v4H8zM3 17h10m4 0h4M13 15h4v4h-4z",
    "geometry": "M6 2v16h16M2 6h16v16M13 11l8-8",
    "resize": "M3 8V3h5M16 3h5v5M21 16v5h-5M8 21H3v-5M3 3l6 6m6 6 6 6",
    "filter": "M12 8a5 5 0 110-.1M12 8a5 5 0 10-1 8M13 9a5 5 0 11-1 7",
    "depth": "M2 7l10-5 10 5-10 5zM3 12l9 5 9-5M3 17l9 5 9-5",
    "pbr": "M3 12a9 9 0 1018 0 9 9 0 10-18 0M3 12h18M12 3q-8 9 0 18 8-9 0-18",
    "seam": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "pack": "M4 4h10v10H4zM10 10h10v10H10z",
    "alpha": "M3 12a9 9 0 1018 0 9 9 0 10-18 0M12 3v18M12 7h7M12 12h9M12 17h7",
    "comfy": "M3 4h6v6H3zM15 14h6v6h-6zM9 7h4q4 0 4 4v3",
    "fit": "M9 4v5H4M15 4v5h5M15 20v-5h5M9 20v-5H4",
    "pin": "M9 4l11 11M15 3l6 6M11 6l-5 5-3 1 9 9 1-3 5-5M3 21l5-5",
    "play": "M6 3l14 9-14 9z",
    "pause": "M7 4v16M17 4v16",
    "stop": "M5 5h14v14H5z",
    "close": "M5 5l14 14M19 5L5 19",
    "sun": "M8 12a4 4 0 108 0 4 4 0 10-8 0M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M19 5l-1 1M5 19l1-1",
    "moon": "M20 15a9 9 0 01-11-11 9 9 0 1011 11z",
    "info": "M3 12a9 9 0 1018 0 9 9 0 10-18 0M12 11v6M12 7v.3",
    "hist": "M3 3v18h18M7 16v-4M11 16V6M15 16V9M19 16v-2",
    "menu": "M3 6h18M3 12h18M3 18h18",
    "full": "M3 9V3h6M15 3h6v6M3 15v6h6M15 21h6v-6",
    "check": "M3 12l6 6L21 5",
}


def tr(text):
    if not isinstance(text, str):
        return str(text)
    return text.split("|")[-1 if EN else 0]


def icon(name, color=None):
    if name == "logo":
        shape = '<path fill="#FF854A" d="M2 3h13l7 7H9v11H2z"/><path fill="#FFB871" d="M11 12h11l-6 6h-5z"/>'
    else:
        shape = f'<path stroke="{color or INK["text"]}" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round" d="{PATHS[name]}"/>'
    xml = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shape}</svg>'
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(xml.encode())).render(painter)
    painter.end()
    return QIcon(pix)


def button(text="", fn=None, symbol="", role="", tip=""):
    b = QPushButton(tr(text).replace("&", "&&"))
    b.setObjectName(role)
    b.setCursor(Qt.PointingHandCursor)
    if symbol:
        b.setIcon(icon(symbol, ("#ffffff" if LIGHT else "#211710") if role == "primary" else None))
        b.setIconSize(QSize(17, 17))
        if not text:
            b.setFixedWidth(34)
    if tip:
        b.setToolTip(tr(tip))
        b.setAccessibleName(tr(tip))
    if fn:
        b.clicked.connect(lambda checked=False: fn())
    b.setAutoDefault(False)
    return b


def label(text, role="", wrap=False):
    q = QLabel(tr(text))
    q.setObjectName(role)
    q.setTextFormat(Qt.PlainText)
    q.setWordWrap(wrap)
    return q


def panel(vertical=True, role="", margin=0, gap=6):
    q = QFrame()
    q.setObjectName(role)
    layout = (QVBoxLayout if vertical else QHBoxLayout)(q)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return q, layout


def row(*items, gap=6):
    q, l = panel(False, gap=gap)
    for w in items:
        if w is None:
            l.addStretch()
        else:
            l.addWidget(w)
    return q


def scroll(w):
    q = QScrollArea()
    q.setWidgetResizable(True)
    q.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    q.setWidget(w)
    q.setFrameShape(QFrame.NoFrame)
    return q


class Select(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        icon_arrow(p, self.width() - 14, self.height() / 2, 1)
        p.end()

    def wheelEvent(self, event):
        if self.hasFocus() and self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


def icon_arrow(p, x, y, sign):
    from PySide6.QtGui import QPen

    p.setPen(QPen(QColor(INK["sub"]), 1.4))
    p.drawLine(QPointF(x - 3.5, y - sign), QPointF(x, y + sign * 2))
    p.drawLine(QPointF(x, y + sign * 2), QPointF(x + 3.5, y - sign))


class Number(QSpinBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for sign in [-1, 1]:
            icon_arrow(p, self.width() - 11, self.height() / 2 + sign * 6, sign)
        p.end()

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


def combo(entries, index=None):
    c = Select()
    for k, v in entries.items():
        c.addItem(tr(v), k)
    if index in entries:
        c.setCurrentIndex(c.findData(index))
    c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    c.setMinimumWidth(60)
    return c


def spin(low, high, value):
    sp = Number()
    sp.setRange(low, high)
    sp.setValue(value)
    sp.setKeyboardTracking(False)
    return sp


def theme(light):
    global LIGHT
    LIGHT = light
    colors = (
        (
            "#e7eaf0",
            "#f9fafc",
            "#eef1f6",
            "#dfe6ed",
            "#bfc7d4",
            "#152130",
            "#526174",
            "#ffe3cf",
            "#8d360e",
            "#b84613",
            "#cf6528",
            "#fdfcf9",
        )
        if light
        else (
            "#101319",
            "#1a1e26",
            "#242a34",
            "#303846",
            "#37414f",
            "#f0f3f7",
            "#a8b4c4",
            "#483128",
            "#ffb480",
            "#ff9457",
            "#ffad76",
            "#12171f",
        )
    )
    INK.update(zip("bg pane field hover line text sub selected hot accent active canvas".split(), colors))
    app = QApplication.instance()
    palette = QPalette()
    for role, k in [
        (QPalette.Window, "pane"),
        (QPalette.WindowText, "text"),
        (QPalette.Base, "field"),
        (QPalette.Text, "text"),
        (QPalette.Button, "field"),
        (QPalette.ButtonText, "text"),
        (QPalette.Highlight, "selected"),
        (QPalette.HighlightedText, "hot"),
        (QPalette.PlaceholderText, "sub"),
    ]:
        palette.setColor(role, QColor(INK[k]))
    app.setPalette(palette)
    css = """
    * {font: 13px 'Segoe UI'; color:@text; outline: none;}
    QMainWindow, QDialog, QMessageBox, QMenu, QScrollArea, QScrollArea > QWidget > QWidget, #pane {background:@pane;}
    QFrame {border:0; background:transparent;}
    #base, #stage {background:@bg;}
    QSplitter::handle {background:@bg;}
    QSplitter::handle:hover {background:@hot;}
    QTabBar::tab {background:@field;color:@sub;padding:7px 13px;border-bottom:2px solid @bg;max-width:160px;}
    QTabBar::tab:selected {background:@pane;color:@text;border-bottom-color:@hot;}
    QTabBar::tab:hover {background:@hover;}
    QPushButton#category {color:@sub;background:transparent;text-align:left;font-weight:650;font-size:11px;letter-spacing:1px;padding:6px 2px;border:0;}
    QPushButton#category:hover {color:@hot;}
    #header {background:@pane; border-bottom:1px solid @line;}
    #footer {background:@pane; border-top:1px solid @line;}
    #title {font-size:18px; font-weight:650;}
    #brand {font-size:21px; font-weight:750;}
    #muted, QToolTip {color:@sub; font-size:12px;}
    #accent {color:@hot; font-weight:600;}
    #section {color:@sub; font-weight:650; font-size:11px; letter-spacing:1px; padding:11px 4px 3px;}
    #strong {font-weight:600;}
    QPushButton,QLineEdit,QComboBox,QSpinBox,QPlainTextEdit,QTextEdit {
       background:@field; border:1px solid @line; border-radius:6px; padding:5px 8px; min-height:20px;}
    QPushButton {font-weight:550; padding:5px 9px;}
    QPushButton#ghost,QPushButton#tool {border-color:transparent; background:transparent; padding:4px 7px;}
    QPushButton#tool {text-align:left; padding:5px 9px;}
    QPushButton:hover,QPushButton#tool:hover,QPushButton#ghost:hover,QComboBox:hover {background:@hover;}
    QPushButton:pressed,QPushButton:checked,QPushButton#tool:checked,QPushButton#ghost:checked {
       color:@hot; background:@selected;}
    QPushButton#primary {background:@accent; color:@primaryText; border-color:@accent; font-weight:650;}
    QPushButton#primary:hover {background:@active; border-color:@active;}
    QPushButton:disabled,QPushButton#primary:disabled,QPushButton#ghost:disabled {color:@sub; background:@pane; border-color:@field;}
    QPushButton:focus,QPushButton#tool:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QTextEdit:focus {border-color:@hot;}
    QComboBox {padding-right:23px;}
    QComboBox::drop-down {width:22px;border:none;background:transparent;}
    QComboBox::down-arrow, QSpinBox::up-arrow, QSpinBox::down-arrow {image:none;width:0px;height:0px;}
    QSpinBox::up-button, QSpinBox::down-button {background:transparent;width:20px;border:0;}
    QSpinBox::up-button:hover,QSpinBox::down-button:hover {background:@hover;}
    QComboBox QAbstractItemView,QListWidget,QTreeWidget {background:@field; border:1px solid @line; border-radius:5px; padding:3px;}
    QListWidget::item,QTreeWidget::item {padding:5px; border-radius:4px;}
    QListWidget::item:selected,QTreeWidget::item:selected,QMenu::item:selected {background:@selected;color:@hot;}
    QHeaderView::section {background:@field; padding:6px; border:0;}
    QSlider::groove:horizontal {height:4px; background:@line; border-radius:2px;}
    QSlider::sub-page:horizontal {background:@accent; border-radius:2px;}
    QSlider::handle:horizontal {width:13px; background:@text; margin:-5px 0; border-radius:6px;}
    QCheckBox {spacing:8px; padding:4px 0;}
    QCheckBox::indicator {width:14px; height:14px; border-radius:4px; border:1px solid @sub;}
    QCheckBox::indicator:checked {background:@accent; border:2px solid @field;}
    QMenu {border:1px solid @line; padding:5px;}
    QMenu::item {padding:7px 22px 7px 10px; border-radius:4px;}
    QMenu::separator {height:1px;background:@line;margin:4px;}
    QProgressBar {border:0; border-radius:3px; background:@line;}
    QProgressBar::chunk {background:@accent;border-radius:3px;}
    QToolTip {background:@pane; padding:5px; border:1px solid @line;}
    QScrollBar:vertical {width:8px; background:transparent;}
    QScrollBar::handle:vertical {background:@line; min-height:24px; border-radius:4px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
    """
    for k, v in {**INK, "primaryText": "#ffffff" if light else "#211710"}.items():
        css = css.replace("@" + k, v)
    app.setStyleSheet(css)
