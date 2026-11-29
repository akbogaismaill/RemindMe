from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from remindme import core
from remindme.ui import theme
from remindme.ui.i18n import t


def label(text, name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextInteractionFlags(Qt.NoTextInteraction)
    return w


def button(text, name="plain", slot=None):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def progress(value):
    p = QProgressBar()
    p.setRange(0, 1000)
    p.setValue(int(max(0, min(100, value or 0)) * 10))
    p.setTextVisible(False)
    p.setFixedHeight(4)
    return p


def section(title, note=""):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 22, 0, 8)
    h.addWidget(label(title, "h2"))
    if note:
        n = label(note, "small")
        h.addWidget(n, 0, Qt.AlignBottom)
    h.addStretch(1)
    return w


class Cover(QWidget):
    def __init__(self, item, size=56, radius=10):
        super().__init__()
        self.item, self.radius = item, radius
        self.setFixedSize(size, size)
        self.image = None
        self.tries = 0
        self.ring = None
        try:
            if item.get("custom_cover"):
                pm = QPixmap(item["custom_cover"])
                if not pm.isNull():
                    self.image = pm
            if self.image is None and item.get("source") == "folder" and item.get("cover_part"):
                data = core.thumb(item["cover_part"])
                if data:
                    pm = QPixmap()
                    if pm.loadFromData(data[0]):
                        self.image = pm
            if self.image is None and item.get("source") == "youtube" and item.get("cover"):
                self.load_yt()
        except Exception:
            self.image = None

    def load_yt(self):
        path = core.yt_thumb(self.item.get("cover"))
        if path:
            pm = QPixmap(path)
            if not pm.isNull() and pm.width() * 3 == pm.height() * 4:

                h = pm.width() * 9 // 16
                pm = pm.copy(0, (pm.height() - h) // 2, pm.width(), h)
            if not pm.isNull():
                self.image = pm
                self.update()
                return
        if self.tries < 6:

            self.tries += 1
            QTimer.singleShot(2500, self, self.load_yt)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        p.setClipPath(path)
        if self.image and not self.image.isNull():
            p.fillRect(r, QColor("#ffffff"))
            img = self.image.scaled(self.size() * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            img.setDevicePixelRatio(2)
            x = (self.width() - img.width() / 2) / 2
            y = 0 if self.item.get("source") == "folder" and not self.item.get("custom_cover") else (self.height() - img.height() / 2) / 2
            p.drawPixmap(int(x), int(y), img)
            p.setClipping(False)
            p.setPen(QColor(0, 0, 0, 28))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        else:
            a, b = theme.cover_colors(self.item.get("title", ""))
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(a))
            g.setColorAt(1, QColor(b))
            p.fillRect(r, g)
            p.setPen(QColor(255, 255, 255, 235))
            f = QFont(self.font())
            f.setBold(True)
            f.setPixelSize(max(9, int(self.width() * 0.1)))
            p.setFont(f)
            words = (self.item.get("title") or "").split()
            pad = max(5, self.width() * 0.08)
            p.drawText(r.adjusted(pad, pad, -pad, -pad), Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap, " ".join(words[:4]))
        if self.ring:

            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(self.ring), 4))
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), self.radius - 1, self.radius - 1)


class Clickable(QFrame):
    clicked = Signal()

    def __init__(self, name="row"):
        super().__init__()
        self.setObjectName(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, True)

    def mouseReleaseEvent(self, e):
        hit = e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint())
        super().mouseReleaseEvent(e)
        if hit:
            # A click often rebuilds the page and deletes this very widget. Emitting from inside its own mouse handler
            # would leave Qt running code on a deleted object (that crashed the app), so the click is delivered right
            # after the handler has returned.
            QTimer.singleShot(0, self._deliver_click)

    def _deliver_click(self):
        try:
            self.clicked.emit()
        except RuntimeError:
            pass   # the widget was deleted before the click arrived


class ItemRow(Clickable):
    def __init__(self, item, subtitle, right="", value=None, on_play=None):
        super().__init__("row")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 12, 8)
        h.setSpacing(12)
        if on_play:
            b = QPushButton()
            b.setIcon(theme.icon("play", theme.TEXT, 14))
            b.setFixedSize(30, 30)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{theme.C['fill2']};border:none;border-radius:15px}}QPushButton:hover{{background:{theme.C['hover']}}}")
            b.setToolTip(t("Continue where you left off"))
            b.clicked.connect(on_play)
            h.addWidget(b)
        h.addWidget(Cover(item, 44, 8))
        v = QVBoxLayout()
        v.setSpacing(2)
        v.addWidget(label(item.get("title", ""), "rowTitle"))
        s = label(subtitle, "small")
        s.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(s)
        if value is not None:
            v.addWidget(progress(value))
        h.addLayout(v, 1)
        if right:
            h.addWidget(label(right, "small"))


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.setAttribute(Qt.WA_StyledBackground, True)
