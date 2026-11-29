"""Window animations.

Close: the window shrinks to its centre, turns into a white letter with black lines and flies into the taskbar.
Minimize: the window is sucked into its taskbar button like the macOS genie effect.
"""
import base64
import os
import subprocess
import threading
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from remindme import core

DURATION = 520
SHRINK = .42          # share of the close animation spent shrinking into the letter
LETTER = (92, 62)     # size of the letter in the middle of the window
END = (18, 12)        # size of the letter when it reaches the taskbar
GENIE_MS = 480
PAPER = QColor("#ffffff")
INK = QColor("#1d1d1f")
_live = []


def _lerp(a, b, u):
    return a + (b - a) * u


def _rect(a, b, u):
    return QRectF(_lerp(a.x(), b.x(), u), _lerp(a.y(), b.y(), u), _lerp(a.width(), b.width(), u), _lerp(a.height(), b.height(), u))


def _ease(u, curve=QEasingCurve.InOutCubic):
    return QEasingCurve(curve).valueForProgress(max(0.0, min(1.0, u)))


# ---------------------------------------------------------------- taskbar button position

_TB = {"rect": None, "t": 0.0, "busy": False}
_TB_PS = (
    "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes;"
    "$A=[Windows.Automation.AutomationElement];"
    "$tb=$A::RootElement.FindFirst([Windows.Automation.TreeScope]::Children,"
    "(New-Object Windows.Automation.PropertyCondition($A::ClassNameProperty,'Shell_TrayWnd')));"
    "if($tb){$bs=$tb.FindAll([Windows.Automation.TreeScope]::Descendants,"
    "(New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty,[Windows.Automation.ControlType]::Button)));"
    "foreach($b in $bs){ if($b.Current.Name.StartsWith($env:RM_NAME)){ $r=$b.Current.BoundingRectangle;"
    "Write-Output ('{0},{1},{2},{3}' -f [int]$r.X,[int]$r.Y,[int]$r.Width,[int]$r.Height); break } } }")


def refresh_taskbar_button():
    """Asks Windows (UI Automation) where RemindMe's taskbar button is. Runs in the background and is cached."""
    if _TB["busy"]:
        return
    _TB["busy"] = True

    def work():
        try:
            enc = base64.b64encode(_TB_PS.encode("utf-16-le")).decode()
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc], capture_output=True,
                               text=True, timeout=15, env={**os.environ, "RM_NAME": core.APP_TITLE}, creationflags=0x08000000)
            line = (r.stdout or "").strip().splitlines()
            if line:
                x, y, w, h = (int(v) for v in line[0].split(","))
                if w > 0 and h > 0:
                    _TB.update(rect=(x, y, w, h), t=time.time())
        except Exception:
            pass
        finally:
            _TB["busy"] = False
    threading.Thread(target=work, daemon=True).start()


def taskbar_button(win):
    """The cached taskbar button centre in Qt (logical) coordinates, or None."""
    if not _TB["rect"]:
        return None
    x, y, w, h = _TB["rect"]
    scr = win.screen() or QGuiApplication.primaryScreen()
    dpr = scr.devicePixelRatio() or 1.0
    return QRectF(x / dpr, y / dpr, w / dpr, h / dpr)


def taskbar_point(win, tray=None):
    """Where the letter flies to: the tray icon if Windows reports it, otherwise the middle of the taskbar."""
    if tray is not None:
        g = tray.geometry()
        if g.isValid() and not g.isEmpty():
            return QPointF(g.center())
    scr = (win.screen() if win is not None else None) or QGuiApplication.primaryScreen()
    full, work = scr.geometry(), scr.availableGeometry()
    if work.bottom() < full.bottom():
        return QPointF(full.center().x(), (work.bottom() + full.bottom()) / 2)
    if work.top() > full.top():
        return QPointF(full.center().x(), (full.top() + work.top()) / 2)
    return QPointF(full.center().x(), full.bottom() - 20)


def opaque(pm):
    """The window picture laid on the theme's solid background, so it has no see-through (glass) pixels."""
    from PySide6.QtGui import QPixmap
    from remindme.ui import theme
    if not pm.hasAlphaChannel():
        return pm
    out = QPixmap(pm.size())
    out.setDevicePixelRatio(pm.devicePixelRatio())
    out.fill(QColor(theme.PALETTES[theme.STATE["mode"]]["bg"]))
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.end()
    return out


class Overlay(QWidget):
    """A click-through, always-on-top surface covering the window's screen that the animations draw on."""

    def __init__(self, win, duration, on_done=None, shot=None, reverse=False):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.on_done = on_done
        self.shot = shot if shot is not None else win.grab()
        scr = win.screen() or QGuiApplication.primaryScreen()
        self.area = scr.geometry()
        self.setGeometry(self.area)
        self.off = QPointF(self.area.topLeft())
        top_left = QPointF(win.mapToGlobal(win.rect().topLeft())) - self.off
        self.start = QRectF(top_left, QPointF(top_left.x() + win.width(), top_left.y() + win.height()))
        self.t = 1.0 if reverse else 0.0
        self.anim = QVariantAnimation(self, startValue=1.0 if reverse else 0.0, endValue=0.0 if reverse else 1.0,
                                      duration=duration)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.done)

    def run(self):
        _live.append(self)
        self.show()
        self.anim.start()

    def step(self, v):
        self.t = float(v)
        self.update()

    def done(self):
        self.hide()
        if self in _live:
            _live.remove(self)
        self.deleteLater()
        if self.on_done:
            self.on_done()


class LetterFx(Overlay):
    def __init__(self, win, target, on_done=None):
        super().__init__(win, DURATION, on_done)
        c = self.start.center()
        self.letter = QRectF(c.x() - LETTER[0] / 2, c.y() - LETTER[1] / 2, *LETTER)
        t = target - self.off
        self.end = QRectF(t.x() - END[0] / 2, t.y() - END[1] / 2, *END)

    def frame(self):
        if self.t <= SHRINK:
            u = _ease(self.t / SHRINK)
            return _rect(self.start, self.letter, u), u, 1.0
        u = _ease((self.t - SHRINK) / (1 - SHRINK))
        r = _rect(self.letter, self.end, u)
        lift = 4 * u * (1 - u) * min(140.0, abs(self.end.center().y() - self.letter.center().y()) * .35)
        r.translate(0, -lift)
        return r, 1.0, 1.0 - max(0.0, (u - .7) / .3)

    def paintEvent(self, _):
        r, morph, alpha = self.frame()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        radius = _lerp(10.0, 3.0, morph)
        clip = QPainterPath()
        clip.addRoundedRect(r, radius, radius)
        if morph < 1.0:
            p.save()
            p.setClipPath(clip)
            p.setOpacity(alpha * (1.0 - morph))
            p.drawPixmap(r, self.shot, QRectF(self.shot.rect()))
            p.restore()
        p.setOpacity(alpha * morph)
        p.fillPath(clip, PAPER)
        pen = QPen(INK, max(1.0, min(2.0, r.width() / 40)))
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(clip)
        flap = QPainterPath()
        flap.moveTo(r.left() + 1, r.top() + 1)
        flap.lineTo(r.center().x(), r.top() + r.height() * .56)
        flap.lineTo(r.right() - 1, r.top() + 1)
        p.drawPath(flap)
        fold = QPainterPath()
        fold.moveTo(r.left() + 1, r.bottom() - 1)
        fold.lineTo(r.left() + r.width() * .4, r.top() + r.height() * .48)
        fold.moveTo(r.right() - 1, r.bottom() - 1)
        fold.lineTo(r.right() - r.width() * .4, r.top() + r.height() * .48)
        p.drawPath(fold)
        if r.width() > 40:
            # address lines on the front of the letter
            thin = QPen(INK, max(.8, pen.widthF() * .7))
            thin.setCapStyle(Qt.RoundCap)
            p.setPen(thin)
            x0 = r.left() + r.width() * .56
            for i, w in enumerate((.32, .26, .2)):
                y = r.top() + r.height() * (.7 + i * .1)
                p.drawLine(QPointF(x0, y), QPointF(x0 + r.width() * w * .9, y))
        p.end()


class GenieFx(Overlay):
    """macOS-like genie: the sides bend into a funnel towards the taskbar button and the window slides down into it.
    Run backwards it grows out of the button again."""
    ROW = 2.0   # height of one drawn row in pixels; thin antialiased rows give smooth curved edges

    def __init__(self, win, target_rect, on_done=None, shot=None, reverse=False):
        super().__init__(win, GENIE_MS, on_done, shot, reverse)
        self.shot = opaque(self.shot)
        t = QRectF(target_rect).translated(-self.off)
        self.tx = t.center().x()
        self.ty = t.center().y()
        self.tw = max(12.0, min(t.width(), 44.0)) * .6

    def paintEvent(self, _):
        a = _ease(self.t / .45)                 # how far the sides have bent into the funnel
        b = _ease((self.t - .25) / .75, QEasingCurve.InQuad)   # how far the window has slid into the button
        s = self.start
        span = max(1.0, self.ty - s.top())
        slide = b * (self.ty - s.top() + 2)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(1.0 - max(0.0, (self.t - .85) / .15))
        sw, sh = self.shot.width(), self.shot.height()
        ratio = sh / max(1.0, s.height())
        rows = max(1, int(s.height() / self.ROW))
        dh = s.height() / rows
        for i in range(rows):
            y = s.top() + i * dh + slide
            if y >= self.ty:
                break
            y2 = min(self.ty, y + dh)
            k = a * _ease((y - s.top()) / span, QEasingCurve.InOutSine)
            k2 = a * _ease((y2 - s.top()) / span, QEasingCurve.InOutSine)
            l1, r1 = _lerp(s.left(), self.tx - self.tw / 2, k), _lerp(s.right(), self.tx + self.tw / 2, k)
            l2, r2 = _lerp(s.left(), self.tx - self.tw / 2, k2), _lerp(s.right(), self.tx + self.tw / 2, k2)
            sy, shr = i * dh * ratio, (y2 - y) * ratio
            # each row is a trapezoid whose top and bottom follow the curve, so the sides are one smooth line;
            # rows overlap by a fraction of a pixel so no seams show between them
            src = QPolygonF([QPointF(0, sy), QPointF(sw, sy), QPointF(sw, sy + shr), QPointF(0, sy + shr)])
            dst = QPolygonF([QPointF(l1, y), QPointF(r1, y), QPointF(r2, y2 + 1.0), QPointF(l2, y2 + 1.0)])
            tr = QTransform()
            if QTransform.quadToQuad(src, dst, tr):
                p.setTransform(tr)
                p.drawPixmap(QRectF(0, sy, sw, shr), self.shot, QRectF(0, sy, sw, shr))
        p.end()


def close_to_taskbar(win, hide, tray=None, on_done=None):
    """Plays the letter animation for `win`, then calls `hide` to really hide or close it."""
    if not win.isVisible() or win.isMinimized() or win.width() < 40:
        hide()
        if on_done:
            on_done()
        return
    try:
        fx = LetterFx(win, taskbar_point(win, tray), on_done)
    except Exception:
        hide()
        return
    hide()
    fx.run()


def _target(win):
    target = taskbar_button(win)
    if target is None:
        p = taskbar_point(win, None)
        target = QRectF(p.x() - 20, p.y() - 20, 40, 40)
    return target


def minimize_to_taskbar(win, tray=None):
    """Genie animation into the taskbar button, then a real minimize. The window stays invisible while it is
    minimized so neither the Windows minimize nor its restore animation plays; restored() grows it back."""
    if not win.isVisible() or win.isMinimized():
        win.showMinimized()
        return
    try:
        fx = GenieFx(win, _target(win))
    except Exception:
        win.showMinimized()
        return
    win._genie = {"shot": fx.shot, "opacity": win.windowOpacity()}
    win.setWindowOpacity(0.0)
    fx.run()
    QTimer.singleShot(GENIE_MS - 40, win.showMinimized)
    refresh_taskbar_button()


def minimized(win):
    """Call from changeEvent when the window became minimized in any way (taskbar click, Win+Down…), so that the
    way back is animated too."""
    if getattr(win, "_genie", None) is None:
        win._genie = {"shot": win.grab(), "opacity": win.windowOpacity()}
        win.setWindowOpacity(0.0)


def restored(win):
    """Call from changeEvent when the window comes back from the taskbar: plays the genie backwards."""
    g = getattr(win, "_genie", None)
    if g is None:
        return
    win._genie = None
    op = g["opacity"] or 1.0

    def show():
        win.setWindowOpacity(op)
    try:
        fx = GenieFx(win, _target(win), on_done=show, shot=g["shot"], reverse=True)
        fx.run()
    except Exception:
        show()
