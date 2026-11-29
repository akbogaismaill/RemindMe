import math
import sys
import time

from PySide6.QtCore import QDateTime, QLocale, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QPainter, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from remindme import core
from remindme.services import lock_screen
from remindme.ui.i18n import locale_name, t

INK = (29, 29, 31)
ACC = (0, 113, 227)
BG = QColor("#f5f5f7")
DARK = False
# the lock screen follows the app theme: light themes get the light animation, dark themes the dark one
PALETTES = {False: ((29, 29, 31), (0, 113, 227), "#f5f5f7"),
            True: ((228, 230, 238), (77, 163, 255), "#0d0f14")}


def set_palette(dark):
    global INK, ACC, BG, DARK
    INK, ACC, bg = PALETTES[bool(dark)]
    BG = QColor(bg)
    DARK = bool(dark)
WAVE = .08
NET_END = 1.5 / WAVE + 1
D0 = NET_END - .5
CYC = D0 + 18.5
BASES = "ATGC"
PAIR = {"A": "T", "T": "A", "G": "C", "C": "G"}


def rgba(c, a):
    return QColor(c[0], c[1], c[2], int(max(0, min(1, a)) * 255))


def clamp(v, a, b):
    return max(a, min(b, v))


def ease(x):
    return 0 if x <= 0 else 1 if x >= 1 else x * x * (3 - 2 * x)


def hsh(n):
    x = math.sin(n * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)


def base_of(h, i):
    return BASES[int(hsh(h * 97 + i * 13) * 4) % 4]


class Scene:
    def __init__(self, w, h, px, py, pw, ph):
        self.W, self.H, self.PX, self.PY, self.PW, self.PH = w, h, px, py, pw, ph
        self.S = min(pw, ph)
        self.build_net()

    def build_net(self):
        sp = max(115, self.S * .15)
        cols, rows = math.ceil(self.W / sp) + 1, math.ceil(self.H / sp) + 1
        self.nodes = []
        for r in range(rows):
            for c in range(cols):
                i = len(self.nodes)
                x = c * sp + (hsh(i * 3.1) - .5) * sp * .8 + (r % 2) * sp * .5
                y = r * sp + (hsh(i * 7.3) - .5) * sp * .8
                self.nodes.append((x, y, i, 2.2 + hsh(i * 5.7) * 2.6))
        self.edges = []
        for a in self.nodes:
            for b in self.nodes:
                if b[2] <= a[2]:
                    continue
                d = math.hypot(a[0] - b[0], a[1] - b[1])
                if d < sp * 1.45 and hsh(a[2] * 13 + b[2] * 7) < .62:
                    self.edges.append((a, b, hsh(a[2] + b[2] * 3)))
        self.diag = math.hypot(self.W, self.H)

    def corner(self, p):
        return math.hypot(p[0], p[1]) / self.diag

    def draw_net(self, g, c):
        if c > NET_END:
            return
        wave = c * WAVE
        erase = max(0, (c - .5 / WAVE) * WAVE)

        def vis(d):
            return clamp((wave - d) * 7, 0, 1) * (1 - clamp((erase - d) * 7, 0, 1))

        for a, b, w in self.edges:
            p, q = (a, b) if self.corner(a) <= self.corner(b) else (b, a)
            gr = ease(clamp((wave - self.corner(p)) * 4, 0, 1))
            hr = ease(clamp((erase - self.corner(p)) * 4, 0, 1))
            if gr <= hr:
                continue
            g.setPen(QPen(rgba(INK, .2 + .25 * w), .9 + w * .9))
            g.drawLine(QPointF(p[0] + (q[0] - p[0]) * hr, p[1] + (q[1] - p[1]) * hr),
                       QPointF(p[0] + (q[0] - p[0]) * gr, p[1] + (q[1] - p[1]) * gr))
        g.setPen(Qt.NoPen)
        for i in range(0, len(self.edges), 3):
            a, b, w = self.edges[i]
            if min(vis(self.corner(a)), vis(self.corner(b))) < .9:
                continue
            spd = .35 + w * .6
            ph = (c * spd + hsh(i) * 7) % 3
            if ph > 1:
                continue
            g.setBrush(rgba(ACC, .75 * math.sin(ph * math.pi)))
            g.drawEllipse(QPointF(a[0] + (b[0] - a[0]) * ph, a[1] + (b[1] - a[1]) * ph), 2.2, 2.2)
        for x, y, i, r0 in self.nodes:
            d = self.corner((x, y))
            gi, go = clamp((wave - d) * 7, 0, 1), clamp((erase - d) * 7, 0, 1)
            if gi <= 0 or go >= 1:
                continue
            pop = 1 + .6 * math.sin(gi * math.pi) if gi < 1 else 1
            r = r0 * ease(gi) * pop * (1 - ease(go))
            g.setBrush(BG)
            g.setPen(QPen(rgba(INK, .85 * (1 - go)), 1.6))
            g.drawEllipse(QPointF(x, y), r, r)
            act = .5 + .5 * math.sin(c * 2.1 + i * 1.7)
            if gi >= 1 and act > .75:
                g.setPen(Qt.NoPen)
                g.setBrush(rgba(ACC, (act - .75) * 3 * (1 - go)))
                g.drawEllipse(QPointF(x, y), r * .6, r * .6)

    def helix_geom(self, tt):
        a = max(46, self.S * .07)
        length = self.W + 40
        return {"y0": self.PY + self.PH * .6, "A": a, "x0": -20, "len": length, "turns": length / (a * 5.4), "spin": tt * .8}

    def draw_helix(self, g, geo, reveal, alpha, glow_x, glow):
        y0, A, x0, length, turns, spin = geo["y0"], geo["A"], geo["x0"], geo["len"], geo["turns"], geo["spin"]
        n, pairs = 360, round(turns * 10)
        cxp = (self.PX + self.PW / 2 - x0) / length
        lim = reveal * max(cxp, 1 - cxp)

        def P(k, side):
            a = k * turns * math.pi * 2 + spin + side * math.pi
            return x0 + k * length, y0 + math.sin(a) * A, math.cos(a)

        f = QFont("Segoe UI")
        f.setPixelSize(10)
        f.setWeight(QFont.DemiBold)
        g.setFont(f)
        for front in (False, True):
            for i in range(pairs + 1):
                k = i / pairs
                if abs(k - cxp) > lim:
                    continue
                a, b = P(k, 0), P(k, 1)
                my = (a[1] + b[1]) / 2
                lit = glow if glow > 0 and abs(a[0] - glow_x) < length / pairs * .6 else 0
                ba = base_of(0, i)
                for p, ch in ((a, ba), (b, PAIR[ba])):
                    if (p[2] > 0) != front:
                        continue
                    d = (p[2] + 1) / 2
                    col = rgba(ACC, .4 + .6 * lit) if lit else rgba(INK, (.14 + .32 * d) * alpha)
                    g.setPen(QPen(col, .8 + .8 * d + lit * 1.6))
                    g.drawLine(QPointF(p[0], p[1]), QPointF(a[0], my))
                    if p[2] > .35:
                        g.setPen(rgba(ACC, .95) if lit else rgba(INK, (p[2] - .35) * .95 * alpha))
                        ty = p[1] + (-11 if p[1] < my else 11)
                        g.drawText(QRectF(p[0] - 8, ty - 8, 16, 16), Qt.AlignCenter, ch)
            for side in (0, 1):
                prev = None
                for i in range(n + 1):
                    k = i / n
                    if abs(k - cxp) > lim:
                        prev = None
                        continue
                    q = P(k, side)
                    if prev is not None and (prev[2] > 0) == front:
                        d = (prev[2] + 1) / 2
                        g.setPen(QPen(rgba(INK, (.2 + .65 * d) * alpha), 1 + 2.2 * d, Qt.SolidLine, Qt.RoundCap))
                        g.drawLine(QPointF(prev[0], prev[1]), QPointF(q[0], q[1]))
                    prev = q

    def draw_trna(self, g, x, y, rot, sc, alpha, code, glow):
        g.save()
        g.translate(x, y)
        g.rotate(math.degrees(rot))
        g.scale(sc, sc)
        g.setOpacity(alpha)
        pen = QPen(rgba(INK, .8), 1.5 / sc)

        def stem(x1, y1, x2, y2, n):
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy)
            nx, ny = -dy / ln * 4, dx / ln * 4
            g.setPen(pen)
            g.drawLine(QPointF(x1 + nx, y1 + ny), QPointF(x2 + nx, y2 + ny))
            g.drawLine(QPointF(x1 - nx, y1 - ny), QPointF(x2 - nx, y2 - ny))
            for k in range(1, n):
                u = k / n
                px, py = x1 + dx * u, y1 + dy * u
                g.drawLine(QPointF(px + nx, py + ny), QPointF(px - nx, py - ny))

        def loop(x0, y0, r):
            g.setPen(pen)
            g.setBrush(BG)
            g.drawEllipse(QPointF(x0, y0), r, r)

        stem(0, -50, 0, -14, 5)
        g.drawLine(QPointF(4, -50), QPointF(9, -60))
        g.setPen(Qt.NoPen)
        g.setBrush(rgba(ACC, .9))
        g.drawEllipse(QPointF(11, -64), 5, 5)
        stem(-5, -10, -24, -10, 3)
        loop(-33, -10, 9)
        stem(5, -10, 24, -10, 3)
        loop(33, -10, 9)
        stem(0, -6, 0, 18, 3)
        loop(0, 29, 11)
        f = QFont("Segoe UI")
        f.setPixelSize(9)
        f.setBold(True)
        g.setFont(f)
        g.setPen(rgba(ACC, .95) if glow else rgba(INK, .85))
        g.translate(0, 46)
        g.rotate(-math.degrees(rot))
        g.drawText(QRectF(-20, -8, 40, 16), Qt.AlignCenter, code)
        g.restore()

    def trnas(self, g, c, tt, geo, alpha, draw, st):
        if c < D0 + 3 or c > D0 + 16.5:
            return
        sc = max(1.3, self.S / 620)
        avoid = 230 * sc / 1.3
        mid = self.PX + self.PW / 2
        for j in range(5):
            per = 7
            lt = (c - D0 - 3 + j * 1.45) % per
            cyc = math.floor((c - D0 - 3 + j * 1.45) / per) + j * 11
            side = -1 if hsh(cyc * 5.1) < .5 else 1
            tx = self.PX + self.PW * (.06 + hsh(cyc * 3.3) * .88)
            if abs(tx - mid) < avoid:
                tx = mid + (1 if tx - mid >= 0 else -1) * avoid
            ty = geo["y0"] + side * (geo["A"] + 62 * sc)
            sx, sy = tx + (hsh(cyc * 1.7) - .5) * self.PW * .3, geo["y0"] + side * self.PH * .55
            glow = 0
            if lt < 2.2:
                e = ease(lt / 2.2)
                x, y, a = sx + (tx - sx) * e, sy + (ty - sy) * e, e
            elif lt < 4:
                x, y, a = tx, ty + math.sin(tt * 3) * 2, 1
                glow = math.sin(min(1, (lt - 2.2) / 1.8) * math.pi)
            else:
                e = ease((lt - 4) / 2.6)
                x, y, a = tx + (hsh(cyc) - .5) * e * 120, ty + side * e * self.PH * .35, 1 - e
            if a <= .01:
                continue
            code = base_of(1, cyc) + base_of(1, cyc + 1) + base_of(1, cyc + 2)
            if draw:
                self.draw_trna(g, x, y, 0 if side < 0 else math.pi, sc, a * alpha, code, glow > .2)
            elif glow > st["glow"]:
                st.update(glow=glow, x=tx)

    def draw_dna(self, g, c, tt):
        if c < D0:
            return
        reveal = ease((c - D0) / 3)
        alpha = 1 - ease((c - D0 - 16.5) / 2) if c > D0 + 16.5 else 1
        geo = self.helix_geom(tt)
        st = {"glow": 0, "x": 0}
        self.trnas(g, c, tt, geo, alpha, False, st)
        self.draw_helix(g, geo, reveal, alpha, st["x"], st["glow"])
        self.trnas(g, c, tt, geo, alpha, True, st)

    def clear_zone(self, g):
        zx, zy = self.PX + self.PW / 2, self.PY + self.PH * .21
        r = max(self.PW * .15, 220)
        grad = QRadialGradient(QPointF(0, 0), r, QPointF(0, 0))
        grad.setColorAt(0, QColor(0, 0, 0, 235))
        grad.setColorAt(.15, QColor(0, 0, 0, 235))
        grad.setColorAt(.5, QColor(0, 0, 0, 153))
        grad.setColorAt(1, QColor(0, 0, 0, 0))
        g.save()
        g.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        g.translate(zx, zy)
        g.scale(1, .75)
        g.setPen(Qt.NoPen)
        g.setBrush(QBrush(grad))
        g.drawEllipse(QPointF(0, 0), r, r)
        g.restore()


class LockSurface(QWidget):
    def __init__(self, screen, primary, app_state):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.state = app_state
        self.primary = primary
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setCursor(Qt.ArrowCursor)
        geo = screen.geometry()
        self.setGeometry(geo)
        self.scene = Scene(geo.width(), geo.height(), 0, 0, geo.width(), geo.height())
        self.t0 = time.monotonic()
        self.photo = None
        bg = core.lock_bg_file()
        if bg:
            pm = QPixmap(bg)
            if not pm.isNull():
                self.photo = pm
        if primary:
            self.build_form()

    def build_form(self):
        light = self.photo is None and not DARK
        fg = "#1d1d1f" if light else "white"
        self.clock = QLabel(self)
        self.clock.setStyleSheet(f"color:{fg};font-family:'Segoe UI Light','Segoe UI';font-size:96px;font-weight:300;background:transparent")
        self.date = QLabel(self)
        self.date.setStyleSheet(f"color:{'#6e6e73' if light else ('#a1a1aa' if self.photo is None else 'rgba(255,255,255,.85)')};"
                                "font-size:20px;background:transparent")
        self.form = QWidget(self)
        h = QHBoxLayout(self.form)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(t("Password"))
        self.pw.setAlignment(Qt.AlignCenter)
        self.pw.setFixedSize(270, 46)
        if DARK and self.photo is None:
            self.pw.setStyleSheet("QLineEdit{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.22);border-radius:23px;"
                                  "padding:0 48px 0 20px;font-size:16px;color:white}")
        else:
            self.pw.setStyleSheet("QLineEdit{background:rgba(255,255,255,.92);border:1px solid rgba(0,0,0,.12);border-radius:23px;"
                                  "padding:0 48px 0 20px;font-size:16px;color:#1d1d1f}")
        self.pw.returnPressed.connect(self.submit)
        h.addWidget(self.pw)
        self.go = QPushButton("→", self.form)
        self.go.setFixedSize(36, 36)
        self.go.setCursor(Qt.PointingHandCursor)
        if DARK and self.photo is None:
            self.go.setStyleSheet("QPushButton{background:white;color:#0d0f14;border:none;border-radius:18px;font-size:17px;font-weight:700}")
        else:
            self.go.setStyleSheet("QPushButton{background:#1d1d1f;color:white;border:none;border-radius:18px;font-size:17px;font-weight:700}")
        self.go.clicked.connect(self.submit)
        self.form.setFixedSize(270, 46)
        self.msg = QLabel(self)
        self.msg.setAlignment(Qt.AlignCenter)
        self.msg.setStyleSheet(f"color:{'#d70015' if light else '#ffd1d6'};font-size:13px;font-weight:600;background:transparent")
        self.place()
        self.tick_clock()
        QTimer(self, timeout=self.tick_clock, interval=1000).start()

    def place(self):
        w, h = self.width(), self.height()
        self.clock.adjustSize()
        self.clock.move((w - self.clock.width()) // 2, int(h * .2 - self.clock.height() / 2))
        self.date.adjustSize()
        self.date.move((w - self.date.width()) // 2, self.clock.y() + self.clock.height() - 4)
        self.form.move((w - 270) // 2, int(h * .6 - 23))
        self.go.move(270 - 41, 5)
        self.msg.setFixedWidth(w)
        self.msg.move(0, self.form.y() + 58)

    def tick_clock(self):
        loc = QLocale(locale_name())
        now = QDateTime.currentDateTime()
        self.clock.setText(loc.toString(now.time(), "HH:mm" if locale_name() == "tr_TR" else "h:mm AP"))
        self.date.setText(loc.toString(now.date(), "dddd, d MMMM" if locale_name() != "tr_TR" else "d MMMM dddd"))
        self.place()

    def submit(self):
        if not self.pw.text():
            return
        if lock_screen.check(self.pw.text(), core.get_setting("lock_hash", "")):
            self.pw.setEnabled(False)
            QApplication.exit(0)
            return
        self.pw.clear()
        self.shake()
        self.msg.setText(t("Wrong password"))

    def shake(self):
        x0 = (self.width() - 270) // 2
        steps = [10, -10, 7, -7, 4, -4, 0]
        for i, dx in enumerate(steps):
            QTimer.singleShot(40 * i, lambda d=dx: self.form.move(x0 + d, self.form.y()))

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        if self.photo:
            pm = self.photo.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            g.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
            g.fillRect(self.rect(), QColor(0, 0, 0, 60))
            return
        g.fillRect(self.rect(), BG)
        dpr = self.devicePixelRatioF()
        layer = QImage(int(self.width() * dpr), int(self.height() * dpr), QImage.Format_ARGB32_Premultiplied)
        layer.setDevicePixelRatio(dpr)
        layer.fill(Qt.transparent)
        lp = QPainter(layer)
        lp.setRenderHint(QPainter.Antialiasing)
        tt = time.monotonic() - self.t0
        c = tt % CYC
        self.scene.draw_net(lp, c)
        self.scene.draw_dna(lp, c, tt)
        if self.primary:
            self.scene.clear_zone(lp)
        lp.end()
        g.drawImage(0, 0, layer)

    def closeEvent(self, e):
        if self.state.get("done"):
            e.accept()
        else:
            e.ignore()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.primary:
            self.pw.clear()
            return
        super().keyPressEvent(e)


def run_lock():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    core.init_db()
    if not core.lock_has():
        return 0
    from remindme.ui import theme as app_theme
    try:
        app_theme.load()
        set_palette(app_theme.is_dark())
    except Exception:
        set_palette(False)
    state = {"done": False}
    screens = QGuiApplication.screens()
    prim = QGuiApplication.primaryScreen()
    surfaces = [LockSurface(s, s is prim, state) for s in screens]
    main = next(s for s in surfaces if s.primary)
    for s in surfaces:
        s.showFullScreen()
    lock_screen.block_keys()

    def animate():
        for s in surfaces:
            if not s.photo:
                s.update()
    QTimer(app, timeout=animate, interval=33).start()

    def guard():
        for s in surfaces:
            try:
                if lock_screen.keep_front(int(s.winId()), s is main) and s is main:
                    main.activateWindow()
                    main.pw.setFocus()
            except Exception:
                pass
        if not main.pw.hasFocus() and main.pw.isEnabled():
            main.activateWindow()
            main.pw.setFocus()
    QTimer(app, timeout=guard, interval=400).start()
    main.activateWindow()
    main.pw.setFocus()
    code = app.exec()
    state["done"] = True
    return code
