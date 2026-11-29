import json
import math
import os
import time
import webbrowser

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QIcon, QImage, QKeySequence, QPainter, QTextDocument,
                           QPainterPath, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QTextEdit,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from remindme import core
from remindme.ui.pdf import extras as pm
from remindme.ui.pdf import tools as pt
from remindme.ui import theme
from remindme.ui.i18n import t

PDF_EXT = {".pdf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
TEXT_EXT = {".txt", ".md", ".py", ".c", ".h", ".cpp", ".hpp", ".cs", ".java", ".js", ".ts", ".json", ".csv", ".xml", ".html",
            ".htm", ".css", ".sql", ".log", ".ini", ".yaml", ".yml", ".sh", ".bat", ".ps1", ".go", ".rs", ".kt", ".php", ".rb", ".tex"}
SUPPORTED = PDF_EXT | IMAGE_EXT | TEXT_EXT
GAP = 14
COLORS = [("#ffd60a", "Yellow"), ("#30d158", "Green"), ("#0a84ff", "Blue"), ("#ff6fae", "Pink"), ("#ff3b30", "Red"),
          ("#ff9500", "Orange"), ("#af52de", "Purple"), ("#1d1d1f", "Black"), ("#86868b", "Gray"), ("#ffffff", "White")]
FONTS = ["Arial", "Times New Roman", "Courier New"]
CSS_FONT = {"Arial": "sans-serif", "Times New Roman": "serif", "Courier New": "monospace"}
SHAPES = [("rect", "▭", "Rectangle"), ("rounded", "▢", "Rounded rectangle"), ("ellipse", "◯", "Ellipse"),
          ("triangle", "△", "Triangle"), ("diamond", "◇", "Diamond"), ("pentagon", "⬠", "Pentagon"), ("hexagon", "⬡", "Hexagon"),
          ("star", "☆", "Star"), ("bubble", "svg:bubble", "Speech bubble"), ("check", "✓", "Check mark"), ("cross", "✕", "Cross"),
          ("line", "╱", "Line"), ("arrow", "➔", "Arrow"), ("darrow", "⟷", "Double arrow")]
SHAPE_KEYS = {k for k, _, _ in SHAPES}
RECT_TOOLS = SHAPE_KEYS | {"highlight", "underline", "strike", "image", "link", "field_text", "field_check", "field_combo",
                           "crop", "redact"}
FILLABLE = {"rect", "rounded", "ellipse", "triangle", "diamond", "pentagon", "hexagon", "star", "bubble"}
RECT_BASED = {"FreeText", "Square", "Circle", "Stamp", "Text", "FileAttachment", "Caret"}
VERTEX_BASED = {"Line", "Polygon", "PolyLine", "Ink"}
TEXT_MARKUP = {"Highlight", "Underline", "StrikeOut", "Squiggly"}
MAX_SNAPSHOTS = 20
HANDLE = 9


def fitz_mod():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


def supported(path):
    return os.path.splitext(path)[1].lower() in SUPPORTED


def _positions():
    try:
        return json.loads(core.get_setting("reader_pos", "{}") or "{}")
    except ValueError:
        return {}


def _save_position(path, page):
    pos = _positions()
    pos[os.path.normcase(path)] = page
    if len(pos) > 500:
        pos = dict(list(pos.items())[-500:])
    core.set_setting("reader_pos", json.dumps(pos))


def rgb(hex_color):
    c = QColor(hex_color)
    return (c.redF(), c.greenF(), c.blueF())


def to_hex(c):
    if not c:
        return None
    return "#%02x%02x%02x" % tuple(int(round(x * 255)) for x in c[:3])


READER_ICONS = {
    "image": '<rect x="3.5" y="5" width="17" height="14" rx="2" fill="none" stroke="{c}" stroke-width="1.8"/><circle cx="9" cy="10" r="1.6" fill="{c}"/><path d="M4 17l5-5 4 4 3-3 4 4" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/>',
    "bookmark": '<path d="M7 4h10v16l-5-3.5L7 20z" fill="none" stroke="{c}" stroke-width="1.9" stroke-linejoin="round"/>',
    "trash": '<path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12" fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "bubble": '<path d="M4 5h16v10H11l-4 4v-4H4z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "note": '<path d="M5 4h14v11l-5 5H5z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/><path d="M14 20v-5h5" fill="none" stroke="{c}" stroke-width="1.8"/>',
    "padlock": '<rect x="5.5" y="11" width="13" height="9" rx="2" fill="none" stroke="{c}" stroke-width="1.9"/><path d="M8.5 11V8a3.5 3.5 0 0 1 7 0v3" fill="none" stroke="{c}" stroke-width="1.9"/>',
    "stamp": '<path d="M9 4h6v6l2 3H7l2-3z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/><path d="M5 16h14v3H5z" fill="none" stroke="{c}" stroke-width="1.8"/>',
    "al_left": '<path d="M4 6h16M4 10h10M4 14h16M4 18h10" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "al_center": '<path d="M4 6h16M7 10h10M4 14h16M7 18h10" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "al_right": '<path d="M4 6h16M10 10h10M4 14h16M10 18h10" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "al_justify": '<path d="M4 6h16M4 10h16M4 14h16M4 18h16" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
}


def glyph_icon(glyph, color, size=22, bold=False):
    if glyph.startswith("svg:"):
        theme.ICONS.update(READER_ICONS)
        return theme.icon(glyph[4:], color, size)
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont("Segoe UI Symbol")
    f.setPixelSize(int(size * 1.5))
    f.setBold(bold)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignCenter, glyph)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def themed_icon(button, glyph, size):
    """Icon in the current theme's text colour, white while the tool is selected (accent background).
    The glyph is remembered on the button so the icon can be redrawn when the theme changes."""
    button.setProperty("glyph", glyph)
    button.setProperty("glyph_size", size)
    icon = QIcon()
    for color, state in ((theme.solid_colors()["text"], QIcon.Off), ("#ffffff", QIcon.On)):
        for mode in (QIcon.Normal, QIcon.Active):
            icon.addPixmap(glyph_icon(glyph, color, size).pixmap(size * 2, size * 2), mode, state)
    button.setIcon(icon)


def shape_points(kind, r):
    x0, y0, x1, y1 = r.x0, r.y0, r.x1, r.y1
    w, h = x1 - x0, y1 - y0
    cx, cy = x0 + w / 2, y0 + h / 2

    def regular(n, start=-90):
        return [(cx + w / 2 * math.cos(math.radians(start + k * 360 / n)), cy + h / 2 * math.sin(math.radians(start + k * 360 / n)))
                for k in range(n)]
    if kind == "triangle":
        return [(cx, y0), (x1, y1), (x0, y1)]
    if kind == "diamond":
        return [(cx, y0), (x1, cy), (cx, y1), (x0, cy)]
    if kind == "pentagon":
        return regular(5)
    if kind == "hexagon":
        return regular(6, 0)
    if kind == "star":
        pts = []
        for k in range(10):
            ang = math.radians(-90 + k * 36)
            f = 1 if k % 2 == 0 else .42
            pts.append((cx + w / 2 * f * math.cos(ang), cy + h / 2 * f * math.sin(ang)))
        return pts
    if kind == "rounded":
        rr = min(w, h) * .18
        pts = []
        for (ccx, ccy, a0) in ((x1 - rr, y0 + rr, -90), (x1 - rr, y1 - rr, 0), (x0 + rr, y1 - rr, 90), (x0 + rr, y0 + rr, 180)):
            for k in range(7):
                a = math.radians(a0 + k * 15)
                pts.append((ccx + rr * math.cos(a), ccy + rr * math.sin(a)))
        return pts
    if kind == "bubble":
        by = y0 + h * .75
        return [(x0, y0), (x1, y0), (x1, by), (x0 + w * .42, by), (x0 + w * .22, y1), (x0 + w * .26, by), (x0, by)]
    if kind == "check":
        return [(x0, y0 + h * .55), (x0 + w * .38, y1), (x1, y0)]
    if kind == "cross":
        k = min(w, h) * .16
        return [(x0, y0 + k), (x0 + k, y0), (cx, cy - k), (x1 - k, y0), (x1, y0 + k), (cx + k, cy), (x1, y1 - k), (x1 - k, y1),
                (cx, cy + k), (x0 + k, y1), (x0, y1 - k), (cx - k, cy)]
    return []


class PageLabel(QLabel):
    def __init__(self, reader, index, parent):
        super().__init__(parent)
        self.reader, self.index = reader, index
        self.preview = None
        self.marks = []
        self.current_mark = None
        self.selection = []
        self.frames = []
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: reader.page_menu(self, pos))

    def mousePressEvent(self, e):
        if not self.reader.page_mouse(self, "press", e):
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if not self.reader.page_mouse(self, "move", e):
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if not self.reader.page_mouse(self, "release", e):
            super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if not self.reader.page_mouse(self, "double", e):
            super().mouseDoubleClickEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.preview is None and not self.marks and not self.selection and not self.frames:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for r in self.selection:
            p.fillRect(r, QColor(10, 132, 255, 70))
        for k, r in enumerate(self.marks):
            p.fillRect(r, QColor(255, 149, 0, 150) if k == self.current_mark else QColor(255, 214, 10, 110))
        for r, locked, resizable in self.frames:
            col = QColor("#86868b") if locked else QColor("#0a84ff")
            p.setPen(QPen(col, 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            if locked:
                x, y = r.right() - 16, r.top() - 19
                p.setPen(QPen(col, 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x, y + 7, 12, 9), 2, 2)
                path = QPainterPath(QPointF(x + 3, y + 7))
                path.lineTo(QPointF(x + 3, y + 4))
                path.arcTo(QRectF(x + 3, y + 1, 6, 6), 180, -180)
                path.lineTo(QPointF(x + 9, y + 7))
                p.drawPath(path)
            elif resizable:
                p.setPen(QPen(Qt.white, 1.5))
                p.setBrush(col)
                p.drawRect(QRectF(r.right() - HANDLE / 2, r.bottom() - HANDLE / 2, HANDLE, HANDLE))
        if self.preview is None:
            return
        kind, data, color, width = self.preview
        p.setBrush(Qt.NoBrush)
        if kind == "path":
            p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(data)
        elif kind == "ellipse":
            p.setPen(QPen(QColor(color), width))
            p.drawEllipse(data)
        elif kind == "frame":
            p.setPen(QPen(QColor(color), width, Qt.DashLine if width <= 1.5 else Qt.SolidLine))
            p.drawRect(data)
        else:
            c = QColor(color)
            c.setAlpha(70)
            p.fillRect(data, c)
            p.setPen(QPen(QColor(color), 1, Qt.DashLine))
            p.drawRect(data)


ALIGN_QT = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight, "justify": Qt.AlignJustify}


class InlineEditor(QTextEdit):
    def __init__(self, reader, lab, pos, style, text="", width=None, replacing=False):
        super().__init__(lab)
        self.reader, self.lab, self.style, self.replacing = reader, lab, dict(style), replacing
        self.setAcceptRichText(False)
        self.setFrameStyle(0)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(3)
        w = width if width else min(lab.width() - pos.x() - 8, 320 * reader.zoom)
        self.move(int(pos.x()), int(pos.y()))
        self.resize(int(max(90, w)), 34)
        self.setPlainText(text)
        self.apply_style()
        self.textChanged.connect(self.fit_height)
        self.show()
        self.setFocus()
        c = self.textCursor()
        c.movePosition(c.MoveOperation.End)
        self.setTextCursor(c)

    def apply_style(self):
        st = self.style
        f = QFont(st.get("font", "Arial"))
        f.setPixelSize(max(6, int(st.get("size", 14) * self.reader.zoom)))
        f.setBold(bool(st.get("bold")))
        f.setItalic(bool(st.get("italic")))
        self.setFont(f)
        self.document().setDefaultFont(f)
        self.setStyleSheet(f"QTextEdit{{background:rgba(255,255,255,225);color:{st.get('color', '#1d1d1f')};"
                           f"border:1.5px dashed {theme.ACCENT};border-radius:3px}}")
        cur = self.textCursor()
        self.selectAll()
        self.setAlignment(ALIGN_QT.get(st.get("align", "left"), Qt.AlignLeft))
        cur.clearSelection()
        self.setTextCursor(cur)
        self.fit_height()

    def fit_height(self):
        self.document().setTextWidth(self.viewport().width())
        h = int(self.document().size().height()) + 8
        if h != self.height():
            self.resize(self.width(), max(30, h))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.reader.finish_editor(False)
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.reader.finish_editor(True)
            return
        super().keyPressEvent(e)


class Reader(QWidget):
    def __init__(self, window):
        super().__init__(None, Qt.Window)
        self.window = window
        self.doc = None
        self.path = None
        self.part = None
        self.zoom = 1.0
        self.fit = True
        self.pages = []
        self.cache = {}
        self.image = None
        self.mode = "read"
        self.tool = "select"
        self.color = "#ff3b30"
        self.mark_color = "#ffd60a"
        self.fill = None
        self.opacity = 1.0
        self.pen_width = 2
        self.night = core.get_setting("reader_night", "0") == "1"
        self.text_style = {"font": "Arial", "size": 14, "color": "#1d1d1f", "bold": False, "italic": False, "align": "left"}
        self.editor = None
        self.undo = []
        self.dirty = False
        self.drag = None
        self.sel = None
        self.selected = []
        self.hits = []
        self.hit = -1
        self.tool_buttons = {}
        self.setWindowIcon(theme.app_icon())
        self.resize(1260, 940)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self.build_top())
        self.ribbon = self.build_ribbon()
        v.addWidget(self.ribbon)
        self.ribbon.hide()
        self.search_bar = self.build_search()
        v.addWidget(self.search_bar)
        self.search_bar.hide()
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.side = self.build_side()
        body.addWidget(self.side)
        self.side.hide()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.scroll.verticalScrollBar().valueChanged.connect(self.on_scroll)
        body.addWidget(self.scroll, 1)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.hide()
        body.addWidget(self.text, 1)
        v.addLayout(body, 1)
        self.render_timer = QTimer(self, singleShot=True, interval=60, timeout=self.render_visible)
        self.save_timer = QTimer(self, singleShot=True, interval=800, timeout=self.save_page)
        self.thumb_timer = QTimer(self, singleShot=True, interval=30, timeout=self.render_thumbs)
        for keys, slot in ((QKeySequence.ZoomIn, lambda: self.set_zoom(self.zoom * 1.2)), ("Ctrl+=", lambda: self.set_zoom(self.zoom * 1.2)),
                           (QKeySequence.ZoomOut, lambda: self.set_zoom(self.zoom / 1.2)), ("Ctrl+0", self.fit_width),
                           ("Ctrl+Z", self.undo_last), ("Ctrl+S", self.save_doc), ("Ctrl+F", self.open_search),
                           ("Ctrl+H", lambda: self.run_tool(pt.find_replace, t("Replaced {n}"))),
                           ("F3", lambda: self.step_hit(1)), ("Shift+F3", lambda: self.step_hit(-1)), ("Ctrl+C", self.copy_selection),
                           ("Ctrl+A", self.select_all), ("Ctrl+D", self.duplicate_selected), (Qt.Key_Delete, self.delete_selected_objects),
                           ("Ctrl+L", self.toggle_lock), (Qt.Key_Escape, self.escape)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        for key, dx, dy in ((Qt.Key_Left, -1, 0), (Qt.Key_Right, 1, 0), (Qt.Key_Up, 0, -1), (Qt.Key_Down, 0, 1)):
            QShortcut(QKeySequence(key), self, activated=lambda a=dx, b=dy: self.nudge(a, b))
            QShortcut(QKeySequence(Qt.SHIFT | key), self, activated=lambda a=dx, b=dy: self.nudge(a * 10, b * 10))

    def build_top(self):
        bar = QWidget()
        bar.setObjectName("topbar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(48)
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(10, 0, 14, 0)
        bh.setSpacing(6)
        self.side_btn = QPushButton("☰")
        self.side_btn.setObjectName("flat")
        self.side_btn.setFixedSize(34, 30)
        self.side_btn.setToolTip(t("Pages and marks"))
        self.side_btn.clicked.connect(self.toggle_side)
        bh.addWidget(self.side_btn)
        self.mode_box = QWidget()
        self.mode_box.setObjectName("segbox")
        self.mode_box.setAttribute(Qt.WA_StyledBackground, True)
        mh = QHBoxLayout(self.mode_box)
        mh.setContentsMargins(2, 2, 2, 2)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        for key, name in (("read", t("Reading")), ("edit", t("Editing"))):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == "read")
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            self.mode_group.addButton(b)
            self.mode_buttons[key] = b
            mh.addWidget(b)
        bh.addWidget(self.mode_box)
        bh.addSpacing(6)
        self.title = QLabel()
        self.title.setObjectName("rowTitle")
        bh.addWidget(self.title, 1)
        self.page_box = QLineEdit()
        self.page_box.setFixedWidth(46)
        self.page_box.setAlignment(Qt.AlignCenter)
        self.page_box.setToolTip(t("Go to page"))
        self.page_box.returnPressed.connect(lambda: self.goto_page(int(self.page_box.text()) - 1) if self.page_box.text().isdigit() else None)
        bh.addWidget(self.page_box)
        self.page_label = QLabel()
        self.page_label.setObjectName("small")
        bh.addWidget(self.page_label)
        bh.addSpacing(6)
        self.buttons = {}
        for key, text, slot, tip in (("search", "⌕", self.open_search, t("Search in PDF") + " (Ctrl+F)"),
                                     ("night", "☾", self.toggle_night, t("Night reading")),
                                     ("out", "−", lambda: self.set_zoom(self.zoom / 1.2), t("Zoom out")),
                                     ("in", "+", lambda: self.set_zoom(self.zoom * 1.2), t("Zoom in")),
                                     ("fit", t("Fit width"), self.fit_width, ""), ("done", t("Mark as done"), self.mark_done, ""),
                                     ("next", t("Next file") + " ›", self.next_file, ""),
                                     ("ext", t("Open with another app"), self.open_external, "")):
            b = QPushButton(text)
            b.setObjectName("plain" if key in ("fit", "ext", "done") else "flat")
            if key in ("out", "in", "search", "night"):
                b.setFixedSize(32, 30)
                b.setStyleSheet("font-size:16px;font-weight:700")
            if key == "next":
                b.setObjectName("primary")
            if key == "night":
                b.setCheckable(True)
                b.setChecked(self.night)
            if tip:
                b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            bh.addWidget(b)
            self.buttons[key] = b
        return bar

    def ribbon_button(self, glyph, text, slot=None, tool=None, tip=""):
        b = QToolButton()
        b.setObjectName("rib")
        b.setText(text)
        themed_icon(b, glyph, 22)
        b.setIconSize(QSize(22, 22))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setMinimumWidth(58)
        b.setFixedHeight(58)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip or text)
        if tool:
            self.make_tool(b, tool)
        elif slot:
            b.clicked.connect(slot)
        return b

    def make_tool(self, b, tool):
        b.setCheckable(True)
        self.tool_group.addButton(b)
        self.tool_buttons[tool] = b
        b.clicked.connect(lambda _=False, k=tool: self.set_tool(k))

    def small_tool(self, glyph, tool, tip):
        b = QToolButton()
        b.setObjectName("ribsmall")
        themed_icon(b, glyph, 16)
        b.setIconSize(QSize(18, 18))
        b.setFixedSize(30, 27)
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        self.make_tool(b, tool)
        return b

    def group(self, title, widgets):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(4, 0, 4, 0)
        v.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(1)
        for w in widgets:
            row.addWidget(w)
        v.addLayout(row)
        cap = QLabel(title)
        cap.setObjectName("ribcap")
        cap.setAlignment(Qt.AlignCenter)
        v.addWidget(cap)
        return box

    def separator(self):
        s = QFrame()
        s.setObjectName("ribsep")
        s.setFixedWidth(1)
        return s

    def build_ribbon(self):
        w = QWidget()
        w.setObjectName("ribbon")
        w.setAttribute(Qt.WA_StyledBackground, True)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        tabs = QWidget()
        tabs.setObjectName("ribtabs")
        tabs.setAttribute(Qt.WA_StyledBackground, True)
        th = QHBoxLayout(tabs)
        th.setContentsMargins(10, 4, 10, 0)
        th.setSpacing(2)
        self.tab_group = QButtonGroup(w)
        self.ribbon_stack = QStackedWidget()
        self.ribbon_stack.setFixedHeight(84)
        self.tool_group = QButtonGroup(w)
        self.tool_group.setExclusive(True)
        pages = [("Home", self.tab_home()), ("Insert", self.tab_insert()), ("Graphics", self.tab_graphics()), ("Text", self.tab_text()),
                 ("Page", self.tab_page()),
                 ("Design", self.tab_design()), ("Document", self.tab_document()), ("Convert", self.tab_convert())]
        for k, (name, panel) in enumerate(pages):
            b = QPushButton(t(name))
            b.setObjectName("ribtab")
            b.setCheckable(True)
            b.setChecked(k == 0)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=k: self.ribbon_stack.setCurrentIndex(idx))
            self.tab_group.addButton(b)
            th.addWidget(b)
            self.ribbon_stack.addWidget(panel)
        th.addStretch(1)
        for name, slot, obj in ((t("Undo"), self.undo_last, "plain"), (t("Save"), self.save_doc, "primary")):
            b = QPushButton(name)
            b.setObjectName(obj)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            th.addWidget(b)
        v.addWidget(tabs)
        v.addWidget(self.ribbon_stack)
        self.props = QWidget()
        self.props.setObjectName("props")
        self.props.setAttribute(Qt.WA_StyledBackground, True)
        self.props.setFixedHeight(42)
        self.props_layout = QHBoxLayout(self.props)
        self.props_layout.setContentsMargins(12, 0, 12, 0)
        self.props_layout.setSpacing(6)
        v.addWidget(self.props)
        self.tool_buttons["select"].setChecked(True)
        return w

    def panel(self, groups):
        p = QWidget()
        h = QHBoxLayout(p)
        h.setContentsMargins(8, 4, 8, 2)
        h.setSpacing(4)
        for k, g in enumerate(groups):
            if k:
                h.addWidget(self.separator())
            h.addWidget(g)
        h.addStretch(1)
        return p

    def tab_home(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("Select"), [rb("⌶", t("Select"), tool="select"), rb("⧉", t("Copy"), self.copy_selection),
                                     rb("svg:padlock", t("Lock"), self.toggle_lock, tip=t("Lock or unlock the selected object") + " (Ctrl+L)")]),
            self.group(t("Mark"), [rb("▬", t("Highlight"), tool="highlight"), rb("U̲", t("Underline"), tool="underline"),
                                   rb("S̶", t("Strikethrough"), tool="strike")]),
            self.group(t("Draw"), [rb("✎", t("Pen"), tool="pen"), rb("⌫", t("Eraser"), tool="eraser")]),
            self.group(t("Text"), [rb("T", t("Text"), tool="text"), rb("svg:note", t("Note"), tool="note")]),
        ])

    def tab_insert(self):
        rb = self.ribbon_button
        gallery = QWidget()
        g = QGridLayout(gallery)
        g.setContentsMargins(0, 2, 0, 2)
        g.setSpacing(1)
        for k, (key, glyph, name) in enumerate(SHAPES):
            g.addWidget(self.small_tool(glyph, key, t(name)), k // 7, k % 7)
        return self.panel([
            self.group(t("Text"), [rb("T", t("Text box"), tool="text"), rb("svg:note", t("Note"), tool="note")]),
            self.group(t("Shapes"), [gallery]),
            self.group(t("Media"), [rb("svg:image", t("Image / signature"), tool="image"), rb("✍", t("Draw signature"), lambda: self.run_tool(pm.signature)),
                                    rb("svg:stamp", t("Stamp"), tool="stamp")]),
            self.group(t("Links"), [rb("svg:link", t("Link"), tool="link")]),
            self.group(t("Form fields"), [rb("▤", t("Text field"), tool="field_text"), rb("☑", t("Check box"), tool="field_check"),
                                          rb("▾", t("Drop-down"), tool="field_combo")]),
        ])

    def tab_graphics(self):
        rb = self.ribbon_button
        g = self.insert_graphic
        return self.panel([
            self.group(t("Charts"), [rb("▮▮", t("Column"), lambda: g("chart", 0)), rb("═", t("Bars"), lambda: g("chart", 1)),
                                     rb("⟋", t("Line"), lambda: g("chart", 2)), rb("◭", t("Area"), lambda: g("chart", 3)),
                                     rb("◔", t("Pie"), lambda: g("chart", 4)), rb("◎", t("Donut"), lambda: g("chart", 5)),
                                     rb("▤", t("Stacked"), lambda: g("chart", 6))]),
            self.group(t("Planning"), [rb("▭▭", t("Gantt chart"), lambda: g("gantt", 0)),
                                       rb("☷", t("Study plan"), lambda: g("gantt", 1))]),
            self.group(t("Diagrams"), [rb("⬚→", t("Flowchart"), lambda: g("flow", 0)), rb("•─•", t("Timeline"), lambda: g("timeline", 0))]),
            self.group(t("Data"), [rb("▦", t("Table"), lambda: g("table", 0)), rb("▦", t("Grade table"), lambda: g("table", 1))]),
        ])

    def graphic_of(self, a):
        subj = ((a.info or {}).get("subject") or "") if a is not None else ""
        kind = subj[3:] if subj.startswith("rm-") else ""
        from remindme.ui.pdf import graphics
        return kind if kind in graphics.KINDS else None

    def insert_graphic(self, kind, template=0, edit=None):
        from remindme.ui.pdf import graphics
        if self.doc is None:
            return
        fitz = fitz_mod()
        code = None
        if edit:
            _page, a = self.find_annot(*edit)
            if a is None:
                return
            code = (a.info or {}).get("content") or ""
        d = graphics.GraphicDialog(self, kind, code, template)
        if not d.exec() or d.result_code is None:
            return
        try:
            img, (w, h) = graphics.render(kind, d.result_code, scale=3)
        except Exception as e:
            pt.warn(self, str(e))
            return
        if edit:
            i, xref = edit
            page, old = self.find_annot(i, xref)
            if old is None:
                return
            self.snapshot()
            r = fitz.Rect(old.rect)
            r.y1 = r.y0 + r.width * h / w
            page.delete_annot(old)
        else:
            i = self.current_page()
            page = self.doc[i]
            pr = page.rect
            width = min(pr.width * 0.84, w * 0.72)
            height = width * h / w
            if height > pr.height * 0.8:
                height = pr.height * 0.8
                width = height * w / h
            x0 = pr.x0 + (pr.width - width) / 2
            y0 = pr.y0 + max(36, (pr.height - height) / 3)
            taken = [a.rect.y1 for a in page.annots() or [] if ((a.info or {}).get("subject") or "").startswith("rm-")]
            if taken:
                below = max(taken) + 18
                y0 = below if below + height <= pr.y1 - 24 else pr.y0 + 36
            r = fitz.Rect(x0, y0, x0 + width, y0 + height)
        a = page.add_stamp_annot(r, stamp=pt.qimage_png(img))
        a.set_info(title="RemindMe", subject="rm-" + kind, content=d.result_code)
        a.update()
        self.cache.pop(i, None)
        if edit:
            self.changed(i)
        else:
            self.changed(i, a)
        self.select_objects([(i, a.xref)])
        self.window.toast(t("Double-click the graphic to edit its code"))

    def edit_selected_graphic(self):
        for i, xref in self.selected:
            _page, a = self.find_annot(i, xref)
            kind = self.graphic_of(a)
            if kind:
                self.insert_graphic(kind, edit=(i, xref))
                return

    def tab_text(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("Edit text"), [rb("✐", t("Change text"), self.change_selected), rb("✂", t("Delete text"), self.delete_selected)]),
            self.group(t("Find"), [rb("⌕", t("Search"), self.open_search),
                                   rb("⇄", t("Find and replace"), lambda: self.run_tool(pt.find_replace, t("Replaced {n}")))]),
            self.group(t("Security"), [rb("■", t("Redact"), tool="redact")]),
        ])

    def tab_page(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("Rotate"), [rb("↻", t("Right"), lambda: self.rotate_page(90)), rb("↺", t("Left"), lambda: self.rotate_page(-90))]),
            self.group(t("Order"), [rb("▲", t("Up"), lambda: self.move_page(-1)), rb("▼", t("Down"), lambda: self.move_page(1))]),
            self.group(t("Pages"), [rb("＋", t("Blank page"), self.insert_blank), rb("⧉", t("Duplicate"), lambda: self.run_tool(pm.duplicate_page)),
                                    rb("svg:trash", t("Delete"), self.delete_page),
                                    rb("⌫", t("Remove blanks"), lambda: self.run_tool(pm.remove_blank_pages, t("{n} pages removed"))),
                                    rb("⊕", t("Merge PDF"), self.insert_pdf)]),
            self.group(t("Print"), [rb("▥", t("Pages per sheet"), lambda: self.created(self.safe(pm.n_up)))]),
            self.group(t("Split"), [rb("✂", t("Split"), lambda: self.run_tool(pt.split_pdf, t("{n} files created"), changes=False)),
                                    rb("⇲", t("Extract"), lambda: self.run_tool(pt.extract_pages, t("Saved"), changes=False))]),
            self.group(t("Size"), [rb("⌗", t("Crop"), tool="crop"), rb("⬚", t("Page size"), lambda: self.run_tool(pt.page_size))]),
        ])

    def tab_design(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("Page design"), [rb("≋", t("Watermark"), lambda: self.run_tool(pt.watermark)),
                                          rb("☰", t("Header and footer"), lambda: self.run_tool(pt.header_footer)),
                                          rb("▧", t("Background"), lambda: self.run_tool(pt.background))]),
        ])

    def tab_document(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("Study"), [rb("✎", t("Study summary"), lambda: self.run_tool(pm.study_summary, changes=False))]),
            self.group(t("Bookmarks"), [rb("svg:bookmark", t("Add bookmark"), lambda: self.run_tool(pt.add_bookmark, relayout=False)),
                                        rb("☰", t("Auto contents"), lambda: self.run_tool(pm.auto_toc, t("{n} bookmarks created"), relayout=False))]),
            self.group(t("Information"), [rb("ℹ", t("Properties"), lambda: self.run_tool(pt.metadata, relayout=False))]),
            self.group(t("Security"), [rb("svg:padlock", t("Password"), lambda: self.run_tool(pt.protect, t("Saved"), changes=False)),
                                       rb("⌧", t("Remove hidden data"), lambda: self.run_tool(pm.clean_private, relayout=False)),
                                       rb("▣", t("Flatten"), lambda: self.run_tool(pm.flatten))]),
            self.group(t("Tools"), [rb("⇆", t("Compare"), lambda: pt.compare(self)), rb("⤓", t("Reduce size"), self.compress),
                                    rb("svg:image", t("Extract images"), lambda: self.run_tool(pm.extract_images, t("{n} images saved"), changes=False))]),
            self.group(t("Save"), [rb("⎘", t("Save a copy"), self.save_copy)]),
        ])

    def tab_convert(self):
        rb = self.ribbon_button
        return self.panel([
            self.group(t("From PDF"), [rb("W", t("Word"), lambda: self.convert("docx")), rb("▣", "PNG", lambda: self.export_images("png")),
                                       rb("▣", "JPG", lambda: self.export_images("jpg")), rb("≡", t("Text"), lambda: self.convert("txt")),
                                       rb("</>", "HTML", lambda: self.convert("html")), rb("⬒", t("This page"), self.export_page)]),
            self.group(t("To PDF"), [rb("svg:image", t("From images"), lambda: self.created(pt.images_to_pdf(self))),
                                     rb("≡", t("From text file"), lambda: self.created(pt.text_to_pdf(self)))]),
        ])

    def clear_props(self):
        while self.props_layout.count():
            it = self.props_layout.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def plabel(self, text, bold=False):
        lab = QLabel(text)
        lab.setObjectName("rowTitle" if bold else "small")
        self.props_layout.addWidget(lab)
        return lab

    def recent_colors(self):
        try:
            return [c for c in json.loads(core.get_setting("recent_colors", "[]") or "[]") if isinstance(c, str)][:8]
        except ValueError:
            return []

    def pick_custom(self, current, slot):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(current or "#0a84ff"), self, t("Custom color"))
        if not c.isValid():
            return
        hexc = c.name()
        recent = [hexc] + [x for x in self.recent_colors() if x.lower() != hexc.lower()]
        core.set_setting("recent_colors", json.dumps(recent[:8]))
        slot(hexc)
        self.update_props()

    def swatches(self, current, slot, allow_none=False):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(3)
        grp = QButtonGroup(box)
        presets = {c.lower() for c, _ in COLORS}
        recent = [(c, c.upper()) for c in self.recent_colors() if c.lower() not in presets]
        if current and current.lower() not in presets and current.lower() not in {c.lower() for c, _ in recent}:
            recent = [(current, current.upper())] + recent
        items = ([(None, "None")] if allow_none else []) + COLORS + ([("|", "")] if recent else []) + recent
        for hexc, name in items:
            if hexc == "|":
                sep = QFrame()
                sep.setFixedSize(1, 18)
                sep.setStyleSheet(f"background:{theme.solid_colors()['line']}")
                h.addWidget(sep)
                continue
            b = QPushButton("⌀" if hexc is None else "")
            b.setCheckable(True)
            b.setFixedSize(20, 20)
            b.setToolTip(t(name))
            b.setChecked((hexc or "").lower() == (current or "").lower() if hexc else current is None)
            bg = hexc or "transparent"
            b.setStyleSheet(f"QPushButton{{background:{bg};border-radius:10px;border:1px solid {theme.solid_colors()['border']};font-size:11px}}"
                            f"QPushButton:checked{{border:2px solid {theme.TEXT}}}")
            b.clicked.connect(lambda _=False, c=hexc: slot(c))
            grp.addButton(b)
            h.addWidget(b)
        plus = QPushButton("+")
        plus.setFixedSize(20, 20)
        plus.setToolTip(t("Custom color") + " (RGB)")
        plus.setStyleSheet(f"QPushButton{{background:{theme.solid_colors()['fill2']};border-radius:10px;border:1px solid {theme.solid_colors()['border']};font-weight:700}}")
        plus.clicked.connect(lambda: self.pick_custom(current, slot))
        h.addWidget(plus)
        self.props_layout.addWidget(box)

    def width_icon(self, wd):
        pm = QPixmap(112, 28)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.TEXT), max(1.0, wd * 2), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(8, 14), QPointF(104, 14))
        p.end()
        pm.setDevicePixelRatio(2)
        return QIcon(pm)

    def width_combo(self, current, slot):
        c = QComboBox()
        c.setIconSize(QSize(56, 14))
        for wd, name in ((.5, t("Hairline")), (1, t("Thin")), (2, t("Medium")), (4, t("Thick")), (6, t("Extra thick"))):
            c.addItem(self.width_icon(wd), name, wd)
        idx = min(range(c.count()), key=lambda k: abs(c.itemData(k) - (current or 1)))
        c.setCurrentIndex(idx)
        c.currentIndexChanged.connect(lambda _: slot(c.currentData()))
        self.props_layout.addWidget(c)

    def opacity_slider(self, current, slot):
        s = QSlider(Qt.Horizontal)
        s.setRange(10, 100)
        s.setFixedWidth(110)
        s.setValue(int(round((current if current is not None and current >= 0 else 1) * 100)))
        lab = QLabel(f"{s.value()}%")
        lab.setObjectName("small")
        s.valueChanged.connect(lambda v: lab.setText(f"{v}%"))
        s.sliderReleased.connect(lambda: slot(s.value() / 100))
        self.props_layout.addWidget(s)
        self.props_layout.addWidget(lab)

    def font_controls(self, style, slot):
        f = QComboBox()
        f.addItems(FONTS)
        f.setCurrentText(style.get("font", "Arial") if style.get("font") in FONTS else "Arial")
        f.currentTextChanged.connect(lambda v: slot(font=v))
        self.props_layout.addWidget(f)
        s = QSpinBox()
        s.setRange(6, 96)
        s.setValue(int(style.get("size", 14)))
        s.editingFinished.connect(lambda: slot(size=s.value()))
        self.props_layout.addWidget(s)
        for key, label, css in (("bold", "B", "font-weight:700"), ("italic", "I", "font-style:italic")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(bool(style.get(key)))
            b.setFixedSize(28, 26)
            b.setObjectName("flat")
            b.setStyleSheet(css + f";QPushButton:checked{{background:{theme.solid_colors()['fill2']}}}")
            b.toggled.connect(lambda on, k=key: slot(**{k: on}))
            self.props_layout.addWidget(b)
        box = QWidget()
        bh = QHBoxLayout(box)
        bh.setContentsMargins(4, 0, 4, 0)
        bh.setSpacing(1)
        grp = QButtonGroup(box)
        for key, tip in (("left", t("Align left")), ("center", t("Center")), ("right", t("Align right")), ("justify", t("Justify"))):
            b = QToolButton()
            b.setObjectName("ribsmall")
            themed_icon(b, "svg:al_" + key, 15)
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(28, 26)
            b.setCheckable(True)
            b.setChecked(style.get("align", "left") == key)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, k=key: slot(align=k))
            grp.addButton(b)
            bh.addWidget(b)
        self.props_layout.addWidget(box)
        self.plabel(t("Text color"))
        self.swatches(style.get("color", "#1d1d1f"), lambda c: slot(color=c or "#1d1d1f"))

    def update_props(self):
        if not hasattr(self, "props_layout"):
            return
        self.clear_props()
        if self.editor is not None:
            self.plabel(t("Text box") + ":", True)
            self.font_controls(self.editor.style, self.set_text_style)
            self.props_layout.addStretch(1)
            self.plabel(t("Ctrl+Enter to finish, Esc to cancel"))
            return
        sel = self.selected_annots()
        if sel:
            a = sel[0][1]
            kind = a.type[1]
            locked = all(self.is_locked(x) for _, x in sel)
            self.plabel(t("{n} selected", n=len(sel)) if len(sel) > 1 else self.kind_name(kind), True)
            lk = QCheckBox(t("Lock"))
            lk.setChecked(locked)
            lk.toggled.connect(lambda on: self.set_lock(on))
            self.props_layout.addWidget(lk)
            if kind == "FreeText" and len(sel) == 1:
                self.font_controls(self.freetext_style(a), self.restyle_text)
                b = QPushButton(t("Edit text"))
                b.setObjectName("plain")
                b.clicked.connect(lambda: self.edit_freetext(sel[0][0], a.xref))
                self.props_layout.addWidget(b)
            elif kind not in ("Stamp",):
                colors = a.colors or {}
                self.plabel(t("Line") if kind not in TEXT_MARKUP else t("Color"))
                self.swatches(to_hex(colors.get("stroke")), lambda c: self.apply_selected(stroke=c))
                if kind in ("Square", "Circle", "Polygon"):
                    self.plabel(t("Fill"))
                    self.swatches(to_hex(colors.get("fill")), lambda c: self.apply_selected(fill=c), allow_none=True)
                if kind not in TEXT_MARKUP and kind != "Text":
                    self.width_combo((a.border or {}).get("width", 1), lambda w: self.apply_selected(width=w))
            self.plabel(t("Opacity"))
            self.opacity_slider(a.opacity, lambda o: self.apply_selected(opacity=o))
            self.props_layout.addStretch(1)
            if any(x.type[1] in RECT_BASED | VERTEX_BASED and x.type[1] != "Stamp" for _, x in sel):
                b = QPushButton(t("Duplicate"))
                b.setObjectName("plain")
                b.clicked.connect(self.duplicate_selected)
                self.props_layout.addWidget(b)
            d = QPushButton(t("Delete"))
            d.setObjectName("plain")
            d.setStyleSheet("color:#d70015")
            d.clicked.connect(self.delete_selected_objects)
            self.props_layout.addWidget(d)
            return
        tool = self.tool
        if tool == "text":
            self.plabel(t("Text box") + ":", True)
            self.font_controls(self.text_style, self.set_text_style)
        elif tool in SHAPE_KEYS or tool == "pen":
            self.plabel(t("Line"))
            self.swatches(self.color, lambda c: setattr(self, "color", c or "#1d1d1f"))
            if tool in FILLABLE:
                self.plabel(t("Fill"))
                self.swatches(self.fill, lambda c: setattr(self, "fill", c), allow_none=True)
            self.width_combo(self.pen_width, lambda w: setattr(self, "pen_width", w))
            self.plabel(t("Opacity"))
            self.opacity_slider(self.opacity, lambda o: setattr(self, "opacity", o))
        elif tool in ("highlight", "underline", "strike"):
            self.plabel(t("Color"))
            self.swatches(self.mark_color, lambda c: setattr(self, "mark_color", c or "#ffd60a"))
        else:
            hints = {"select": t("Click an object to select it, drag to move, drag the corner to resize. Ctrl+A selects everything on the page, Delete removes, Ctrl+L locks."),
                     "note": t("Click on the page to leave a note."), "eraser": t("Click a mark to delete it. Locked objects are not deleted."),
                     "stamp": t("Click on the page to place a stamp."), "image": t("Drag an area, then choose an image or signature."),
                     "link": t("Drag over the text or area that should become a link."),
                     "crop": t("Drag the area to keep."), "redact": t("Drag over the area to black out permanently.")}
            self.plabel(hints.get(tool, t("Drag an area on the page.")))
        self.props_layout.addStretch(1)

    def set_text_style(self, **kw):
        self.text_style.update(kw)
        if self.editor is not None:
            self.editor.style.update(kw)
            self.editor.apply_style()
            self.editor.setFocus()

    def start_editor(self, i, pos, style, text="", width=None, replacing=False):
        self.finish_editor(True)
        lab = self.pages[i][0]
        self.editor = InlineEditor(self, lab, pos, style, text, width, replacing)
        self.update_props()

    def finish_editor(self, commit=True):
        ed = self.editor
        if ed is None:
            return
        self.editor = None
        text = ed.toPlainText().rstrip()
        geo = QRectF(ed.geometry())
        i = ed.lab.index
        style = dict(ed.style)
        replacing = ed.replacing
        ed.hide()
        ed.setParent(None)
        ed.deleteLater()
        if commit and text.strip() and self.doc is not None and i < len(self.doc):
            vals = dict(style)
            vals["text"] = text
            a = self.put_text(i, self.to_pdf(i, geo.topLeft()), vals, record=not replacing, width=geo.width() / self.zoom)
            if replacing:
                self.render_page(i)
            self.tool = "select"
            b = self.tool_buttons.get("select")
            if b:
                b.setChecked(True)
            self.update_cursor()
            self.select_objects([(i, a.xref)])
            if self.side.isVisible() and self.side_tab == "marks":
                self.build_marks()
        elif replacing and not commit:
            self.undo_last()
        else:
            self.update_props()

    def kind_name(self, kind):
        return {"Highlight": t("Highlight"), "Underline": t("Underline"), "StrikeOut": t("Strikethrough"), "Ink": t("Pen"),
                "FreeText": t("Text box"), "Text": t("Note"), "Square": t("Rectangle"), "Circle": t("Ellipse"), "Line": t("Line"),
                "Polygon": t("Shape"), "PolyLine": t("Shape"), "Stamp": t("Image / stamp")}.get(kind, kind)

    def build_search(self):
        w = QWidget()
        w.setObjectName("searchbar")
        w.setAttribute(Qt.WA_StyledBackground, True)
        w.setFixedHeight(42)
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 0, 14, 0)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(t("Search in PDF"))
        self.search_edit.returnPressed.connect(self.run_search)
        h.addWidget(self.search_edit, 1)
        self.search_count = QLabel()
        self.search_count.setObjectName("small")
        h.addWidget(self.search_count)
        for text, slot in (("‹", lambda: self.step_hit(-1)), ("›", lambda: self.step_hit(1)), ("✕", self.close_search)):
            b = QPushButton(text)
            b.setObjectName("flat")
            b.setFixedSize(30, 28)
            b.clicked.connect(slot)
            h.addWidget(b)
        return w

    def build_side(self):
        w = QWidget()
        w.setObjectName("readerside")
        w.setAttribute(Qt.WA_StyledBackground, True)
        w.setFixedWidth(230)
        v = QVBoxLayout(w)
        v.setContentsMargins(8, 8, 8, 8)
        box = QWidget()
        box.setObjectName("segbox")
        box.setAttribute(Qt.WA_StyledBackground, True)
        bh = QHBoxLayout(box)
        bh.setContentsMargins(2, 2, 2, 2)
        grp = QButtonGroup(w)
        self.side_tab = "pages"
        for key, name in (("pages", t("Pages")), ("marks", t("Marks")), ("toc", t("Contents"))):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == "pages")
            b.setStyleSheet("padding:5px 7px")
            b.clicked.connect(lambda _=False, k=key: self.set_side(k))
            grp.addButton(b)
            bh.addWidget(b)
        v.addWidget(box)
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setIconSize(QSize(150, 200))
        self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setResizeMode(QListWidget.Adjust)
        self.thumbs.setSpacing(6)
        self.thumbs.setStyleSheet("QListWidget{border:none;background:transparent}")
        self.thumbs.itemClicked.connect(lambda it: self.goto_page(it.data(Qt.UserRole)))
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda _: self.thumb_timer.start())
        v.addWidget(self.thumbs, 1)
        self.marks = QListWidget()
        self.marks.setWordWrap(True)
        self.marks.setStyleSheet("QListWidget{border:none;background:transparent}QListWidget::item{padding:6px;border-radius:6px}")
        self.marks.itemClicked.connect(lambda it: it.data(Qt.UserRole) is not None and self.goto_page(it.data(Qt.UserRole)))
        v.addWidget(self.marks, 1)
        self.marks.hide()
        self.toc = QListWidget()
        self.toc.setWordWrap(True)
        self.toc.setStyleSheet("QListWidget{border:none;background:transparent}QListWidget::item{padding:5px;border-radius:6px}")
        self.toc.itemClicked.connect(lambda it: it.data(Qt.UserRole) is not None and self.goto_page(it.data(Qt.UserRole)))
        self.toc.setContextMenuPolicy(Qt.CustomContextMenu)
        self.toc.customContextMenuRequested.connect(self.toc_menu)
        v.addWidget(self.toc, 1)
        self.toc.hide()
        self.toc_add = QPushButton(t("Add bookmark"))
        self.toc_add.setObjectName("plain")
        self.toc_add.clicked.connect(lambda: self.run_tool(pt.add_bookmark, relayout=False))
        v.addWidget(self.toc_add)
        self.toc_add.hide()
        return w

    def refresh_icons(self):
        for b in self.findChildren(QToolButton):
            glyph = b.property("glyph")
            if glyph:
                themed_icon(b, glyph, int(b.property("glyph_size") or 22))

    def apply_style(self):
        self.refresh_icons()
        bg = "#2b2b2d" if theme.is_dark() else "#e8e8ec"
        self.scroll.setStyleSheet(f"QScrollArea{{background:{bg};border:none}}")
        c = theme.solid_colors()
        self.setObjectName("readerwin")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"#readerwin{{background:{c['bg']}}}" + theme.solid_css())
        theme.dark_title_bar(self)
        self.ribbon.setStyleSheet(
            f"#ribbon{{background:{c['side']};border-bottom:1px solid {c['line']}}}"
            f"#ribtabs{{background:{c['side']}}}"
            f"#props{{background:{theme.PALETTES[theme.STATE['mode']]['bg']};border-top:1px solid {c['line']}}}"
            f"QPushButton#ribtab{{background:transparent;border:none;border-bottom:2px solid transparent;padding:6px 12px;font-weight:600;color:{c['muted']}}}"
            f"QPushButton#ribtab:hover{{color:{c['text']}}}"
            f"QPushButton#ribtab:checked{{color:{theme.ACCENT};border-bottom:2px solid {theme.ACCENT}}}"
            f"QToolButton#rib, QToolButton#ribsmall{{background:transparent;border:none;border-radius:7px;padding:2px 4px;font-size:11px}}"
            f"QToolButton#rib:hover, QToolButton#ribsmall:hover{{background:{c['fill2']}}}"
            f"QToolButton#rib:checked, QToolButton#ribsmall:checked{{background:{theme.ACCENT};color:white}}"
            f"QLabel#ribcap{{color:{c['muted']};font-size:10px}}"
            f"QFrame#ribsep{{background:{c['line']};margin:6px 2px}}")
        self.search_bar.setStyleSheet(f"#searchbar{{background:{c['side']};border-bottom:1px solid {c['line']}}}")
        self.side.setStyleSheet(f"#readerside{{background:{c['side']};border-right:1px solid {c['line']}}}")
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        mono.setPointSize(11)
        self.text.setFont(mono)
        self.text.setStyleSheet(f"QPlainTextEdit{{border:none;padding:18px;background:{theme.PALETTES[theme.STATE['mode']]['bg']}}}")

    def set_mode(self, mode):
        self.mode = mode if self.doc is not None else "read"
        self.mode_buttons[self.mode].setChecked(True)
        self.ribbon.setVisible(self.mode == "edit")
        if self.mode == "read":
            self.clear_objects()
            self.set_tool("select")
        self.update_cursor()

    def set_tool(self, tool):
        if self.editor is not None:
            self.finish_editor(True)
        self.tool = tool
        b = self.tool_buttons.get(tool)
        if b:
            b.setChecked(True)
        self.clear_selection()
        if tool != "select":
            self.clear_objects()
        self.update_cursor()
        self.update_props()

    def update_cursor(self):
        cur = Qt.ArrowCursor if self.tool == "select" else {
            "pen": Qt.CrossCursor, "text": Qt.IBeamCursor, "note": Qt.PointingHandCursor, "eraser": Qt.ForbiddenCursor,
            "stamp": Qt.PointingHandCursor}.get(self.tool, Qt.CrossCursor)
        for lab, _, _ in self.pages:
            lab.setCursor(cur)

    def escape(self):
        if self.search_bar.isVisible():
            self.close_search()
        elif self.selected:
            self.clear_objects()
        elif self.sel:
            self.clear_selection()
        elif self.tool != "select":
            self.set_tool("select")
        else:
            self.close()

    def ask_save(self):
        if not self.dirty or self.doc is None:
            return True
        r = QMessageBox.question(self, core.APP_TITLE, t("Save your changes to this PDF?"),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Save:
            return self.save_doc()
        self.dirty = False
        return True

    def open_file(self, path, part=None):
        if not self.ask_save():
            return
        self.save_page()
        self.close_doc()
        self.path, self.part = path, part
        self.cache.clear()
        self.undo.clear()
        self.hits, self.hit, self.sel, self.selected = [], -1, None, []
        self.dirty = False
        self.apply_style()
        self.title.setText(os.path.basename(path))
        self.update_title()
        ext = os.path.splitext(path)[1].lower()
        self.buttons["done"].setVisible(part is not None)
        self.buttons["next"].setVisible(part is not None and self.next_part() is not None)
        self.page_label.setText("")
        if part:
            core.set_part(part["id"], status=max(1, part.get("status") or 0))
            core.run("UPDATE parts SET last_seen=? WHERE id=?", (time.time(), part["id"]))
        if ext in TEXT_EXT:
            self.show_text(path)
        elif ext in IMAGE_EXT:
            self.show_image(path)
        else:
            self.show_pdf(path)
        is_pdf = self.doc is not None
        for wdg in (self.mode_box, self.page_box, self.side_btn, self.buttons["search"], self.buttons["night"]):
            wdg.setVisible(is_pdf)
        if not is_pdf:
            self.side.hide()
            self.search_bar.hide()
        self.set_mode("read")
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def update_title(self):
        if self.path:
            self.setWindowTitle(f"{'* ' if self.dirty else ''}{os.path.basename(self.path)} · {t('Reader')}")

    def close_doc(self):
        if self.doc is not None:
            try:
                self.doc.close()
            except Exception:
                pass
        self.doc = None
        self.image = None

    def show_text(self, path):
        self.scroll.hide()
        self.text.show()
        for k in ("out", "in", "fit"):
            self.buttons[k].hide()
        try:
            with open(path, "rb") as f:
                data = f.read(5_000_000)
            try:
                txt = data.decode("utf-8")
            except UnicodeDecodeError:
                txt = data.decode("cp1254", "replace")
        except OSError as e:
            txt = str(e)
        self.text.setPlainText(txt)

    def show_image(self, path):
        self.text.hide()
        self.scroll.show()
        for k in ("out", "in", "fit"):
            self.buttons[k].show()
        self.image = QPixmap(path)
        self.fit = True
        self.layout_image()

    def layout_image(self):
        if self.image is None or self.image.isNull():
            return
        avail = self.scroll.viewport().width() - 2 * GAP
        if self.fit:
            self.zoom = min(1.0, avail / max(1, self.image.width()))
        dpr = self.devicePixelRatioF()
        w, h = int(self.image.width() * self.zoom), int(self.image.height() * self.zoom)
        holder = QWidget()
        holder.setFixedSize(max(w + 2 * GAP, self.scroll.viewport().width()), h + 2 * GAP)
        lab = QLabel(holder)
        pm = self.image.scaled(int(w * dpr), int(h * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        lab.setPixmap(pm)
        lab.setFixedSize(w, h)
        lab.move((holder.width() - w) // 2, GAP)
        self.scroll.setWidget(holder)
        self.page_label.setText(f"{int(self.zoom * 100)}%")

    def show_pdf(self, path):
        self.text.hide()
        self.scroll.show()
        for k in ("out", "in", "fit"):
            self.buttons[k].show()
        fitz = fitz_mod()
        try:
            self.doc = fitz.open(path)
            if self.doc.needs_pass:
                pw, ok = QInputDialog.getText(self, os.path.basename(path), t("This PDF is password protected. Password:"), QLineEdit.Password)
                if not ok or not self.doc.authenticate(pw):
                    raise ValueError(t("Wrong password"))
        except Exception as e:
            self.close_doc()
            self.text.setPlainText(t("Could not read: ") + str(e))
            self.scroll.hide()
            self.text.show()
            return
        self.fit = True
        self.relayout()
        page = int(_positions().get(os.path.normcase(path), 0))
        QTimer.singleShot(50, lambda: self.goto_page(page))

    def relayout(self, keep_page=None):
        self.sizes = [(p.rect.width, p.rect.height) for p in self.doc]
        self.layout_pdf(keep_page)
        self.build_thumbs()
        self.build_marks()
        self.build_toc()

    def replace_doc(self, new_doc):
        page = self.current_page()
        self.doc.close()
        self.doc = new_doc
        self.selected = []
        self.relayout(keep_page=min(page, len(self.doc) - 1))

    def layout_pdf(self, keep_page=None):
        if self.doc is None:
            return
        if self.editor is not None:
            self.finish_editor(True)
        avail = self.scroll.viewport().width() - 2 * GAP - 4
        maxw = max(w for w, _ in self.sizes)
        if self.fit:
            self.zoom = max(.3, min(3.0, avail / maxw))
        holder = QWidget()
        y = GAP
        self.pages = []
        width = max(int(maxw * self.zoom) + 2 * GAP, self.scroll.viewport().width())
        for i, (w, h) in enumerate(self.sizes):
            pw, ph = int(w * self.zoom), int(h * self.zoom)
            lab = PageLabel(self, i, holder)
            lab.setFixedSize(pw, ph)
            lab.setStyleSheet("background:#1e1e1e" if self.night else "background:white")
            lab.move((width - pw) // 2, y)
            self.pages.append((lab, y, ph))
            y += ph + GAP
        holder.setFixedSize(width, y)
        self.cache.clear()
        self.scroll.setWidget(holder)
        self.update_cursor()
        self.apply_hits()
        self.refresh_frames()
        if keep_page is not None:
            self.goto_page(keep_page)
        self.render_timer.start()

    def goto_page(self, i, y_in_page=None):
        if not self.pages:
            return
        i = max(0, min(len(self.pages) - 1, i))
        offset = 0 if y_in_page is None else max(0, y_in_page - 80)
        self.scroll.verticalScrollBar().setValue(self.pages[i][1] - GAP + offset)
        self.render_timer.start()
        self.update_label()

    def current_page(self):
        if not self.pages:
            return 0
        y = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() // 3
        for i, (_, top, h) in enumerate(self.pages):
            if top + h + GAP > y:
                return i
        return len(self.pages) - 1

    def update_label(self):
        if self.pages:
            n = self.current_page()
            if not self.page_box.hasFocus():
                self.page_box.setText(str(n + 1))
            self.page_label.setText(f"/ {len(self.pages)} · {int(self.zoom * 100)}%")

    def on_scroll(self, _):
        if self.doc is None:
            return
        self.render_timer.start()
        self.update_label()
        self.save_timer.start()
        bar = self.scroll.verticalScrollBar()
        if self.part and bar.maximum() > 0 and bar.value() >= bar.maximum() - 4 and len(self.pages) > 1:
            if (self.part.get("status") or 0) < 2:
                self.part["status"] = 2
                core.set_part(self.part["id"], status=2)
                self.window.toast(t("Marked as done") + ": " + self.part["title"])
                self.window.reload(refresh_page=False)

    def pixmap(self, i, zoom):
        fitz = fitz_mod()
        pix = self.doc[i].get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        if self.night:
            pix.invert_irect(pix.irect)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        return QPixmap.fromImage(img)

    def render_page(self, i):
        if i >= len(self.pages):
            return
        dpr = self.devicePixelRatioF()
        pm = self.pixmap(i, self.zoom * dpr)
        pm.setDevicePixelRatio(dpr)
        self.pages[i][0].setPixmap(pm)
        self.cache[i] = True

    def render_visible(self):
        if self.doc is None or not self.pages:
            return
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        for i, (lab, y, h) in enumerate(self.pages):
            near = y + h >= top - h and y <= bottom + h
            if near and i not in self.cache:
                self.render_page(i)
            elif not near and i in self.cache:
                lab.clear()
                del self.cache[i]

    def toggle_night(self):
        self.night = self.buttons["night"].isChecked()
        core.set_setting("reader_night", "1" if self.night else "0")
        if self.doc is not None:
            self.layout_pdf(keep_page=self.current_page())

    def toggle_side(self):
        self.side.setVisible(not self.side.isVisible())
        if self.side.isVisible():
            self.thumb_timer.start()
        QTimer.singleShot(0, self.fit_width if self.fit else self.render_visible)

    def set_side(self, key):
        self.side_tab = key
        self.thumbs.setVisible(key == "pages")
        self.marks.setVisible(key == "marks")
        self.toc.setVisible(key == "toc")
        self.toc_add.setVisible(key == "toc")
        if key == "marks":
            self.build_marks()
        if key == "toc":
            self.build_toc()

    def build_thumbs(self):
        self.thumbs.clear()
        if self.doc is None:
            return
        blank = QPixmap(150, 200)
        blank.fill(QColor("#ffffff"))
        for i in range(len(self.doc)):
            it = QListWidgetItem(QIcon(blank), str(i + 1))
            it.setData(Qt.UserRole, i)
            it.setData(Qt.UserRole + 1, False)
            self.thumbs.addItem(it)
        self.thumb_timer.start()

    def render_thumbs(self):
        if self.doc is None or not self.side.isVisible() or self.side_tab != "pages":
            return
        vr = self.thumbs.viewport().rect()
        done = 0
        for k in range(self.thumbs.count()):
            it = self.thumbs.item(k)
            if it.data(Qt.UserRole + 1):
                continue
            r = self.thumbs.visualItemRect(it)
            if r.bottom() < vr.top() - 300 or r.top() > vr.bottom() + 300:
                continue
            i = it.data(Qt.UserRole)
            it.setIcon(QIcon(self.pixmap(i, 150 / max(1, self.sizes[i][0]))))
            it.setData(Qt.UserRole + 1, True)
            done += 1
            if done >= 6:
                self.thumb_timer.start()
                return

    def build_marks(self):
        self.marks.clear()
        if self.doc is None:
            return
        for i in range(len(self.doc)):
            page = self.doc[i]
            for a in page.annots():
                text = ""
                if a.type[1] in TEXT_MARKUP:
                    try:
                        text = page.get_textbox(a.rect).strip().replace("\n", " ")
                    except Exception:
                        text = ""
                elif a.type[1] == "FreeText":
                    text = self.freetext_style(a).get("text", "")
                else:
                    text = a.info.get("content", "")
                lock = f" ({t('locked')})" if self.is_locked(a) else ""
                it = QListWidgetItem(f"{t('Page')} {i + 1} · {self.kind_name(a.type[1])}{lock}" + (f"\n{text[:120]}" if text else ""))
                it.setData(Qt.UserRole, i)
                self.marks.addItem(it)
        if self.marks.count() == 0:
            it = QListWidgetItem(t("No marks yet."))
            it.setFlags(Qt.NoItemFlags)
            self.marks.addItem(it)

    def build_toc(self):
        self.toc.clear()
        if self.doc is None:
            return
        for k, (lvl, title, page) in enumerate(self.doc.get_toc()):
            it = QListWidgetItem("    " * (lvl - 1) + f"{title}  ·  {page}")
            it.setData(Qt.UserRole, max(0, page - 1))
            it.setData(Qt.UserRole + 1, k)
            self.toc.addItem(it)
        if self.toc.count() == 0:
            it = QListWidgetItem(t("This PDF has no table of contents yet."))
            it.setFlags(Qt.NoItemFlags)
            self.toc.addItem(it)

    def toc_menu(self, pos):
        it = self.toc.itemAt(pos)
        if it is None or it.data(Qt.UserRole + 1) is None:
            return
        m = QMenu(self)
        m.addAction(t("Delete bookmark"), lambda: (pt.remove_bookmark(self, it.data(Qt.UserRole + 1)), self.mark_dirty(), self.build_toc()))
        m.exec(self.toc.mapToGlobal(pos))

    def to_pdf(self, i, pos):
        fitz = fitz_mod()
        return fitz.Point(pos.x() / self.zoom, pos.y() / self.zoom) * self.doc[i].derotation_matrix

    def to_pdf_rect(self, i, qrect):
        fitz = fitz_mod()
        r = fitz.Rect(self.to_pdf(i, qrect.topLeft()), self.to_pdf(i, qrect.bottomRight()))
        r.normalize()
        return r

    def to_label(self, i, rect):
        r = rect * self.doc[i].rotation_matrix
        r.normalize()
        return QRectF(r.x0 * self.zoom, r.y0 * self.zoom, r.width * self.zoom, r.height * self.zoom)

    def follow_link(self, i, pos):
        fitz = fitz_mod()
        p = self.to_pdf(i, pos)
        for link in self.doc[i].get_links():
            if fitz.Rect(link["from"]).contains(p):
                if link.get("uri"):
                    webbrowser.open(link["uri"])
                elif link.get("page") is not None and link["page"] >= 0:
                    self.goto_page(link["page"])
                return True
        return False

    def is_locked(self, a):
        fitz = fitz_mod()
        return bool(a.flags & fitz.PDF_ANNOT_IS_LOCKED)

    def group_of(self, a):
        subj = (a.info or {}).get("subject") or ""
        return subj if subj.startswith("rm-wm:") else None

    def find_annot(self, i, xref):
        if i >= len(self.doc):
            return None, None
        page = self.doc[i]
        for a in page.annots():
            if a.xref == xref:
                return page, a
        return page, None

    def selected_annots(self):
        out = []
        if self.doc is None:
            return out
        for i, xref in self.selected:
            page, a = self.find_annot(i, xref)
            if a is not None:
                out.append((i, a, page))
        self._keep = [pg for _, _, pg in out]
        return [(i, a) for i, a, _ in out]

    def annot_at(self, i, pos):
        page = self.doc[i]
        p = self.to_pdf(i, pos)
        hits = [a for a in page.annots() if a.rect.contains(p)]
        if not hits:
            return page, None
        return page, min(hits, key=lambda a: a.rect.width * a.rect.height)

    def refresh_frames(self):
        for lab, _, _ in self.pages:
            if lab.frames:
                lab.frames = []
                lab.update()
        if self.doc is None:
            return
        for i, a in self.selected_annots():
            if i < len(self.pages):
                lab = self.pages[i][0]
                lab.frames.append((self.to_label(i, a.rect), self.is_locked(a), a.type[1] in RECT_BASED | {"Polygon", "PolyLine", "Ink", "Line"}))
                lab.update()

    def clear_objects(self):
        if self.selected:
            self.selected = []
            self.refresh_frames()
            self.update_props()

    def select_objects(self, items, add=False):
        self.selected = (self.selected if add else []) + [x for x in items if x not in self.selected]
        self.refresh_frames()
        self.update_props()

    def select_all(self):
        if self.doc is None or self.mode != "edit":
            return
        self.set_tool("select")
        i = self.current_page()
        self.select_objects([(i, a.xref) for a in self.doc[i].annots()])

    def handle_hit(self, i, pos):
        for si, a in self.selected_annots():
            if si != i or self.is_locked(a) or a.type[1] in TEXT_MARKUP:
                continue
            r = self.to_label(i, a.rect)
            if abs(pos.x() - r.right()) <= HANDLE and abs(pos.y() - r.bottom()) <= HANDLE:
                return a
        return None

    def page_mouse(self, lab, kind, e):
        if self.doc is None or (e.button() if kind != "move" else None) == Qt.RightButton:
            return False
        if self.editor is not None and kind == "press":
            self.finish_editor(True)
            return True
        i, pos = lab.index, e.position()
        if self.mode == "edit" and self.tool == "select":
            return self.select_mouse(lab, kind, e, i, pos)
        if self.mode == "read":
            if kind == "press":
                p = self.to_pdf(i, pos)
                if pt.has_field(self.doc[i], p):
                    if pt.fill_field(self, i, p):
                        self.changed(i)
                    return True
                if self.follow_link(i, pos):
                    return True
                self.clear_selection()
                self.drag = ("text", i, pos)
            elif kind == "move" and self.drag and self.drag[0] == "text" and self.drag[1] == i:
                self.select_words(i, QRectF(self.drag[2], pos).normalized())
            elif kind == "release":
                self.drag = None
            return True
        if self.tool in RECT_TOOLS:
            if kind == "press":
                self.drag = ("rect", i, pos)
            elif kind == "move" and self.drag and self.drag[1] == i:
                start = self.drag[2]
                rect = QRectF(start, pos).normalized()
                if self.tool in ("line", "arrow", "darrow"):
                    path = QPainterPath(start)
                    path.lineTo(pos)
                    lab.preview = ("path", path, self.color, self.pen_width * self.zoom)
                elif self.tool == "ellipse":
                    lab.preview = ("ellipse", rect, self.color, self.pen_width * self.zoom)
                elif self.tool in SHAPE_KEYS and self.tool != "rect":
                    fitz = fitz_mod()
                    pts = shape_points(self.tool, fitz.Rect(rect.left(), rect.top(), rect.right(), rect.bottom()))
                    path = QPainterPath(QPointF(*pts[0]))
                    for x, y in pts[1:]:
                        path.lineTo(QPointF(x, y))
                    if self.tool != "check":
                        path.closeSubpath()
                    lab.preview = ("path", path, self.color, self.pen_width * self.zoom)
                elif self.tool in ("highlight", "underline", "strike", "link"):
                    lab.preview = ("rect", rect, self.mark_color if self.tool != "link" else "#0a84ff", 1)
                elif self.tool == "redact":
                    lab.preview = ("rect", rect, "#000000", 1)
                else:
                    lab.preview = ("frame", rect, self.color if self.tool == "rect" else "#0a84ff",
                                   max(1, self.pen_width * self.zoom) if self.tool == "rect" else 1)
                lab.update()
            elif kind == "release" and self.drag and self.drag[1] == i:
                start = self.drag[2]
                rect = QRectF(start, pos).normalized()
                lab.preview = None
                lab.update()
                self.drag = None
                if rect.width() > 3 or rect.height() > 3:
                    self.rect_tool(i, start, pos, rect)
            return True
        if self.tool == "pen":
            if kind == "press":
                self.drag = ("pen", i, [pos], QPainterPath(pos))
            elif kind == "move" and self.drag and self.drag[1] == i:
                self.drag[2].append(pos)
                self.drag[3].lineTo(pos)
                lab.preview = ("path", self.drag[3], self.color, self.pen_width * self.zoom)
                lab.update()
            elif kind == "release" and self.drag and self.drag[1] == i:
                pts = self.drag[2]
                lab.preview = None
                lab.update()
                self.drag = None
                if len(pts) > 1:
                    self.add_ink(i, pts)
            return True
        if kind != "press":
            return True
        if self.tool == "text":
            self.add_text(i, pos)
        elif self.tool == "note":
            self.add_note(i, pos)
        elif self.tool == "eraser":
            self.erase(i, pos)
        elif self.tool == "stamp":
            a = pt.add_stamp(self, i, self.to_pdf(i, pos))
            if a:
                self.changed(i, a)
        return True

    def select_mouse(self, lab, kind, e, i, pos):
        if kind == "double":
            page, a = self.annot_at(i, pos)
            if a is not None and a.type[1] == "FreeText" and not self.is_locked(a):
                self.edit_freetext(i, a.xref)
            elif a is not None and self.graphic_of(a) and not self.is_locked(a):
                self.insert_graphic(self.graphic_of(a), edit=(i, a.xref))
            return True
        if kind == "press":
            handle = self.handle_hit(i, pos)
            if handle is not None:
                self.drag = ("resize", i, pos, handle.xref, self.to_label(i, handle.rect))
                return True
            p = self.to_pdf(i, pos)
            if pt.has_field(self.doc[i], p):
                if pt.fill_field(self, i, p):
                    self.changed(i)
                return True
            page, a = self.annot_at(i, pos)
            if a is not None:
                key = (i, a.xref)
                add = bool(e.modifiers() & Qt.ShiftModifier)
                if key not in self.selected:
                    self.select_objects([key], add)
                self.clear_selection()
                self.drag = ("move", i, pos)
                return True
            self.clear_objects()
            self.clear_selection()
            self.drag = ("text", i, pos)
            return True
        if not self.drag:
            if kind == "move":
                cursor = Qt.ArrowCursor
                if self.handle_hit(i, pos) is not None:
                    cursor = Qt.SizeFDiagCursor
                else:
                    _, a = self.annot_at(i, pos)
                    if a is not None and not self.is_locked(a) and a.type[1] not in TEXT_MARKUP:
                        cursor = Qt.SizeAllCursor
                    elif a is None:
                        cursor = Qt.IBeamCursor
                lab.setCursor(cursor)
            return True
        mode = self.drag[0]
        if mode == "text":
            if kind == "move" and self.drag[1] == i:
                self.select_words(i, QRectF(self.drag[2], pos).normalized())
            elif kind == "release":
                self.drag = None
            return True
        if mode == "move":
            start = self.drag[2]
            dx, dy = pos.x() - start.x(), pos.y() - start.y()
            if kind == "move":
                frames = []
                for si, a in self.selected_annots():
                    if si == i:
                        r = self.to_label(i, a.rect)
                        locked = self.is_locked(a) or a.type[1] in TEXT_MARKUP
                        frames.append((r if locked else r.translated(dx, dy), locked, False))
                lab.frames = frames
                lab.update()
            elif kind == "release":
                self.drag = None
                if abs(dx) > 1 or abs(dy) > 1:
                    self.move_selected(dx / self.zoom, dy / self.zoom)
                else:
                    self.refresh_frames()
            return True
        if mode == "resize":
            _, si, start, xref, r0 = self.drag
            nr = QRectF(r0.topLeft(), QPointF(max(r0.left() + 8, pos.x()), max(r0.top() + 8, pos.y())))
            if kind == "move":
                lab.frames = [(nr, False, True)]
                lab.update()
            elif kind == "release":
                self.drag = None
                self.resize_object(si, xref, self.to_pdf_rect(si, nr))
            return True
        return True

    def transform_annot(self, page, a, new_rect):
        fitz = fitz_mod()
        kind = a.type[1]
        old = fitz.Rect(a.rect)
        if kind in RECT_BASED:
            a.set_rect(new_rect)
            a.update()
            return a
        if kind not in VERTEX_BASED:
            return a
        sx = new_rect.width / old.width if old.width else 1
        sy = new_rect.height / old.height if old.height else 1

        def tp(pt_):
            return (new_rect.x0 + (pt_[0] - old.x0) * sx, new_rect.y0 + (pt_[1] - old.y0) * sy)
        verts = a.vertices
        colors = a.colors or {}
        width = (a.border or {}).get("width", 1)
        opacity = a.opacity
        info = dict(a.info or {})
        flags = a.flags
        ends = a.line_ends if kind in ("Line", "PolyLine") else None
        page.delete_annot(a)
        if kind == "Line":
            n = page.add_line_annot(tp(verts[0]), tp(verts[1]))
        elif kind == "Polygon":
            n = page.add_polygon_annot([tp(v) for v in verts])
        elif kind == "PolyLine":
            n = page.add_polyline_annot([tp(v) for v in verts])
        else:
            n = page.add_ink_annot([[tp(v) for v in stroke] for stroke in verts])
        n.set_colors(stroke=colors.get("stroke"), fill=colors.get("fill") if kind == "Polygon" else None)
        n.set_border(width=width)
        if opacity is not None and opacity >= 0:
            n.set_opacity(opacity)
        if ends:
            n.set_line_ends(*ends)
        n.set_info(title=info.get("title", ""), subject=info.get("subject", ""), content=info.get("content", ""))
        n.set_flags(flags)
        n.update()
        return n

    def move_selected(self, dx_label, dy_label):
        fitz = fitz_mod()
        self.snapshot()
        new_sel = []
        moved_groups = set()
        for i, xref in list(self.selected):
            page, a = self.find_annot(i, xref)
            if a is None:
                continue
            if self.is_locked(a) or a.type[1] in TEXT_MARKUP:
                new_sel.append((i, xref))
                continue
            d = fitz.Point(dx_label, dy_label) * page.derotation_matrix - fitz.Point(0, 0) * page.derotation_matrix
            group = self.group_of(a)
            if group:
                if group in moved_groups:
                    continue
                moved_groups.add(group)
                for k in range(len(self.doc)):
                    pg = self.doc[k]
                    for b in list(pg.annots()):
                        if (b.info or {}).get("subject") == group and not self.is_locked(b):
                            dk = fitz.Point(dx_label, dy_label) * pg.derotation_matrix - fitz.Point(0, 0) * pg.derotation_matrix
                            n = self.transform_annot(pg, b, b.rect + (dk.x, dk.y, dk.x, dk.y))
                            if k == i:
                                new_sel.append((k, n.xref))
                    self.cache.pop(k, None)
                continue
            n = self.transform_annot(page, a, a.rect + (d.x, d.y, d.x, d.y))
            new_sel.append((i, n.xref))
            self.cache.pop(i, None)
        self.selected = new_sel
        self.after_object_change()

    def resize_object(self, i, xref, new_rect):
        page, a = self.find_annot(i, xref)
        if a is None or self.is_locked(a):
            self.refresh_frames()
            return
        self.snapshot()
        group = self.group_of(a)
        if group:
            sx = new_rect.width / a.rect.width if a.rect.width else 1
            sy = new_rect.height / a.rect.height if a.rect.height else 1
            new_sel = []
            for k in range(len(self.doc)):
                pg = self.doc[k]
                for b in list(pg.annots()):
                    if (b.info or {}).get("subject") == group and not self.is_locked(b):
                        r = b.rect
                        nr = type(r)(r.x0, r.y0, r.x0 + r.width * sx, r.y0 + r.height * sy)
                        n = self.transform_annot(pg, b, nr)
                        if k == i:
                            new_sel.append((k, n.xref))
                self.cache.pop(k, None)
            self.selected = new_sel
        else:
            n = self.transform_annot(page, a, new_rect)
            self.selected = [(i, n.xref) if (si, x) == (i, xref) else (si, x) for si, x in self.selected]
        self.after_object_change()

    def after_object_change(self):
        self.mark_dirty()
        self.cache.clear()
        self.render_visible()
        self.refresh_frames()
        self.update_props()
        if self.side.isVisible() and self.side_tab == "marks":
            self.build_marks()

    def nudge(self, dx, dy):
        if self.mode == "edit" and self.tool == "select" and self.selected and not self.search_edit.hasFocus() and not self.page_box.hasFocus():
            self.move_selected(dx, dy)

    def set_lock(self, on):
        fitz = fitz_mod()
        for i, xref in self.selected:
            page, a = self.find_annot(i, xref)
            if a is None:
                continue
            group = self.group_of(a)
            targets = [(pg, b) for pg in self.doc for b in pg.annots() if (b.info or {}).get("subject") == group] if group else [(page, a)]
            for _, b in targets:
                flags = b.flags | fitz.PDF_ANNOT_IS_LOCKED if on else b.flags & ~fitz.PDF_ANNOT_IS_LOCKED
                b.set_flags(flags)
                b.update()
        self.mark_dirty()
        self.refresh_frames()
        self.window.toast(t("Locked") if on else t("Unlocked"))

    def toggle_lock(self):
        sel = self.selected_annots()
        if not sel:
            self.window.toast(t("Select an object first."))
            return
        self.set_lock(not all(self.is_locked(a) for _, a in sel))
        self.update_props()

    def apply_selected(self, stroke="keep", fill="keep", width=None, opacity=None):
        self.snapshot()
        for i, xref in self.selected:
            page, a = self.find_annot(i, xref)
            if a is None or self.is_locked(a):
                continue
            colors = a.colors or {}
            kind = a.type[1]
            if stroke != "keep" or fill != "keep":
                st = rgb(stroke) if stroke not in ("keep", None) else colors.get("stroke")
                fl = (rgb(fill) if fill else []) if fill != "keep" else colors.get("fill")
                if kind in ("Square", "Circle", "Polygon"):
                    a.set_colors(stroke=st, fill=fl)
                else:
                    a.set_colors(stroke=st)
            if width is not None:
                a.set_border(width=width)
            if opacity is not None:
                a.set_opacity(opacity)
            a.update()
            self.cache.pop(i, None)
        self.after_object_change()

    def freetext_style(self, a):
        try:
            st = json.loads((a.info or {}).get("title") or "{}")
            if not isinstance(st, dict):
                st = {}
        except ValueError:
            st = {}
        st.setdefault("text", (a.info or {}).get("content", ""))
        for k, v in self.text_style.items():
            st.setdefault(k, v)
        return st

    def restyle_text(self, **kw):
        sel = self.selected_annots()
        if len(sel) != 1:
            return
        i, a = sel[0]
        if self.is_locked(a):
            return
        style = self.freetext_style(a)
        style.update(kw)
        self.text_style.update({k: style[k] for k in ("font", "size", "color", "bold", "italic", "align")})
        self.snapshot()
        page, a = self.find_annot(i, a.xref)
        origin, width = a.rect.tl, a.rect.width
        page.delete_annot(a)
        n = self.put_text(i, origin, style, record=False, width=width)
        self.selected = [(i, n.xref)]
        self.after_object_change()

    def edit_freetext(self, i, xref):
        page, a = self.find_annot(i, xref)
        if a is None or self.is_locked(a):
            return
        style = self.freetext_style(a)
        pos = self.to_label(i, a.rect)
        self.snapshot()
        page.delete_annot(a)
        self.selected = []
        self.refresh_frames()
        self.render_page(i)
        self.mark_dirty()
        text = style.pop("text", "")
        self.start_editor(i, pos.topLeft(), style, text, pos.width(), replacing=True)

    def delete_selected_objects(self):
        if self.mode != "edit" or not self.selected or self.search_edit.hasFocus() or self.page_box.hasFocus():
            return
        self.snapshot()
        skipped = 0
        groups = set()
        for i, xref in list(self.selected):
            page, a = self.find_annot(i, xref)
            if a is None:
                continue
            if self.is_locked(a):
                skipped += 1
                continue
            g = self.group_of(a)
            if g:
                groups.add(g)
            else:
                page.delete_annot(a)
        for g in groups:
            for pg in self.doc:
                for b in list(pg.annots()):
                    if (b.info or {}).get("subject") == g and not self.is_locked(b):
                        pg.delete_annot(b)
        self.selected = []
        self.after_object_change()
        if skipped:
            self.window.toast(t("{n} locked objects were not deleted", n=skipped))

    def duplicate_selected(self):
        if self.mode != "edit" or not self.selected:
            return
        fitz = fitz_mod()
        self.snapshot()
        new_sel = []
        for i, xref in list(self.selected):
            page, a = self.find_annot(i, xref)
            if a is None or a.type[1] in TEXT_MARKUP or a.type[1] == "Stamp":
                continue
            kind = a.type[1]
            off = (14, 14, 14, 14)
            if kind == "FreeText":
                n = self.put_text(i, a.rect.tl + (14, 14), self.freetext_style(a), record=False, width=a.rect.width)
            elif kind == "Text":
                n = page.add_text_annot(a.rect.tl + (14, 14), (a.info or {}).get("content", ""), icon="Note")
                n.set_colors(stroke=(a.colors or {}).get("stroke"))
                n.update()
            elif kind in ("Square", "Circle"):
                n = page.add_rect_annot(a.rect + off) if kind == "Square" else page.add_circle_annot(a.rect + off)
                n.set_colors(stroke=(a.colors or {}).get("stroke"), fill=(a.colors or {}).get("fill"))
                n.set_border(width=(a.border or {}).get("width", 1))
                if a.opacity is not None and a.opacity >= 0:
                    n.set_opacity(a.opacity)
                n.update()
            else:
                verts = a.vertices
                if kind == "Line":
                    n = page.add_line_annot(fitz.Point(verts[0]) + (14, 14), fitz.Point(verts[1]) + (14, 14))
                elif kind == "Polygon":
                    n = page.add_polygon_annot([(x + 14, y + 14) for x, y in verts])
                elif kind == "PolyLine":
                    n = page.add_polyline_annot([(x + 14, y + 14) for x, y in verts])
                else:
                    n = page.add_ink_annot([[(x + 14, y + 14) for x, y in s] for s in verts])
                c = a.colors or {}
                n.set_colors(stroke=c.get("stroke"), fill=c.get("fill") if kind == "Polygon" else None)
                n.set_border(width=(a.border or {}).get("width", 1))
                if kind in ("Line", "PolyLine") and a.line_ends:
                    n.set_line_ends(*a.line_ends)
                if a.opacity is not None and a.opacity >= 0:
                    n.set_opacity(a.opacity)
                n.update()
            new_sel.append((i, n.xref))
            self.cache.pop(i, None)
        if new_sel:
            self.selected = new_sel
        self.after_object_change()

    def rect_tool(self, i, start, end, qrect):
        tool = self.tool
        r = self.to_pdf_rect(i, qrect)
        if tool in ("highlight", "underline", "strike"):
            self.mark_text(i, qrect, tool)
        elif tool in ("line", "arrow", "darrow"):
            self.add_line(i, start, end)
        elif tool == "image":
            self.add_image(i, qrect)
        elif tool in SHAPE_KEYS:
            self.add_shape(i, qrect)
        elif tool == "link":
            if pt.add_link(self, i, r):
                self.changed(i)
        elif tool.startswith("field_"):
            if pt.add_field(self, i, r, tool[6:]):
                self.changed(i)
        elif tool == "crop":
            all_pages = QMessageBox.question(self, core.APP_TITLE, t("Crop every page the same way?")) == QMessageBox.Yes
            pt.crop_page(self, i, r, all_pages)
            self.changed(i, relayout=True)
        elif tool == "redact":
            if QMessageBox.question(self, core.APP_TITLE, t("Permanently black out this area? The text under it is deleted.")) == QMessageBox.Yes:
                pt.redact(self, i, r)
                self.changed(i)

    def select_words(self, i, qrect):
        fitz = fitz_mod()
        page = self.doc[i]
        r = self.to_pdf_rect(i, qrect)
        words = [w for w in page.get_text("words") if fitz.Rect(w[:4]).intersects(r)]
        self.sel = (i, words, qrect)
        lab = self.pages[i][0]
        lab.selection = [self.to_label(i, fitz.Rect(w[:4])) for w in words]
        lab.update()

    def clear_selection(self):
        if self.sel:
            i = self.sel[0]
            if i < len(self.pages):
                self.pages[i][0].selection = []
                self.pages[i][0].update()
        self.sel = None

    def selected_text(self):
        if not self.sel:
            return ""
        words = sorted(self.sel[1], key=lambda w: (w[5], w[6], w[7]))
        out, last = [], None
        for w in words:
            key = (w[5], w[6])
            if last is not None and key != last:
                out.append("\n" if key[0] != last[0] else " ")
            elif out:
                out.append(" ")
            out.append(w[4])
            last = key
        return "".join(out).strip()

    def selection_rect(self):
        fitz = fitz_mod()
        if not self.sel or not self.sel[1]:
            return None
        r = fitz.Rect()
        for w in self.sel[1]:
            r |= fitz.Rect(w[:4])
        return r

    def copy_selection(self):
        if self.text.isVisible():
            self.text.copy()
            return
        txt = self.selected_text()
        if txt:
            QGuiApplication.clipboard().setText(txt)
            self.window.toast(t("Copied"))

    def change_selected(self):
        r = self.selection_rect()
        if r is None:
            self.window.toast(t("Select the text first (Select tool)."))
            return
        i = self.sel[0]
        old = self.selected_text()
        self.clear_selection()
        if pt.edit_text(self, i, r, old):
            self.changed(i)

    def delete_selected(self):
        r = self.selection_rect()
        if r is None:
            self.window.toast(t("Select the text first (Select tool)."))
            return
        i = self.sel[0]
        self.clear_selection()
        pt.delete_text(self, i, r)
        self.changed(i)

    def page_menu(self, lab, pos):
        if self.doc is None:
            return
        m = QMenu(self)
        if self.mode == "edit" and self.selected:
            if any(self.graphic_of(self.find_annot(i, x)[1]) for i, x in self.selected):
                m.addAction(t("Edit graphic code"), self.edit_selected_graphic)
                m.addSeparator()
            m.addAction(t("Lock or unlock") + "  Ctrl+L", self.toggle_lock)
            m.addAction(t("Duplicate") + "  Ctrl+D", self.duplicate_selected)
            m.addAction(t("Delete") + "  Del", self.delete_selected_objects)
            m.addSeparator()
        if self.sel and self.sel[0] == lab.index and self.sel[1]:
            m.addAction(t("Copy"), self.copy_selection)
            m.addSeparator()
            for key, name in (("highlight", "Highlight"), ("underline", "Underline"), ("strike", "Strikethrough")):
                m.addAction(t(name), lambda k=key: self.mark_selection(k))
            m.addSeparator()
            m.addAction(t("Change text"), self.change_selected)
            m.addAction(t("Delete text"), self.delete_selected)
            m.addSeparator()
        m.addAction(t("Add note here"), lambda: self.add_note(lab.index, QPointF(pos)))
        m.addAction(t("Add text here"), lambda: self.add_text(lab.index, QPointF(pos)))
        m.exec(lab.mapToGlobal(pos))

    def mark_selection(self, kind):
        if not self.sel:
            return
        i, words, qrect = self.sel
        self.clear_selection()
        self.mark_text(i, qrect, kind, words)

    def mark_dirty(self):
        self.dirty = True
        self.update_title()

    def changed(self, i, annot=None, relayout=False):
        if annot is not None:
            self.undo.append(("annot", i, annot.xref))
        self.mark_dirty()
        if relayout:
            self.relayout(keep_page=min(i, len(self.doc) - 1))
        else:
            self.render_page(i)
            self.refresh_frames()
            if self.side.isVisible() and self.side_tab == "marks":
                self.build_marks()
            it = self.thumbs.item(i)
            if it is not None:
                it.setData(Qt.UserRole + 1, False)
                self.thumb_timer.start()

    def run_tool(self, fn, done_text=None, changes=True, relayout=True):
        if self.doc is None:
            return
        try:
            res = fn(self)
        except Exception as e:
            pt.warn(self, str(e))
            return
        if not res:
            return
        if changes:
            if relayout:
                self.changed(self.current_page(), relayout=True)
            else:
                self.mark_dirty()
                self.build_toc()
        if done_text:
            n = res if isinstance(res, int) and not isinstance(res, bool) else ""
            self.window.toast(done_text.replace("{n}", str(n)))
        elif changes:
            self.window.toast(t("Done") + " · " + t("Save") + " (Ctrl+S)")

    def snapshot(self):
        self.undo.append(("snap", self.current_page(), self.doc.tobytes(garbage=0)))
        snaps = [k for k, u in enumerate(self.undo) if u[0] == "snap"]
        if len(snaps) > MAX_SNAPSHOTS:
            del self.undo[snaps[0]]

    def mark_text(self, i, qrect, kind, words=None):
        fitz = fitz_mod()
        page = self.doc[i]
        r = self.to_pdf_rect(i, qrect)
        if words is None:
            words = [w for w in page.get_text("words") if fitz.Rect(w[:4]).intersects(r)]
        color = rgb(self.mark_color)
        if words:
            quads = [fitz.Rect(w[:4]).quad for w in words]
            a = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                 "strike": page.add_strikeout_annot}[kind](quads)
            a.set_colors(stroke=color)
        else:
            a = page.add_rect_annot(r)
            a.set_colors(stroke=color, fill=color)
            a.set_opacity(.35)
            a.set_border(width=0)
        a.update()
        self.changed(i, a)

    def style_shape(self, a, fillable):
        a.set_colors(stroke=rgb(self.color), fill=rgb(self.fill) if (fillable and self.fill) else None)
        a.set_border(width=self.pen_width)
        if self.opacity < 1:
            a.set_opacity(self.opacity)
        a.update()

    def add_shape(self, i, qrect):
        page = self.doc[i]
        r = self.to_pdf_rect(i, qrect)
        tool = self.tool
        if tool == "rect":
            a = page.add_rect_annot(r)
        elif tool == "ellipse":
            a = page.add_circle_annot(r)
        else:
            pts = shape_points(tool, r)
            a = page.add_polyline_annot(pts) if tool == "check" else page.add_polygon_annot(pts)
        self.style_shape(a, tool in FILLABLE)
        self.changed(i, a)

    def add_line(self, i, p1, p2):
        fitz = fitz_mod()
        page = self.doc[i]
        a = page.add_line_annot(self.to_pdf(i, p1), self.to_pdf(i, p2))
        if self.tool == "arrow":
            a.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_OPEN_ARROW)
        elif self.tool == "darrow":
            a.set_line_ends(fitz.PDF_ANNOT_LE_OPEN_ARROW, fitz.PDF_ANNOT_LE_OPEN_ARROW)
        self.style_shape(a, False)
        self.changed(i, a)

    def add_image(self, i, qrect):
        path, _ = QFileDialog.getOpenFileName(self, t("Image / signature"), os.path.expanduser("~"), "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            pt.warn(self, t("Could not read: ") + os.path.basename(path))
            return
        r = self.to_pdf_rect(i, qrect)
        ratio = img.height() / max(1, img.width())
        if r.width * ratio <= r.height:
            r.y1 = r.y0 + r.width * ratio
        else:
            r.x1 = r.x0 + r.height / ratio
        a = self.doc[i].add_stamp_annot(r, stamp=pt.qimage_png(img))
        a.set_info(title="RemindMe", subject="rm-image", content=os.path.basename(path))
        a.update()
        self.changed(i, a)

    def add_ink(self, i, pts):
        page = self.doc[i]
        a = page.add_ink_annot([[tuple(self.to_pdf(i, p)) for p in pts]])
        self.style_shape(a, False)
        self.changed(i, a)

    def put_text(self, i, point, vals, record=True, width=None):
        fitz = fitz_mod()
        page = self.doc[i]
        f = QFont(vals["font"])
        f.setPixelSize(int(vals["size"]))
        f.setBold(vals["bold"])
        f.setItalic(vals["italic"])
        lines = vals["text"].split("\n")
        if width is None:
            fm = QFontMetricsF(f)
            width = max(fm.horizontalAdvance(line) for line in lines) * 1.25 + 16
        doc = QTextDocument()
        doc.setDefaultFont(f)
        doc.setDocumentMargin(0)
        doc.setPlainText(vals["text"])
        doc.setTextWidth(max(20, width - 10))
        h = doc.size().height() * 1.15 + 12
        rect = fitz.Rect(point.x, point.y, point.x + width, point.y + h)
        align = vals.get("align", "left")
        css = (f"font-family:{CSS_FONT.get(vals['font'], 'sans-serif')}; font-size:{vals['size']}pt; color:{vals['color']};"
               f" font-weight:{'bold' if vals['bold'] else 'normal'}; font-style:{'italic' if vals['italic'] else 'normal'};"
               f" text-align:{align}")
        a = page.add_freetext_annot(rect, vals["text"], fontsize=vals["size"], richtext=True, style=css)
        info = {k: vals.get(k) for k in ("font", "size", "color", "bold", "italic", "text")}
        info["align"] = align
        a.set_info(title=json.dumps(info, ensure_ascii=False), content=vals["text"])
        a.update()
        if record:
            self.changed(i, a)
        return a

    def add_text(self, i, pos):
        style = dict(self.text_style)
        self.start_editor(i, pos, style)

    def add_note(self, i, pos):
        text, ok = QInputDialog.getMultiLineText(self, t("Note"), t("Your note:"))
        if ok and text.strip():
            a = self.doc[i].add_text_annot(self.to_pdf(i, pos), text.strip(), icon="Note")
            a.set_colors(stroke=rgb(self.mark_color))
            a.update()
            self.changed(i, a)

    def erase(self, i, pos):
        page, a = self.annot_at(i, pos)
        if a is None:
            return
        if self.is_locked(a):
            self.window.toast(t("This object is locked."))
            return
        self.snapshot()
        g = self.group_of(a)
        if g:
            for pg in self.doc:
                for b in list(pg.annots()):
                    if (b.info or {}).get("subject") == g and not self.is_locked(b):
                        pg.delete_annot(b)
            self.cache.clear()
            self.render_visible()
            self.mark_dirty()
        else:
            page.delete_annot(a)
            self.changed(i)

    def rotate_page(self, deg):
        if self.doc is None:
            return
        i = self.current_page()
        self.snapshot()
        page = self.doc[i]
        page.set_rotation((page.rotation + deg) % 360)
        self.changed(i, relayout=True)

    def move_page(self, step):
        if self.doc is None:
            return
        i = self.current_page()
        j = i + step
        if not 0 <= j < len(self.doc):
            return
        self.snapshot()
        target = j if step < 0 else (j + 1 if j + 1 < len(self.doc) else -1)
        self.doc.move_page(i, target)
        self.selected = []
        self.changed(j, relayout=True)

    def insert_blank(self):
        if self.doc is None:
            return
        i = self.current_page()
        w, h = self.sizes[i]
        self.snapshot()
        self.doc.new_page(i + 1, width=w, height=h)
        self.selected = []
        self.changed(i + 1, relayout=True)

    def insert_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Merge PDF"), os.path.dirname(self.path or ""), "PDF (*.pdf)")
        if not path:
            return
        try:
            other = fitz_mod().open(path)
        except Exception as e:
            pt.warn(self, t("Could not read: ") + str(e))
            return
        self.snapshot()
        start = len(self.doc)
        self.doc.insert_pdf(other)
        other.close()
        self.changed(start, relayout=True)

    def delete_page(self):
        if self.doc is None or len(self.doc) <= 1:
            return
        i = self.current_page()
        if QMessageBox.question(self, core.APP_TITLE, t("Delete page {n}?", n=i + 1)) != QMessageBox.Yes:
            return
        self.snapshot()
        self.doc.delete_page(i)
        self.selected = []
        self.changed(min(i, len(self.doc) - 1), relayout=True)

    def undo_last(self):
        while self.undo:
            entry = self.undo.pop()
            if entry[0] == "snap":
                _, page_no, data = entry
                self.doc.close()
                self.doc = fitz_mod().open(stream=data, filetype="pdf")
                self.selected = []
                self.mark_dirty()
                self.relayout(keep_page=min(page_no, len(self.doc) - 1))
                self.update_props()
                return
            _, i, xref = entry
            page, a = self.find_annot(i, xref)
            if a is not None:
                page.delete_annot(a)
                self.selected = [x for x in self.selected if x != (i, xref)]
                self.changed(i)
                self.update_props()
                return

    def save_doc(self):
        self.finish_editor(True)
        if self.doc is None or not self.dirty:
            return True
        try:
            same = self.doc.name and os.path.normcase(self.doc.name) == os.path.normcase(self.path)
            if same and self.doc.can_save_incrementally():
                self.doc.saveIncr()
            else:
                tmp = self.path + ".rm-tmp"
                self.doc.save(tmp, garbage=1, deflate=True)
                page = self.current_page()
                self.doc.close()
                os.replace(tmp, self.path)
                self.doc = fitz_mod().open(self.path)
                self.undo = [u for u in self.undo if u[0] != "snap"]
                self.relayout(keep_page=page)
            self.dirty = False
            self.update_title()
            self.window.toast(t("Saved"))
            return True
        except Exception as e:
            pt.warn(self, t("Could not save: ") + str(e))
            return False

    def save_copy(self):
        if self.doc is None:
            return
        base = os.path.splitext(self.path)[0] + " (" + t("copy") + ").pdf"
        path, _ = QFileDialog.getSaveFileName(self, t("Save a copy"), base, "PDF (*.pdf)")
        if path:
            try:
                self.doc.save(path, garbage=1, deflate=True)
                self.window.toast(t("Saved") + ": " + os.path.basename(path))
            except Exception as e:
                pt.warn(self, t("Could not save: ") + str(e))

    def compress(self):
        if self.doc is None:
            return
        try:
            res = pt.compress(self)
        except Exception as e:
            pt.warn(self, str(e))
            return
        if res:
            before, after, path = res
            pt.info(self, t("Saved: {f}", f=os.path.basename(path)) + "\n" + f"{before / 1048576:.1f} MB → {after / 1048576:.1f} MB")

    def convert(self, kind):
        if self.doc is None:
            return
        self.window.toast(t("Converting…"))
        QGuiApplication.processEvents()
        try:
            path = pt.export_text(self, kind)
        except Exception as e:
            pt.warn(self, str(e))
            return
        if path:
            self.window.toast(t("Saved") + ": " + os.path.basename(path))

    def export_images(self, fmt):
        if self.doc is None:
            return
        try:
            n = pt.export_images(self, fmt)
        except Exception as e:
            pt.warn(self, str(e))
            return
        if n:
            self.window.toast(t("{n} images saved", n=n))

    def safe(self, fn):
        if self.doc is None:
            return None
        try:
            return fn(self)
        except Exception as e:
            pt.warn(self, str(e))
            return None

    def created(self, path):
        if path:
            self.window.toast(t("Saved") + ": " + os.path.basename(path))
            self.open_file(path)

    def export_page(self):
        if self.doc is None:
            return
        i = self.current_page()
        base = os.path.splitext(self.path)[0] + f" - {t('Page').lower()} {i + 1}.png"
        path, _ = QFileDialog.getSaveFileName(self, t("This page"), base, "PNG (*.png)")
        if path:
            fitz = fitz_mod()
            self.doc[i].get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False).save(path)
            self.window.toast(t("Saved") + ": " + os.path.basename(path))

    def open_search(self):
        if self.doc is None:
            return
        self.search_bar.show()
        if self.sel:
            self.search_edit.setText(self.selected_text()[:80])
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def close_search(self):
        self.search_bar.hide()
        self.hits, self.hit = [], -1
        self.apply_hits()
        self.search_count.setText("")

    def run_search(self):
        q = self.search_edit.text().strip()
        if not q or self.doc is None:
            return
        if self.hits and getattr(self, "_last_q", None) == q:
            self.step_hit(1)
            return
        self._last_q = q
        self.hits = []
        for i in range(len(self.doc)):
            for r in self.doc[i].search_for(q):
                self.hits.append((i, r))
        self.hit = -1
        self.apply_hits()
        if self.hits:
            start = self.current_page()
            self.hit = next((k for k, (i, _) in enumerate(self.hits) if i >= start), 0) - 1
            self.step_hit(1)
        else:
            self.search_count.setText(t("No results"))

    def step_hit(self, d):
        if not self.hits:
            return
        self.hit = (self.hit + d) % len(self.hits)
        i, r = self.hits[self.hit]
        self.apply_hits()
        self.goto_page(i, self.to_label(i, r).y())
        self.search_count.setText(f"{self.hit + 1} / {len(self.hits)}")

    def apply_hits(self):
        for lab, _, _ in self.pages:
            if lab.marks:
                lab.marks, lab.current_mark = [], None
                lab.update()
        for k, (i, r) in enumerate(self.hits):
            if i < len(self.pages):
                lab = self.pages[i][0]
                if k == self.hit:
                    lab.current_mark = len(lab.marks)
                lab.marks.append(self.to_label(i, r))
                lab.update()

    def set_zoom(self, z):
        self.fit = False
        self.zoom = max(.25, min(4.0, z))
        if self.doc is not None:
            self.layout_pdf(keep_page=self.current_page())
        elif self.image is not None:
            self.layout_image()

    def fit_width(self):
        if self.editor is not None and self.sender() is not None and not isinstance(self.sender(), QPushButton):
            return
        self.fit = True
        if self.doc is not None:
            self.layout_pdf(keep_page=self.current_page())
        elif self.image is not None:
            self.layout_image()

    def save_page(self):
        if self.doc is not None and self.path:
            _save_position(self.path, self.current_page())

    def mark_done(self):
        if self.part:
            core.set_part(self.part["id"], status=2)
            self.part["status"] = 2
            self.window.toast(t("Marked as done") + ": " + self.part["title"])
            self.window.reload(refresh_page=False)

    def next_part(self):
        if not self.part:
            return None
        parts = [p for p in core.parts_of(self.part["item_id"]) if not p["hidden"] and p["idx"] > self.part["idx"]]
        return parts[0] if parts else None

    def next_file(self):
        p = self.next_part()
        if p:
            self.save_page()
            self.window.open_part(p["id"])

    def open_external(self):
        if self.path and self.ask_save():
            os.startfile(self.path)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.fit and self.editor is None:
            if not hasattr(self, "_rz"):
                self._rz = QTimer(self, singleShot=True, interval=120, timeout=self.fit_width)
            self._rz.start()

    def closeEvent(self, e):
        self.finish_editor(True)
        if not self.ask_save():
            e.ignore()
            return
        self.save_page()
        self.close_doc()
        self.scroll.takeWidget()
        e.accept()
