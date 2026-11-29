"""RemindMe's own folder and file icons.

Every icon is drawn here so it looks the same in every theme: a white sheet with a folded corner and a coloured
label for files, and a blue folder. The sheet has a soft outline so it reads on light and dark backgrounds.
"""
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

# (label shown on the sheet, colour) for each file kind
KINDS = {
    "pdf": ("PDF", "#e5252a"),
    "word": ("DOC", "#2b6cde"),
    "slides": ("PPT", "#e0661b"),
    "sheet": ("XLS", "#1f9d55"),
    "text": ("TXT", "#6b7280"),
    "ebook": ("EPUB", "#7c3aed"),
    "video": (None, "#8e44ef"),
    "audio": (None, "#ec4899"),
    "image": (None, "#0ea5a4"),
    "archive": ("ZIP", "#a16207"),
    "code": (None, "#475569"),
    "other": (None, "#8e8e93"),
}
EXT_KIND = {
    ".pdf": "pdf",
    ".doc": "word", ".docx": "word", ".odt": "word", ".rtf": "word",
    ".ppt": "slides", ".pptx": "slides", ".odp": "slides", ".key": "slides",
    ".xls": "sheet", ".xlsx": "sheet", ".ods": "sheet", ".csv": "sheet",
    ".txt": "text", ".md": "text",
    ".epub": "ebook", ".djvu": "ebook",
    ".mp4": "video", ".mkv": "video", ".avi": "video", ".mov": "video", ".webm": "video", ".m4v": "video",
    ".wmv": "video", ".flv": "video", ".mpg": "video", ".mpeg": "video", ".ts": "video",
    ".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".aac": "audio", ".flac": "audio", ".ogg": "audio",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image", ".webp": "image", ".bmp": "image",
    ".zip": "archive", ".rar": "archive", ".7z": "archive",
    ".py": "code", ".ipynb": "code", ".c": "code", ".cpp": "code", ".h": "code", ".java": "code", ".js": "code",
    ".html": "code", ".css": "code", ".m": "code", ".r": "code", ".sql": "code",
}
# the summary chips use these broader groups
GROUP_KIND = {"video": "video", "pdf": "pdf", "slides": "slides", "docs": "word", "audio": "audio", "images": "image",
              "sheets": "sheet", "archives": "archive", "code": "code", "other": "other"}
FOLDER = ("#4ba6ff", "#1a6fe0", "#73bbff")   # gradient top, bottom and the lighter front flap
PAPER, FOLD, EDGE = QColor("#ffffff"), QColor("#e4e4e9"), QColor(0, 0, 0, 60)
_cache = {}


def kind_of(name):
    return EXT_KIND.get(os.path.splitext(name or "")[1].lower(), "other")


def _canvas(size):
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(2)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    return pm, p


def folder_pixmap(size=22):
    key = ("folder", size)
    if key in _cache:
        return _cache[key]
    pm, p = _canvas(size)
    s = size
    back = QPainterPath()
    back.moveTo(s * .08, s * .30)
    back.lineTo(s * .08, s * .22)
    back.quadTo(s * .08, s * .16, s * .14, s * .16)
    back.lineTo(s * .38, s * .16)
    back.lineTo(s * .46, s * .25)
    back.lineTo(s * .86, s * .25)
    back.quadTo(s * .92, s * .25, s * .92, s * .31)
    back.lineTo(s * .92, s * .78)
    back.quadTo(s * .92, s * .84, s * .86, s * .84)
    back.lineTo(s * .14, s * .84)
    back.quadTo(s * .08, s * .84, s * .08, s * .78)
    back.closeSubpath()
    g = QLinearGradient(0, s * .16, 0, s * .84)
    g.setColorAt(0, QColor(FOLDER[0]))
    g.setColorAt(1, QColor(FOLDER[1]))
    p.fillPath(back, g)
    front = QPainterPath()
    front.addRoundedRect(QRectF(s * .08, s * .36, s * .84, s * .48), s * .07, s * .07)
    g2 = QLinearGradient(0, s * .36, 0, s * .84)
    g2.setColorAt(0, QColor(FOLDER[2]))
    g2.setColorAt(1, QColor(FOLDER[1]))
    p.fillPath(front, g2)
    p.setPen(QPen(QColor(255, 255, 255, 150), max(1.0, s / 22)))
    p.drawLine(QPointF(s * .14, s * .42), QPointF(s * .86, s * .42))
    p.end()
    _cache[key] = pm
    return pm


def _glyph(p, kind, r, color):
    """Small picture in the middle of the sheet for kinds without a text label."""
    c = QColor(color)
    cx, cy, u = r.center().x(), r.center().y(), r.width()
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    if kind == "video":
        tri = QPainterPath()
        tri.moveTo(cx - u * .16, cy - u * .2)
        tri.lineTo(cx + u * .22, cy)
        tri.lineTo(cx - u * .16, cy + u * .2)
        tri.closeSubpath()
        p.drawPath(tri)
    elif kind == "audio":
        p.drawEllipse(QPointF(cx - u * .1, cy + u * .14), u * .1, u * .08)
        p.drawRect(QRectF(cx - u * .02, cy - u * .22, u * .05, u * .36))
        p.drawRect(QRectF(cx - u * .02, cy - u * .22, u * .2, u * .07))
    elif kind == "image":
        hill = QPainterPath()
        hill.moveTo(cx - u * .26, cy + u * .18)
        hill.lineTo(cx - u * .06, cy - u * .08)
        hill.lineTo(cx + u * .06, cy + u * .06)
        hill.lineTo(cx + u * .14, cy - u * .02)
        hill.lineTo(cx + u * .26, cy + u * .18)
        hill.closeSubpath()
        p.drawPath(hill)
        p.drawEllipse(QPointF(cx + u * .14, cy - u * .16), u * .06, u * .06)
    elif kind == "code":
        pen = QPen(c, max(1.2, u * .07))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([QPointF(cx - u * .1, cy - u * .14), QPointF(cx - u * .24, cy), QPointF(cx - u * .1, cy + u * .14)])
        p.drawPolyline([QPointF(cx + u * .1, cy - u * .14), QPointF(cx + u * .24, cy), QPointF(cx + u * .1, cy + u * .14)])
    else:
        pen = QPen(QColor(c.red(), c.green(), c.blue(), 150), max(1.0, u * .05))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        for i in range(3):
            y = cy - u * .14 + i * u * .14
            p.drawLine(QPointF(cx - u * .2, y), QPointF(cx + u * (.2 if i < 2 else .06), y))


def file_pixmap(kind, size=22):
    key = (kind, size)
    if key in _cache:
        return _cache[key]
    text, color = KINDS.get(kind, KINDS["other"])
    pm, p = _canvas(size)
    s = size
    w, h = s * .70, s * .88
    x0, y0 = (s - w) / 2, (s - h) / 2
    fold = w * .30
    sheet = QPainterPath()
    sheet.moveTo(x0 + s * .06, y0)
    sheet.lineTo(x0 + w - fold, y0)
    sheet.lineTo(x0 + w, y0 + fold)
    sheet.lineTo(x0 + w, y0 + h - s * .06)
    sheet.quadTo(x0 + w, y0 + h, x0 + w - s * .06, y0 + h)
    sheet.lineTo(x0 + s * .06, y0 + h)
    sheet.quadTo(x0, y0 + h, x0, y0 + h - s * .06)
    sheet.lineTo(x0, y0 + s * .06)
    sheet.quadTo(x0, y0, x0 + s * .06, y0)
    sheet.closeSubpath()
    p.fillPath(sheet, PAPER)
    p.setPen(QPen(EDGE, max(.8, s / 30)))
    p.drawPath(sheet)
    corner = QPainterPath()
    corner.moveTo(x0 + w - fold, y0)
    corner.lineTo(x0 + w - fold, y0 + fold * .8)
    corner.quadTo(x0 + w - fold, y0 + fold, x0 + w - fold * .8, y0 + fold)
    corner.lineTo(x0 + w, y0 + fold)
    corner.closeSubpath()
    p.fillPath(corner, FOLD)
    p.drawPath(corner)
    if text:
        band = QRectF(x0 - s * .08, y0 + h * .52, w + s * .02, h * .30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(band, s * .05, s * .05)
        f = QFont("Segoe UI")
        f.setBold(True)
        f.setPixelSize(max(5, int(s * (.24 if len(text) <= 3 else .19))))
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(band, Qt.AlignCenter, text)
        _glyph(p, "lines", QRectF(x0, y0 + h * .08, w * .8, h * .42), color)
    else:
        _glyph(p, kind, QRectF(x0, y0 + h * .2, w, w), color)
    p.end()
    _cache[key] = pm
    return pm


def for_file(name, size=22):
    return file_pixmap(kind_of(name), size)


def for_group(group, size=16):
    return file_pixmap(GROUP_KIND.get(group, "other"), size)


def folder_icon(size=18):
    return QIcon(folder_pixmap(size))


def group_icon(group, size=16):
    return QIcon(for_group(group, size))
