import json
import time

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSlider, QVBoxLayout, QWidget

from remindme import core
from remindme.ui import theme
from remindme.ui.i18n import duration, pct, t, tn
from remindme.ui.pages.general import where_text
from remindme.ui.widgets import Card, Clickable, Cover, label, progress


class Timer:
    def __init__(self):
        try:
            self.state = json.loads(core.get_setting("timer", "") or "null")
        except ValueError:
            self.state = None

    def persist(self):
        core.set_setting("timer", json.dumps(self.state) if self.state else "")

    def elapsed(self):
        s = self.state
        if not s:
            return 0
        return int(s["elapsed"] + (time.time() - s["start"] if s["running"] else 0))

    def running(self, iid=None):
        return bool(self.state and self.state["running"] and (iid is None or self.state["id"] == iid))

    def start(self, iid):
        if self.state and self.state["id"] == iid:
            if not self.state["running"]:
                self.state.update(running=True, start=time.time())
        else:
            self.state = {"id": iid, "start": time.time(), "elapsed": 0, "running": True}
        self.persist()

    def pause(self):
        if self.state and self.state["running"]:
            self.state["elapsed"] = self.elapsed()
            self.state["running"] = False
            self.persist()

    def clear(self):
        self.state = None
        self.persist()


def fmt_clock(sec):
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def round_btn(icon_name, size, slot, tip, dark=False):
    b = QPushButton()
    b.setIcon(theme.icon(icon_name, theme.C["on_strong"] if dark else theme.TEXT, int(size * .42)))
    b.setFixedSize(size, size)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    b.setStyleSheet(f"QPushButton{{background:{theme.C['strong'] if dark else 'transparent'};border:none;border-radius:{size // 2}px}}"
                    f"QPushButton:hover{{background:{theme.C['muted'] if dark else theme.C['fill2']}}}")
    b.clicked.connect(slot)
    return b


ICON_EXTRA = {
    "pause": '<rect x="6.5" y="5" width="4" height="14" rx="1" fill="{c}"/><rect x="13.5" y="5" width="4" height="14" rx="1" fill="{c}"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="{c}"/>',
    "fwd": '<path d="M4 6v12l8-6zM12 6v12l8-6z" fill="{c}"/>',
    "mini": '<rect x="3" y="4" width="18" height="16" rx="2" fill="none" stroke="{c}" stroke-width="2"/><rect x="12" y="12" width="7" height="6" rx="1" fill="{c}"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11" stroke="{c}" stroke-width="2" stroke-linecap="round"/><circle cx="4.5" cy="6" r="1.4" fill="{c}"/><circle cx="4.5" cy="12" r="1.4" fill="{c}"/><circle cx="4.5" cy="18" r="1.4" fill="{c}"/>',
    "minimize": '<path d="M5 12h14" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "expand": '<rect x="4" y="4" width="16" height="16" rx="2" fill="none" stroke="{c}" stroke-width="2"/>',
    "restore": '<rect x="4" y="8" width="12" height="12" rx="1.5" fill="none" stroke="{c}" stroke-width="2"/><path d="M8 8V5.5A1.5 1.5 0 0 1 9.5 4H18.5A1.5 1.5 0 0 1 20 5.5V14.5A1.5 1.5 0 0 1 18.5 16H16" fill="none" stroke="{c}" stroke-width="2"/>',
    "opacity": '<circle cx="12" cy="12" r="8" fill="none" stroke="{c}" stroke-width="2"/><path d="M12 4a8 8 0 0 1 0 16z" fill="{c}"/>',
}
theme.ICONS.update(ICON_EXTRA)


class PlayerBar(QFrame):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName("player")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.setFixedHeight(76)
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(18, 10, 18, 10)
        self.clock = None
        QTimer(self, timeout=self.tick, interval=1000).start()

    def refresh(self):
        self.setStyleSheet(f"#player{{background:{theme.C['player']};border-top:1px solid {theme.C['line']}}}")
        while self.h.count():
            w = self.h.takeAt(0)
            if w.widget():
                w.widget().deleteLater()
            elif w.layout():
                QWidget().setLayout(w.layout())
        w = self.window
        it = w.player_item()
        left = QHBoxLayout()
        if it:
            c = Clickable("tile")
            c.clicked.connect(lambda i=it["id"]: w.open_detail(i))
            cl = QHBoxLayout(c)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.addWidget(Cover(it, 50, 8))
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(it["title"], "rowTitle"))
            s = label(where_text(it), "small")
            s.setMaximumWidth(320)
            col.addWidget(s)
            cl.addLayout(col)
            left.addWidget(c)
        else:
            left.addWidget(label(t("Add a course to get started"), "small"))
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(400)
        self.h.addWidget(lw)
        self.h.addStretch(1)
        mine = bool(it and w.timer.state and w.timer.state["id"] == it["id"])
        self.h.addWidget(round_btn("stop", 32, w.timer_stop, t("End session")) if mine else QWidget())
        if it:
            run = mine and w.timer.running()
            self.h.addWidget(round_btn("pause" if run else "play", 42, (w.timer_pause if run else (lambda: w.timer_start(it["id"]))),
                                       t("Start / pause the timer"), dark=True))
            self.h.addWidget(round_btn("fwd", 32, lambda: w.resume(it), t("Continue where you left off")))
        self.clock = label(fmt_clock(w.timer.elapsed()) if mine else "0:00", "small")
        self.clock.setFixedWidth(60)
        self.clock.setAlignment(Qt.AlignCenter)
        if mine and w.timer.running():
            self.clock.setStyleSheet(f"color:{theme.ACCENT};font-weight:600")
        self.h.addWidget(self.clock)
        self.h.addStretch(1)
        rw = QWidget()
        rw.setFixedWidth(400)
        self.h.addWidget(rw)

    def tick(self):
        st = self.window.timer.state
        if self.clock is not None and st and st["running"]:
            self.clock.setText(fmt_clock(self.window.timer.elapsed()))


theme.ICONS.update({
    "prev": '<path d="M20 6v12l-8-6zM12 6v12l-8-6z" fill="{c}"/>',
    "music": '<path d="M9 18V6l11-2v12" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"/><circle cx="6.5" cy="18" r="2.5" fill="{c}"/><circle cx="17.5" cy="16" r="2.5" fill="{c}"/>',
    "study": '<rect x="4" y="4" width="16" height="16" rx="3" fill="none" stroke="{c}" stroke-width="2"/><path d="M8 16V12M12 16V8M16 16v-6" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
})


class Art(QWidget):

    def __init__(self, size, data=None):
        super().__init__()
        self.setFixedSize(size, size)
        self.pm = None
        if data:
            pm = QPixmap()
            if pm.loadFromData(data):
                self.pm = pm

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.setClipPath(path)
        if self.pm and not self.pm.isNull():
            img = self.pm.scaled(self.size() * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            img.setDevicePixelRatio(2)
            p.drawPixmap(int((self.width() - img.width() / 2) / 2), int((self.height() - img.height() / 2) / 2), img)
        else:
            p.fillRect(r, QColor(theme.ACCENT))
            s = int(self.width() * .5)
            p.drawPixmap(int(self.width() * .25), int(self.width() * .25), theme.icon("music", "#ffffff", s).pixmap(s, s))


class MiniWindow(QWidget):
    SIZES = {"study": (360, 440), "music": (360, 118)}

    def __init__(self, window):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window | Qt.WindowMinimizeButtonHint)
        from remindme.services import media
        self.media = media
        media.start()
        self.window = window
        self.kind = "study"
        self.opbar = False
        self.music_key = None
        self.clock = None
        self.mrows = []
        self.setWindowTitle(core.APP_TITLE + " Mini")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowIcon(theme.app_icon())
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(4, 4, 4, 4)
        self.v.setSpacing(0)
        self.top = QWidget()
        self.top.setFixedHeight(34)
        self.top.setObjectName("minitop")
        # A fully transparent pixel lets the click fall through to the window behind, so the whole bar gets a
        # barely visible fill and can be grabbed anywhere to move the window.
        self.top.setAttribute(Qt.WA_StyledBackground, True)
        self.top.setStyleSheet("#minitop{background:rgba(128,128,128,0.02);border-radius:8px}")
        self.top.installEventFilter(self)
        self.v.addWidget(self.top)
        self.holder = QVBoxLayout()
        self.v.addLayout(self.holder, 1)
        self.body = None
        op = float(core.get_setting("mini_opacity", "1") or 1)
        self.setWindowOpacity(max(.3, min(1, op)))
        QTimer(self, timeout=self.tick, interval=1000).start()


    def paintEvent(self, _):
        # the current theme's background: solid for light/dark, see-through over the blur for glass
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(theme.C["side"]))
        p.drawRoundedRect(self.rect(), 8, 8)

    def place(self):
        from PySide6.QtGui import QGuiApplication
        w, h = self.SIZES[self.kind]
        self.setFixedSize(w, h + (30 if self.opbar else 0))
        area = QGuiApplication.primaryScreen().availableGeometry()
        try:
            pos = json.loads(core.get_setting(f"mini_pos_{self.kind}", "") or "null")
        except ValueError:
            pos = None
        if pos and area.adjusted(-w + 60, 0, -60, -40).contains(QPoint(*pos)):
            self.move(*pos)
        else:
            self.move(area.right() - w - 24, area.bottom() - h - 24)

    def show_kind(self, kind):
        kind = "music" if kind == "music" else "study"
        if self.isVisible():
            self.save_pos()
        changed = kind != self.kind or not self.isVisible()
        self.kind = kind
        core.set_setting("mini_kind", kind)
        if changed:
            self.place()
        self.refresh()
        if self.isMinimized():
            self.showNormal()
        self.show()
        theme.style_window(self)
        self.raise_()
        self.activateWindow()
        from remindme.ui import anim
        QTimer.singleShot(1500, anim.refresh_taskbar_button)

    def animated_minimize(self):
        from remindme.ui import anim
        anim.minimize_to_taskbar(self)

    def nativeEvent(self, event_type, message):
        from remindme.ui import frame
        if frame.is_minimize_command(message) and self.isVisible() and not self.isMinimized():
            QTimer.singleShot(0, self.animated_minimize)
            return True, 0
        return super().nativeEvent(event_type, message)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            from remindme.ui import anim
            if self.isMinimized():
                anim.minimized(self)
            elif e.oldState() & Qt.WindowMinimized:
                anim.restored(self)

    def switch_kind(self):
        self.show_kind("study" if self.kind == "music" else "music")


    def build_top(self):
        old = self.top.layout()
        if old:
            QWidget().setLayout(old)
        h = QHBoxLayout(self.top)
        h.setContentsMargins(10, 0, 0, 0)
        h.setSpacing(0)
        h.addStretch(1)
        if self.kind == "music":
            switch = ("study", t("Study mini: course and apps"))
        else:
            switch = ("music", t("Music mini: now playing"))
        for ic, slot, tip in ((switch[0], self.switch_kind, switch[1]), ("opacity", self.toggle_op, t("Transparency")),
                              ("minimize", self.animated_minimize, t("Minimize")),
                              ("expand", self.window.show_window, t("Open main window")), ("close", self.close, t("Close"))):
            b = QPushButton()
            b.setIcon(theme.icon(ic, theme.TEXT, 13 if ic in ("music", "study") else 12))
            b.setFixedSize(32, 32)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            hover = "#e81123" if ic == "close" else theme.C["fill2"]
            b.setStyleSheet(f"QPushButton{{background:transparent;border:none;border-radius:6px}}"
                            f"QPushButton:hover{{background:{hover}}}")
            b.clicked.connect(slot)
            h.addWidget(b)


    def refresh(self):
        if not self.window:
            return
        self.setStyleSheet(f"MiniWindow{{background:{theme.C['side']}}}")
        self.build_top()
        if self.body is not None:
            self.holder.removeWidget(self.body)
            self.body.deleteLater()
        self.body = QWidget()
        self.holder.addWidget(self.body)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(12, 2, 12, 10)
        v.setSpacing(6)
        self.clock = None
        self.mrows = []
        if self.opbar:
            r = QHBoxLayout()
            r.addWidget(label(t("Transparency"), "small"))
            s = QSlider(Qt.Horizontal)
            s.setRange(30, 100)
            s.setValue(int(self.windowOpacity() * 100))
            s.valueChanged.connect(self.set_opacity)
            r.addWidget(s, 1)
            v.addLayout(r)
        if self.kind == "music":
            self.fill_music(v)
        else:
            self.fill_study(v)

    def fill_study(self, v):
        w = self.window
        it = w.player_item()
        card = Card()
        cv = QVBoxLayout(card)
        cv.setContentsMargins(10, 10, 10, 10)
        cv.setSpacing(6)
        if not it:
            cv.addWidget(label(t("No courses yet"), "rowTitle"))
            cv.addWidget(label(t("Add a course from the full window."), "small", wrap=True))
        else:
            mine = bool(w.timer.state and w.timer.state["id"] == it["id"])
            run = mine and w.timer.running()
            row = QHBoxLayout()
            row.setSpacing(10)
            c = Clickable("tile")
            c.setToolTip(t("Open course"))
            c.clicked.connect(lambda: (w.show_window(), w.open_detail(it["id"])))
            cl = QHBoxLayout(c)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.addWidget(Cover(it, 62, 10))
            row.addWidget(c)
            col = QVBoxLayout()
            col.setSpacing(1)
            k = label(t("WHERE YOU LEFT OFF"), "small")
            k.setStyleSheet(f"color:{theme.ACCENT};font-size:10px;font-weight:700")
            col.addWidget(k)
            tl = label(it["title"])
            tl.setStyleSheet("font-size:14px;font-weight:700")
            tl.setToolTip(it["title"])
            col.addWidget(tl)
            wt = where_text(it)
            s = label(wt, "small")
            s.setToolTip(wt)
            col.addWidget(s)
            row.addLayout(col, 1)
            cv.addLayout(row)
            if it["total"]:
                pr = QHBoxLayout()
                pr.addWidget(progress(it["pct"]), 1)
                pr.addWidget(label(pct(it["pct"]), "small"))
                cv.addLayout(pr)
            ctl = QHBoxLayout()
            ctl.setSpacing(6)
            self.clock = label(fmt_clock(w.timer.elapsed()) if mine else "0:00", "small")
            if run:
                self.clock.setStyleSheet(f"color:{theme.ACCENT};font-weight:600")
            ctl.addWidget(self.clock)
            ctl.addStretch(1)
            if mine:
                ctl.addWidget(round_btn("stop", 28, w.timer_stop, t("End session")))
            ctl.addWidget(round_btn("pause" if run else "play", 36,
                                    (w.timer_pause if run else (lambda: w.timer_start(it["id"]))),
                                    t("Start / pause the timer"), dark=True))
            ctl.addWidget(round_btn("fwd", 28, lambda: w.resume(it), t("Continue where you left off")))
            cv.addLayout(ctl)
            exam = sorted((i for i in w.items if i["days_left"] and i["days_left"] > 0), key=lambda i: i["days_left"])
            if exam:
                e = exam[0]
                d = int(-(-e["days_left"] // 1))
                el = label(f"{e['deadline_label'] or t('Exam')}: {e['title']} · {tn(d, '{n} day', '{n} days')}", "small")
                el.setToolTip(el.text())
                cv.addWidget(el)
        v.addWidget(card)

        try:
            apps = core.activity()["apps"]
        except Exception:
            apps = []
        head = QHBoxLayout()
        head.addWidget(label(t("Most used apps today"), "rowTitle"), 1)
        if apps:
            head.addWidget(label(duration(sum(sec for _n, sec in apps)), "small"))
        v.addSpacing(2)
        v.addLayout(head)
        if not apps:
            v.addWidget(label(t("Nothing recorded today yet."), "small"))
        else:
            v.addWidget(MiniBars(apps, lambda *_a: (w.show_window(), w.go("history"))))
        v.addStretch(1)

    EXTRA_ROW = 58

    def fit_height(self):
        w, h = self.SIZES[self.kind]
        if self.kind == "music":
            n = len(self.media.NOW.get("players") or [])
            h += max(0, n - 1) * self.EXTRA_ROW
        h += 30 if self.opbar else 0
        if self.size() != QSize(w, h):
            bottom = self.y() + self.height()
            self.setFixedSize(w, h)
            if self.isVisible():
                self.move(self.x(), max(0, bottom - h))

    def fill_music(self, v):
        m = self.media
        self.mrows = []
        if not m.available():
            v.addWidget(label(t("Music info is not available on this computer."), "small", wrap=True))
            v.addStretch(1)
            return
        now = dict(m.NOW)
        players = list(now.get("players") or [])
        self.music_key = self.key_of(now)
        self.fit_height()
        if not players:
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(Art(56))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(t("Nothing is playing") if now.get("ok") else t("Looking for music…"), "rowTitle"))
            col.addWidget(label(t("Play music in any app and it shows up here."), "small"))
            row.addLayout(col, 1)
            v.addLayout(row)
            v.addStretch(1)
            return
        for i, pl in enumerate(players):
            first = i == 0
            if not first:
                line = QFrame()
                line.setFixedHeight(1)
                line.setStyleSheet(f"background:{theme.C['line']}")
                v.addWidget(line)
            row = QHBoxLayout()
            row.setSpacing(10 if first else 8)
            row.addWidget(Art(56 if first else 40, pl.get("thumb")))
            col = QVBoxLayout()
            col.setSpacing(0)
            tl = label(pl.get("title", ""))
            tl.setStyleSheet(f"font-size:{13 if first else 12}px;font-weight:700")
            tl.setToolTip(pl.get("title", ""))
            col.addWidget(tl)
            sub = " · ".join(x for x in (pl.get("artist"), pl.get("app")) if x)
            sl = label(sub, "small")
            sl.setToolTip(sub)
            col.addWidget(sl)
            bar = timel = None
            if first:
                col.addSpacing(5)
                bar = progress(0)
                bar.setFixedHeight(4)
                col.addWidget(bar)
                timel = label("", "small")
                timel.setStyleSheet("font-size:10px")
                col.addWidget(timel)
            row.addLayout(col, 1)
            small = 0 if first else 4
            pid = pl["id"]
            row.addWidget(self.mbtn(pid, "prev", 28 - small, "prev", t("Previous"), pl.get("can_prev", True)))
            row.addWidget(self.mbtn(pid, "pause" if pl.get("playing") else "play", 36 - small * 2, "toggle", t("Play / pause"),
                                    True, dark=True))
            row.addWidget(self.mbtn(pid, "fwd", 28 - small, "next", t("Next"), pl.get("can_next", True)))
            if not first:
                x = QPushButton()
                x.setIcon(theme.icon("close", theme.MUTED, 9))
                x.setFixedSize(20, 20)
                x.setCursor(Qt.PointingHandCursor)
                x.setToolTip(t("Remove from the list"))
                x.setStyleSheet(f"QPushButton{{background:transparent;border:none;border-radius:10px}}"
                                f"QPushButton:hover{{background:{theme.C['fill2']}}}")
                x.clicked.connect(lambda _=False, p_=pid: self.dismiss(p_))
                row.addWidget(x, 0, Qt.AlignTop)
            v.addLayout(row)
            self.mrows.append((pid, bar, timel))
        v.addStretch(1)
        self.update_music_time(now)

    def dismiss(self, pid):
        self.media.dismiss(pid)
        self.refresh()

    @staticmethod
    def key_of(now):
        return tuple((p["id"], p["key"], p["playing"], bool(p.get("thumb"))) for p in (now.get("players") or [])), now.get("ok")

    def mbtn(self, pid, icon, size, cmd, tip, enabled, dark=False):
        b = round_btn(icon, size, lambda: (self.media.command(pid, cmd), QTimer.singleShot(600, self.refresh)), tip, dark=dark)
        b.setEnabled(bool(enabled))
        return b

    def update_music_time(self, now):
        players = {p["id"]: p for p in (now.get("players") or [])}
        for pid, bar, timel in getattr(self, "mrows", []):
            pl = players.get(pid)
            if bar is None or not pl:
                continue
            pos, dur = pl.get("position", 0), pl.get("duration", 0)
            if pl.get("playing"):
                pos = min(dur or pos, pos + max(0, time.time() - pl.get("ts", time.time())))
            try:
                bar.setValue(int(pos / dur * 100) if dur else 0)
                timel.setText(f"{fmt_clock(int(pos))} / {fmt_clock(int(dur))}" if dur else "")
            except RuntimeError:
                pass


    def tick(self):
        if not self.isVisible():
            return
        if self.kind == "music":
            now = dict(self.media.NOW)
            if self.key_of(now) != self.music_key:
                self.refresh()
            else:
                self.update_music_time(now)
            return
        st = self.window.timer.state
        if self.clock is not None and st and st["running"]:
            try:
                self.clock.setText(fmt_clock(self.window.timer.elapsed()))
            except RuntimeError:
                pass

    def toggle_op(self):
        self.opbar = not self.opbar
        self.fit_height()
        self.refresh()

    def set_opacity(self, v):
        self.setWindowOpacity(v / 100)
        core.set_setting("mini_opacity", v / 100)


    def eventFilter(self, obj, ev):
        if obj is self.top and ev.type() == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()
            return True
        return super().eventFilter(obj, ev)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def save_pos(self):
        if self.isVisible():
            core.set_setting(f"mini_pos_{self.kind}", json.dumps([self.x(), self.y()]))

    def moveEvent(self, e):
        super().moveEvent(e)
        if not hasattr(self, "_mt"):
            self._mt = QTimer(self, singleShot=True, interval=300, timeout=self.save_pos)
        self._mt.start()

    def closeEvent(self, e):
        self.save_pos()
        if not self.isVisible():
            e.accept()
            return
        # Qt ignores close() called from inside closeEvent, so the window is hidden once the letter is on its way
        e.ignore()
        from remindme.ui import anim
        anim.close_to_taskbar(self, self.hide, getattr(self.window, "tray", None))


def MiniBars(apps, on_click):
    from remindme.ui.pages.details import AppBars

    class _MiniBars(AppBars):
        ROW, BAR, NAME_W, MAX_ROWS = 24, 9, 92, 6
    return _MiniBars(apps, on_click)
