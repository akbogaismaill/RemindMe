import json
import os

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from remindme import core

ACCENTS = {"red": "#fa233b", "blue": "#0a84ff", "graphite": "#8e8e93", "green": "#1fa855"}
PALETTES = {
    "light": {"bg": "#ffffff", "side": "#f5f5f7", "text": "#1d1d1f", "muted": "#6e6e73", "fill": "#f2f2f4", "fill2": "#e9e9ec",
              "hover": "#dedee2", "line": "#e5e5ea", "input": "#ffffff", "border": "#d2d2d7", "player": "#fafafa",
              "seg_on": "#ffffff", "track": "#e5e5ea", "strong": "#1d1d1f", "on_strong": "#ffffff"},
    "dark": {"bg": "#1e1e1e", "side": "#252527", "text": "#f5f5f7", "muted": "#98989d", "fill": "#2c2c2e", "fill2": "#3a3a3c",
             "hover": "#48484a", "line": "#38383a", "input": "#2c2c2e", "border": "#48484a", "player": "#232325",
             "seg_on": "#636366", "track": "#3a3a3c", "strong": "#f5f5f7", "on_strong": "#1d1d1f"},
}
THEMES = ["system", "light", "dark", "glass", "glass_dark"]
STATE = {"theme": "system", "accent": "red", "mode": "light", "glass": False}
C = dict(PALETTES["light"])
ACCENT = ACCENTS["red"]
TEXT = C["text"]
MUTED = C["muted"]
SIDEBAR = C["side"]
FILL = C["fill"]
LINE = C["line"]


def system_dark():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def load():
    th = core.get_setting("theme", "system")
    ac = core.get_setting("accent", "red")
    apply(th if th in THEMES else "system", ac if ac in ACCENTS else "red")


def apply(theme_name, accent):
    global ACCENT, TEXT, MUTED, SIDEBAR, FILL, LINE
    mode = "dark" if theme_name in ("dark", "glass_dark") or (theme_name == "system" and system_dark()) else "light"
    STATE.update(theme=theme_name, accent=accent, mode=mode, glass=theme_name in ("glass", "glass_dark"))
    C.clear()
    C.update(PALETTES[mode])
    if STATE["glass"]:
        a = "rgba(255,255,255,{})" if mode == "light" else "rgba(30,30,32,{})"
        # Enough tint that a bright or busy window behind cannot wash out the text (the blur still shows through),
        # and stronger secondary text so labels and descriptions do not fade into the frosted background.
        if mode == "light":
            C.update(bg=a.format(".62"), side=a.format(".50"), player=a.format(".66"), muted="#4e4e54")
        else:
            C.update(bg=a.format(".80"), side=a.format(".72"), player=a.format(".82"), muted="#c2c2c8")
        if mode == "light":
            C.update(fill="rgba(0,0,0,.06)", fill2="rgba(0,0,0,.09)", hover="rgba(0,0,0,.12)",
                     seg_on="rgba(255,255,255,.85)", track="rgba(0,0,0,.10)", line="rgba(0,0,0,.10)")
        else:
            C.update(fill="rgba(255,255,255,.08)", fill2="rgba(255,255,255,.13)", hover="rgba(255,255,255,.18)",
                     seg_on="rgba(255,255,255,.28)", track="rgba(255,255,255,.14)", line="rgba(255,255,255,.12)")
    ACCENT = ACCENTS[accent]
    TEXT, MUTED, SIDEBAR, FILL, LINE = C["text"], C["muted"], C["side"], C["fill"], C["line"]


def qcolor(value):
    v = (value or "").strip()
    if v.startswith("rgba(") and v.endswith(")"):
        parts = [x.strip() for x in v[5:-1].split(",")]
        try:
            r, g, b = (int(float(x)) for x in parts[:3])
            a = float(parts[3]) if len(parts) > 3 else 1.0
            return QColor(r, g, b, int(round(max(0.0, min(1.0, a)) * 255)))
        except ValueError:
            pass
    c = QColor(v)
    return c if c.isValid() else QColor(PALETTES[STATE["mode"]].get("fill", "#f2f2f4"))


def is_dark():
    return STATE["mode"] == "dark"


def dark_title_bar(win):
    import ctypes
    try:
        dark = ctypes.c_int(1 if is_dark() else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(win.winId()), 20, ctypes.byref(dark), 4)
    except Exception:
        pass


def style_window(win):
    import ctypes
    try:
        hwnd = int(win.winId())
        dark = ctypes.c_int(1 if is_dark() else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)
        corner = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), 4)
        kind = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(kind), 4)
        _accent_blur(hwnd, STATE["glass"])
    except Exception:
        pass


def _accent_blur(hwnd, on):
    # Blur behind the window that stays on even when the window is not focused
    import ctypes

    class ACCENT(ctypes.Structure):
        _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]

    class DATA(ctypes.Structure):
        _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]

    accent = ACCENT(3 if on else 0, 0, 0, 0)
    data = DATA(19, ctypes.cast(ctypes.byref(accent), ctypes.c_void_p), ctypes.sizeof(accent))
    ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))


with open(os.path.join(core.BASE, "data", "theme.json"), encoding="utf-8") as _f:
    PALETTE = json.load(_f)["cover_palette"]


URGENCY_STOPS = [(0, "#b0102a"), (3, "#e5383b"), (7, "#e8711a"), (10, "#a86a12"), (14, "#2f7d52"), (21, "#2b6cb0"),
                 (30, "#44337a")]


def urgency_color(days):
    stops = URGENCY_STOPS
    d = max(stops[0][0], min(stops[-1][0], days))
    for (d0, c0), (d1, c1) in zip(stops, stops[1:]):
        if d <= d1:
            f = 0 if d1 == d0 else (d - d0) / (d1 - d0)
            a, b = QColor(c0), QColor(c1)
            mix = [round(x + (y - x) * f) for x, y in zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))]
            return "#%02x%02x%02x" % tuple(mix)
    return stops[-1][1]


def hero_colors():
    base = QColor(ACCENT)
    a, b = base.darker(108), base.darker(150 if is_dark() else 135)
    if STATE["glass"]:
        a.setAlphaF(.88)
        b.setAlphaF(.88)
    css = lambda c: f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.2f})"
    return css(a), css(b)


def cover_colors(title):
    h = 7
    for ch in str(title):
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    if h & 0x80000000:
        h -= 1 << 32
    return PALETTE[(h & 0xFFFFFFFF) % len(PALETTE)]


ICONS = {
    "play": '<path d="M8 5.5v13l10.5-6.5z" fill="{c}"/>',
    "history": '<circle cx="12" cy="12" r="8.5" fill="none" stroke="{c}" stroke-width="2"/><path d="M12 7.5V12l3 2" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15" rx="2.5" fill="none" stroke="{c}" stroke-width="2"/><path d="M3.5 10h17M8 3v4M16 3v4" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5" fill="none" stroke="{c}" stroke-width="2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5" fill="none" stroke="{c}" stroke-width="2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5" fill="none" stroke="{c}" stroke-width="2"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5" fill="none" stroke="{c}" stroke-width="2"/>',
    "youtube": '<rect x="3" y="5.5" width="18" height="13" rx="3" fill="none" stroke="{c}" stroke-width="2"/><path d="M10.5 9.5v5l4-2.5z" fill="{c}"/>',
    "folder": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"/>',
    "book": '<path d="M5 4.5h11a2 2 0 0 1 2 2v13H7a2 2 0 0 1-2-2z M5 17.5a2 2 0 0 1 2-2h11" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8" stroke="{c}" stroke-width="2" stroke-linecap="round"/><circle cx="16" cy="7" r="2" fill="none" stroke="{c}" stroke-width="2"/><circle cx="10" cy="17" r="2" fill="none" stroke="{c}" stroke-width="2"/>',
    "help": '<circle cx="12" cy="12" r="9" fill="none" stroke="{c}" stroke-width="2"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="17" r="1" fill="{c}"/>',
    "search": '<circle cx="11" cy="11" r="6.5" fill="none" stroke="{c}" stroke-width="2.2"/><path d="M20 20l-4-4" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2" fill="none" stroke="{c}" stroke-width="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4" fill="none" stroke="{c}" stroke-width="2"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15z" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
}


def icon(name, color=None, size=20):
    color = color or ACCENT
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{ICONS[name].replace("{c}", color)}</svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    renderer.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def app_icon():
    return QIcon(os.path.join(core.ASSETS, "logo.ico"))


def _ui_icons():
    folder = os.path.join(core.BASE, "cache", "ui")
    os.makedirs(folder, exist_ok=True)
    col = C["muted"]
    stroke = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    shapes = {
        "down": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6" {stroke} stroke="{col}" stroke-width="2.6"/></svg>',
        "up": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M6 15l6-6 6 6" {stroke} stroke="{col}" stroke-width="2.6"/></svg>',
        "check": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M6 12.5l4 4 8-9" {stroke} stroke="#ffffff" stroke-width="3"/></svg>',
    }
    out = {}
    for name, svg in shapes.items():
        tag = "w" if name == "check" else col.strip("#")
        path = os.path.join(folder, f"{name}_{tag}.svg")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(svg)
        out[name] = path.replace(os.sep, "/")
    return out


def glass_dialog(dlg):
    # Translucency must be set before the native window exists; the stylesheet picks the color per theme
    dlg.setProperty("glass", True)
    dlg.setAttribute(Qt.WA_TranslucentBackground, True)


def dialog_bg():
    if STATE["glass"]:
        return qcolor("rgba(250,250,252,.72)" if STATE["mode"] == "light" else "rgba(30,30,32,.74)")
    return QColor(PALETTES[STATE["mode"]]["bg"])


def paint_dialog_bg(dlg):
    p = QPainter(dlg)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.fillRect(dlg.rect(), dialog_bg())
    p.end()


def style_calendar(cal):
    """Date-picker calendars: app language, weeks from Monday, theme colours for every day (weekends and the
    day-name row included, which Qt otherwise paints red / on white), and today marked in the accent colour."""
    from PySide6.QtCore import QDate, QLocale
    from PySide6.QtGui import QFont, QTextCharFormat
    from PySide6.QtWidgets import QCalendarWidget
    from remindme.ui.i18n import locale_name
    pal = PALETTES[STATE["mode"]]
    cal.setLocale(QLocale(locale_name()))
    cal.setFirstDayOfWeek(Qt.Monday)
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    cal.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
    cal.setGridVisible(False)
    day = QTextCharFormat()
    day.setForeground(QColor(pal["text"]))
    for d in (Qt.Monday, Qt.Tuesday, Qt.Wednesday, Qt.Thursday, Qt.Friday, Qt.Saturday, Qt.Sunday):
        cal.setWeekdayTextFormat(d, day)
    head = QTextCharFormat()
    head.setForeground(QColor(pal["muted"]))
    head.setBackground(QColor(pal["input"]))
    head.setFontWeight(QFont.DemiBold)
    cal.setHeaderTextFormat(head)
    today = QTextCharFormat()
    today.setForeground(QColor(ACCENT))
    today.setFontWeight(QFont.Bold)
    cal.setDateTextFormat(QDate(), QTextCharFormat())
    cal.setDateTextFormat(QDate.currentDate(), today)
    cal.setMinimumSize(300, 260)


def style_date_pickers(root):
    from PySide6.QtWidgets import QDateTimeEdit
    for w in root.findChildren(QDateTimeEdit):
        if w.calendarPopup() and w.calendarWidget() is not None:
            style_calendar(w.calendarWidget())


def round_popups(app):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QComboBox, QDialog, QMenu, QMessageBox, QStyledItemDelegate

    class Rounder(QObject):
        def eventFilter(self, obj, ev):
            t = ev.type()
            if t == QEvent.Polish and isinstance(obj, QComboBox) and not obj.property("_rm_delegate"):
                obj.setProperty("_rm_delegate", True)
                obj.setItemDelegate(QStyledItemDelegate(obj))
            elif t == QEvent.Show and obj.isWidgetType() and obj.isWindow():
                if isinstance(obj, QMenu) or obj.metaObject().className() in ("QComboBoxPrivateContainer", "QCalendarPopup"):
                    try:
                        import ctypes
                        v = ctypes.c_int(2)
                        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(obj.winId()), 33, ctypes.byref(v), 4)
                    except Exception:
                        pass
                elif obj.property("glass"):
                    style_window(obj)
                elif isinstance(obj, (QDialog, QMessageBox)) or obj.metaObject().className() == "QFileDialog":
                    dark_title_bar(obj)
            return False

    app._rm_rounder = Rounder(app)
    app.installEventFilter(app._rm_rounder)


def style():
    c, a = C, ACCENT
    pal = PALETTES[STATE['mode']]
    fld, fld_h = c['fill'], c['fill2']
    edge = "transparent"
    inp = pal['input']
    split = c['border']
    if STATE["glass"]:
        split = "rgba(0,0,0,.18)" if STATE["mode"] == "light" else "rgba(255,255,255,.16)"
    if STATE["glass"]:
        light = STATE["mode"] == "light"
        fld = "rgba(255,255,255,.30)" if light else "rgba(255,255,255,.08)"
        fld_h = "rgba(255,255,255,.42)" if light else "rgba(255,255,255,.13)"
        inp = "rgba(255,255,255,.50)" if light else "rgba(255,255,255,.12)"
        edge = "rgba(0,0,0,.10)" if light else "rgba(255,255,255,.12)"
    ic = _ui_icons()
    down, up, check = ic["down"], ic["up"], ic["check"]

    solid = ""
    if STATE["glass"]:
        solid = f"""
QDialog {{ background: {pal['bg']}; }}
QDialog[glass="true"] {{ background: transparent; }}
QDialog QStackedWidget {{ background: transparent; }}
QDialog QLineEdit, QDialog QComboBox, QDialog QDateTimeEdit, QDialog QSpinBox, QDialog QDoubleSpinBox,
QDialog QPlainTextEdit, QDialog QTextEdit {{ background: {pal['fill']}; border: 1px solid {pal['line']}; }}
QDialog QLineEdit:hover, QDialog QComboBox:hover, QDialog QDateTimeEdit:hover, QDialog QSpinBox:hover,
QDialog QDoubleSpinBox:hover {{ background: {pal['fill2']}; }}
QDialog QLineEdit:focus, QDialog QComboBox:focus, QDialog QPlainTextEdit:focus, QDialog QTextEdit:focus,
QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus, QDialog QDateTimeEdit:focus {{ border-color: {a}; background: {pal['input']}; }}
QDialog QPushButton#plain {{ background: {pal['fill2']}; }}
QDialog QPushButton#plain:hover {{ background: {pal['hover']}; }}
QDialog #segbox {{ background: {pal['fill2']}; }}
QDialog QPushButton#seg:checked {{ background: {pal['seg_on']}; }}
QDialog QCheckBox::indicator {{ background: {pal['input']}; }}
QDialog QCheckBox::indicator:checked {{ background: {a}; }}
QDialog #card {{ background: {pal['fill']}; }}
QMessageBox QPushButton {{ background: {pal['fill2']}; }}
QMessageBox QPushButton:default {{ background: {a}; color: white; }}
"""
    return solid_wrap(f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI"; color: {c['text']}; }}
QMainWindow {{ background: {'transparent' if STATE['glass'] else c['bg']}; }}
#content {{ background: {'transparent' if STATE['glass'] else c['bg']}; }}
#sidebar {{ background: {c['side']}; border-right: 1px solid {c['line']}; }}
#brand {{ font-size: 16px; font-weight: 700; }}
#search {{ background: {c['fill2']}; border: none; border-radius: 8px; padding: 7px 10px; font-size: 13px; }}
#navsec {{ color: {c['muted']}; font-size: 11px; font-weight: 600; padding: 12px 10px 4px 10px; }}
QPushButton#nav {{ text-align: left; border: none; border-radius: 8px; padding: 7px 10px; font-size: 13.5px; background: transparent; }}
QPushButton#nav:hover {{ background: {c['fill2']}; }}
QPushButton#nav:checked {{ background: {c['hover']}; font-weight: 600; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QStackedWidget {{ background: {c['bg']}; }}
#topbar {{ background: {c['bg']}; }}
#h1 {{ font-size: 30px; font-weight: 700; }}
#h2 {{ font-size: 21px; font-weight: 700; }}
#sub {{ color: {c['muted']}; font-size: 13px; }}
#small {{ color: {c['muted']}; font-size: 12px; }}
#card {{ background: {c['fill']}; border-radius: 14px; }}
#row {{ background: transparent; border-radius: 10px; }}
#row:hover {{ background: {c['fill']}; }}
#rowTitle {{ font-size: 14px; font-weight: 600; }}
QPushButton#primary {{ background: {a}; color: white; border: none; border-radius: 8px; padding: 8px 18px; font-weight: 600; font-size: 13px; }}
QPushButton#primary:hover {{ background: {a}; }}
QPushButton#plain {{ background: {c['fill2']}; border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; font-size: 13px; }}
QPushButton#plain:hover {{ background: {c['hover']}; }}
QPushButton#seg {{ background: transparent; border: none; border-radius: 6px; padding: 6px 14px; font-weight: 600; color: {c['muted']}; }}
QPushButton#seg:checked {{ background: {c['seg_on']}; color: {c['text']}; }}
#segbox {{ background: {c['fill2']}; border-radius: 8px; }}
QPushButton#link {{ background: transparent; border: none; color: {a}; font-weight: 600; font-size: 14px; padding: 4px 0; }}
QPushButton#check {{ padding: 0; }}
QPushButton#flat {{ background: transparent; border: none; border-radius: 7px; font-weight: 600; font-size: 13px; padding: 6px 10px; }}
QPushButton#flat:hover {{ background: {c['fill']}; }}
QPushButton#round {{ background: transparent; border: none; }}
QPushButton#wc, QPushButton#wcClose {{ background: transparent; border: none; border-radius: 0; }}
QPushButton#wc:hover {{ background: {c['fill2']}; }}
QPushButton#wcClose:hover {{ background: #e81123; }}
QPushButton#round:hover {{ background: {c['fill2']}; }}
QPushButton#roundStrong {{ background: {c['strong']}; border: none; }}
QProgressBar {{ background: {c['track']}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {a}; border-radius: 2px; }}
QCheckBox {{ font-size: 13px; }}
QLineEdit, QComboBox, QDateTimeEdit, QDateEdit, QTimeEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
  background: {fld}; border: 1.5px solid {edge}; border-radius: 10px; padding: 7px 12px; font-size: 13px;
  selection-background-color: {a}; selection-color: white; }}
QLineEdit:hover, QComboBox:hover, QDateTimeEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ background: {fld_h}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus {{ border-color: {a}; background: {inp}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QDateTimeEdit:disabled {{ color: {c['muted']}; }}
QComboBox {{ padding-right: 30px; }}
QComboBox::drop-down, QDateTimeEdit::drop-down {{
  subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none; background: transparent; }}
QComboBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ image: url("{up}"); }}
QComboBox QAbstractItemView {{
  background: {pal['input']}; border: none; padding: 6px; outline: 0;
  selection-background-color: {c['fill2']}; selection-color: {c['text']}; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 2px 10px; border-radius: 8px; border: none; }}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{ background: {c['fill2']}; color: {c['text']}; }}
QComboBoxPrivateContainer {{ background: {pal['input']}; border: none; }}
QAbstractSpinBox {{ padding: 7px 26px 7px 12px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
  subcontrol-origin: border; width: 24px; border: none; background: transparent; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin: 3px 3px 0 0; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 3px 3px 0; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {c['hover']}; border-radius: 6px; }}
QAbstractSpinBox::up-arrow {{ image: url("{up}"); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url("{down}"); width: 10px; height: 10px; }}
QDateTimeEdit[calendarPopup="true"] {{ padding-right: 30px; }}
QCalendarWidget {{ background: {pal['input']}; }}
QCalendarWidget QWidget {{ alternate-background-color: {pal['input']}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {pal['input']}; padding: 6px 6px 2px 6px; }}
QCalendarWidget QToolButton {{ background: transparent; border: none; border-radius: 8px; padding: 5px 10px;
  font-weight: 600; font-size: 13px; color: {pal['text']}; }}
QCalendarWidget QToolButton:hover {{ background: {pal['fill2']}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QAbstractItemView {{ background: {pal['input']}; color: {pal['text']}; border: none; outline: 0;
  selection-background-color: {a}; selection-color: white; font-size: 13px; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {pal['muted']}; }}
QCalendarWidget QSpinBox {{ padding: 3px 26px 3px 8px; background: {pal['fill']}; color: {pal['text']}; }}
QCalendarWidget QMenu {{ background: {pal['input']}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 1.5px solid {c['border']}; background: {inp}; }}
QCheckBox::indicator:hover {{ border-color: {a}; }}
QCheckBox::indicator:checked {{ background: {a}; border-color: {a}; image: url("{check}"); }}
QListWidget::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 1.5px solid {c['border']}; background: {inp}; }}
QListWidget::indicator:hover {{ border-color: {a}; }}
QListWidget::indicator:checked {{ background: {a}; border-color: {a}; image: url("{check}"); }}
QRadioButton {{ font-size: 13px; }}
QRadioButton::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 1.5px solid {c['border']}; background: {pal['input']}; }}
QRadioButton::indicator:checked {{ border: 5px solid {a}; background: white; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['track']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {a}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; border: 1px solid {c['border']}; width: 18px; height: 18px; margin: -8px 0; border-radius: 10px; }}
QLineEdit#search {{ background: {fld if STATE['glass'] else c['fill2']}; border: 1px solid {edge}; }}
QDialog {{ background: {pal['bg']}; }}
QDialogButtonBox QPushButton, QMessageBox QPushButton {{ background: {c['fill2']}; border: none; border-radius: 9px;
  padding: 8px 18px; min-width: 72px; font-weight: 600; font-size: 13px; }}
QDialogButtonBox QPushButton:hover, QMessageBox QPushButton:hover {{ background: {c['hover']}; }}
QDialogButtonBox QPushButton:default, QMessageBox QPushButton:default {{ background: {a}; color: white; }}
QMenu {{ background: {pal['input']}; border: none; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 7px; font-size: 13px; }}
QMenu::item:selected {{ background: {c['fill2']}; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 5px 8px; }}
QListWidget {{ background: {inp}; border: 1px solid {c['line']}; border-radius: 10px; padding: 4px; outline: 0; }}
QTreeWidget#folders {{ background: {c['fill']}; border: none; border-radius: 12px; padding: 6px; outline: 0; font-size: 13px;
  show-decoration-selected: 0; selection-background-color: transparent; }}
QTreeWidget#folders::item {{ padding: 5px 4px; border-radius: 7px; }}
QTreeWidget#folders::item:hover {{ background: {c['fill2']}; }}
QTreeWidget#folders::item:selected {{ background: {a}; color: white; }}
QTreeWidget#folders::branch, QTreeWidget#folders::branch:selected, QTreeWidget#folders::branch:hover {{ background: transparent; border: none; }}
QListWidget::item {{ padding: 5px 8px; border-radius: 7px; }}
QListWidget::item:hover {{ background: {c['fill']}; }}
QListWidget::item:selected {{ background: {c['fill2']}; color: {c['text']}; }}
QTableWidget {{ background: {inp}; gridline-color: {c['line']}; }}
QHeaderView::section {{ background: {c['fill']}; border: none; padding: 4px; }}
QSplitter::handle {{ background: {split}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QSplitter::handle:hover, QSplitter::handle:pressed {{ background: {a}; }}
QToolTip {{ background: #1d1d1f; color: white; border: none; padding: 5px 8px; border-radius: 6px; }}
QScrollBar:vertical {{ width: 8px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {c['muted']}; }}
""", solid)


def solid_wrap(base, solid):
    return base + solid


def solid_colors():
    return PALETTES[STATE["mode"]] if STATE["glass"] else C


def solid_css():
    if not STATE["glass"]:
        return ""
    pal, a = PALETTES[STATE["mode"]], ACCENT
    return f"""
QPushButton#plain {{ background: {pal['fill2']}; }}
QPushButton#plain:hover {{ background: {pal['hover']}; }}
#segbox {{ background: {pal['fill2']}; }}
QPushButton#seg {{ color: {pal['muted']}; }}
QPushButton#seg:checked {{ background: {pal['seg_on']}; color: {pal['text']}; }}
QLineEdit, QComboBox, QDateTimeEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{ background: {pal['fill']}; border-color: transparent; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateTimeEdit:focus {{ border-color: {a}; background: {pal['input']}; }}
#card {{ background: {pal['fill']}; }}
QPushButton#flat:hover, QPushButton#round:hover {{ background: {pal['fill2']}; }}
"""
