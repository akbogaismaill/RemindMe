import os
from collections import Counter

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QPushButton, QSlider, QWidget)

from remindme import core
from remindme.ui.i18n import t
from remindme.ui.pdf.tools import Form, fitz_mod, info, qimage_png

MARK_TYPES = {"Highlight": "highlight", "Underline": "underline", "StrikeOut": "strike", "Squiggly": "underline"}


def ask(parent, text):
    return QMessageBox.question(parent, core.APP_TITLE, text) == QMessageBox.Yes


def marked_text(page, annot):
    fitz = fitz_mod()
    verts = annot.vertices or []
    quads = [fitz.Quad(verts[k:k + 4]).rect for k in range(0, len(verts) - 3, 4)] or [annot.rect]
    words = page.get_text("words")
    picked = []
    for w in words:
        r = fitz.Rect(w[:4])
        c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if any(q.contains(c) for q in quads):
            picked.append(w)
    picked.sort(key=lambda w: (w[5], w[6], w[7]))
    return " ".join(w[4] for w in picked).strip()


def collect_marks(doc):
    out = []
    for i, page in enumerate(doc):
        for a in page.annots() or []:
            kind = a.type[1]
            info_ = a.info or {}
            if kind in MARK_TYPES:
                txt = marked_text(page, a)
                if txt:
                    out.append((i, a.rect.y0, MARK_TYPES[kind], txt, (info_.get("content") or "").strip()))
            elif kind in ("Text", "FreeText"):
                txt = (info_.get("content") or "").strip()
                if txt and not (info_.get("subject") or "").startswith("rm-"):
                    out.append((i, a.rect.y0, "note", txt, ""))
    out.sort(key=lambda m: (m[0], m[1]))
    return out


def summary_text(reader, marks):
    title = os.path.splitext(os.path.basename(reader.path or "PDF"))[0]
    lines = [f"# {title} — {t('Study summary')}", ""]
    last = None
    icons = {"highlight": "•", "underline": "•", "strike": "✗", "note": "✎"}
    for i, _y, kind, txt, comment in marks:
        if i != last:
            lines += ["", f"## {t('Page {n}', n=i + 1)}"]
            last = i
        lines.append(f"{icons[kind]} {txt}" + (f"  — {comment}" if comment else ""))
    return "\n".join(lines).strip() + "\n"


def study_summary(reader):
    marks = collect_marks(reader.doc)
    if not marks:
        info(reader, t("No highlights, underlines or notes in this PDF yet. Mark the important parts first."))
        return False
    text = summary_text(reader, marks)
    dlg = Form(reader, t("Study summary"), ok=t("Save as note"))
    dlg.setMinimumSize(640, 560)
    dlg.v.addWidget(QLabel(t("{n} marks collected, page by page. You can edit the text before saving.", n=len(marks))))
    box = QPlainTextEdit(text)
    box.setMinimumHeight(380)
    dlg.v.addWidget(box, 1)
    row = QHBoxLayout()
    cp = QPushButton(t("Copy"))
    cp.setObjectName("plain")
    cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(box.toPlainText()))
    md = QPushButton(t("Save as .md file"))
    md.setObjectName("plain")

    def save_md():
        base = os.path.splitext(reader.path or "summary")[0] + " - " + t("summary") + ".md"
        path, _ = QFileDialog.getSaveFileName(reader, t("Save as .md file"), base, "Markdown (*.md);;Text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(box.toPlainText())
            reader.window.toast(t("Saved") + ": " + os.path.basename(path))
    md.clicked.connect(save_md)
    row.addWidget(cp)
    row.addWidget(md)
    row.addStretch(1)
    dlg.v.addLayout(row)
    if not dlg.finish():
        return False
    body = box.toPlainText()
    item_id = (reader.part or {}).get("item_id")
    first = body.splitlines()[0].lstrip("# ").strip() if body.strip() else t("Study summary")
    n = core.note_save({"title": first, "body": body, "item_id": item_id})
    reader.window.toast(t("Saved to Notes"))
    try:
        reader.window.reload(refresh_page=False)
    except Exception:
        pass
    return bool(n) and False


def detect_headings(doc, max_levels=3):
    sizes = Counter()
    lines = []
    for pno, page in enumerate(doc):
        d = page.get_text("dict")
        for b in d.get("blocks", []):
            for ln in b.get("lines", []):
                spans = [s for s in ln.get("spans", []) if s["text"].strip()]
                if not spans:
                    continue
                txt = " ".join(s["text"].strip() for s in spans).strip()
                size = round(max(s["size"] for s in spans), 1)
                bold = all(s["flags"] & 16 or "bold" in s["font"].lower() for s in spans)
                for s in spans:
                    sizes[round(s["size"], 1)] += len(s["text"])
                lines.append((pno, ln["bbox"][1], size, bold, txt))
    if not sizes:
        return []
    body = sizes.most_common(1)[0][0]
    head_sizes = sorted({s for _p, _y, s, _b, txt in lines if s >= body * 1.18}, reverse=True)
    if not head_sizes:
        head_sizes = []
    levels = {s: k + 1 for k, s in enumerate(head_sizes[:max_levels])}
    toc, seen = [], set()
    for pno, y, size, bold, txt in lines:
        lvl = levels.get(size)
        if lvl is None and bold and size >= body * 1.05 and not levels:
            lvl = 1
        if lvl is None or len(txt) < 2 or len(txt) > 110 or txt.replace(".", "").strip().isdigit():
            continue
        key = (txt.lower(), pno)
        if key in seen:
            continue
        seen.add(key)
        toc.append([lvl, txt, pno + 1, y])

    merged = []
    for e in toc:
        if merged and merged[-1][0] == e[0] and merged[-1][2] == e[2] and 0 < e[3] - merged[-1][3] < 40 and len(merged[-1][1]) < 80:
            merged[-1][1] += " " + e[1]
            continue
        merged.append(e)
    fixed, prev = [], 0
    for lvl, txt, page, _y in merged:
        lvl = min(lvl, prev + 1) if prev else 1
        fixed.append([lvl, txt, page])
        prev = lvl
    return fixed


def auto_toc(reader):
    toc = detect_headings(reader.doc)
    if not toc:
        info(reader, t("No headings found. This works when titles are printed larger or bolder than the text."))
        return False
    dlg = Form(reader, t("Automatic table of contents"), ok=t("Create bookmarks"))
    dlg.setMinimumSize(560, 520)
    dlg.v.addWidget(QLabel(t("{n} headings found from font sizes. Edit the list if needed (indent = level).", n=len(toc))))
    box = QPlainTextEdit("\n".join("    " * (lvl - 1) + f"{txt}  ·  {page}" for lvl, txt, page in toc))
    box.setMinimumHeight(340)
    dlg.v.addWidget(box, 1)
    keep = QCheckBox(t("Keep the existing bookmarks"))
    keep.setChecked(False)
    if reader.doc.get_toc():
        dlg.v.addWidget(keep)
    if not dlg.finish():
        return False
    new = []
    for line in box.toPlainText().splitlines():
        if not line.strip() or "·" not in line:
            continue
        indent = len(line) - len(line.lstrip(" "))
        txt, _sep, page = line.strip().rpartition("·")
        try:
            pno = max(1, min(len(reader.doc), int(page.strip())))
        except ValueError:
            continue
        lvl = indent // 4 + 1
        new.append([lvl, txt.strip(), pno])
    fixed, prev = [], 0
    for lvl, txt, pno in new:
        lvl = min(lvl, prev + 1) if prev else 1
        fixed.append([lvl, txt, pno])
        prev = lvl
    if not fixed:
        return False
    reader.snapshot()
    old = reader.doc.get_toc() if keep.isChecked() else []
    reader.doc.set_toc(old + fixed)
    return len(fixed)


def duplicate_page(reader):
    i = reader.current_page()
    reader.snapshot()
    reader.doc.fullcopy_page(i, i + 1)
    return True


def is_blank(page):
    if page.get_text("text").strip():
        return False
    if page.get_images() or list(page.annots() or []) or list(page.widgets() or []):
        return False
    return not page.get_drawings()


def remove_blank_pages(reader):
    blank = [i for i, p in enumerate(reader.doc) if is_blank(p)]
    if not blank:
        info(reader, t("There are no blank pages."))
        return False
    if len(blank) == len(reader.doc):
        info(reader, t("Every page is blank; nothing was removed."))
        return False
    if not ask(reader, t("Delete {n} blank page(s)? Pages: {p}", n=len(blank), p=", ".join(str(i + 1) for i in blank[:20]))):
        return False
    reader.snapshot()
    reader.doc.delete_pages(blank)
    reader.selected = []
    return len(blank)


def n_up(reader):
    fitz = fitz_mod()
    dlg = Form(reader, t("Pages per sheet"), ok=t("Create PDF"))
    per = QComboBox()
    for n, name in ((2, t("2 pages per sheet (side by side)")), (4, t("4 pages per sheet")), (6, t("6 pages per sheet")),
                    (9, t("9 pages per sheet"))):
        per.addItem(name, n)
    paper = QComboBox()
    for key, name in (("a4", "A4"), ("a3", "A3"), ("letter", "Letter")):
        paper.addItem(name, key)
    frame = QCheckBox(t("Thin frame around each page"))
    frame.setChecked(True)
    dlg.f.addRow(t("Layout"), per)
    dlg.f.addRow(t("Paper"), paper)
    dlg.f.addRow("", frame)
    dlg.v.addWidget(QLabel(t("Handy for printing lecture slides. A new PDF is created; this one is not changed.")))
    if not dlg.finish():
        return None
    n = per.currentData()
    cols, rows = {2: (2, 1), 4: (2, 2), 6: (2, 3), 9: (3, 3)}[n]
    base = fitz.paper_rect(paper.currentData())
    sheet = fitz.Rect(0, 0, base.height, base.width) if n == 2 else base
    src = os.path.splitext(reader.path)[0] + f" - {n}up.pdf"
    path, _ = QFileDialog.getSaveFileName(reader, t("Save PDF"), src, "PDF (*.pdf)")
    if not path:
        return None
    out = fitz.open()
    margin, gap = 18, 10
    cw = (sheet.width - 2 * margin - gap * (cols - 1)) / cols
    ch = (sheet.height - 2 * margin - gap * (rows - 1)) / rows
    page = None
    for k in range(len(reader.doc)):
        if k % n == 0:
            page = out.new_page(width=sheet.width, height=sheet.height)
        slot = k % n
        c, r = slot % cols, slot // cols
        cell = fitz.Rect(margin + c * (cw + gap), margin + r * (ch + gap), margin + c * (cw + gap) + cw, margin + r * (ch + gap) + ch)
        page.show_pdf_page(cell, reader.doc, k, keep_proportion=True)
        if frame.isChecked():
            src_r = reader.doc[k].rect
            s = min(cell.width / src_r.width, cell.height / src_r.height)
            w, h = src_r.width * s, src_r.height * s
            fr = fitz.Rect(cell.x0 + (cell.width - w) / 2, cell.y0 + (cell.height - h) / 2,
                           cell.x0 + (cell.width + w) / 2, cell.y0 + (cell.height + h) / 2)
            page.draw_rect(fr, color=(.8, .8, .82), width=.6)
    out.save(path, garbage=3, deflate=True)
    out.close()
    return path


class SignaturePad(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(560, 220)
        self.strokes, self.color, self.width_px = [], QColor("#1d3fbf"), 3.0
        self.setCursor(Qt.CrossCursor)

    def mousePressEvent(self, e):
        self.strokes.append([e.position()])
        self.update()

    def mouseMoveEvent(self, e):
        if self.strokes:
            self.strokes[-1].append(e.position())
            self.update()

    def clear(self):
        self.strokes = []
        self.update()

    def draw(self, p, offset=QPointF(0, 0), scale=1.0):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.color, self.width_px * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for s in self.strokes:
            if len(s) == 1:
                p.drawPoint((s[0] - offset) * scale)
                continue
            path = QPainterPath((s[0] - offset) * scale)
            for a, b in zip(s, s[1:]):
                mid = (a + b) / 2
                path.quadTo((a - offset) * scale, (mid - offset) * scale)
            path.lineTo((s[-1] - offset) * scale)
            p.drawPath(path)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#ffffff"))
        p.setPen(QPen(QColor("#d2d2d7"), 1, Qt.DashLine))
        y = self.height() * 0.72
        p.drawLine(QPointF(30, y), QPointF(self.width() - 30, y))
        p.setPen(QColor("#86868b"))
        p.drawText(QRectF(30, y + 6, 300, 20), Qt.AlignLeft, "✕  " + t("Sign above the line"))
        self.draw(p)

    def image(self):
        pts = [q for s in self.strokes for q in s]
        if not pts:
            return None
        pad = self.width_px * 2 + 4
        x0, y0 = min(q.x() for q in pts) - pad, min(q.y() for q in pts) - pad
        x1, y1 = max(q.x() for q in pts) + pad, max(q.y() for q in pts) + pad
        scale = 4.0
        img = QImage(int((x1 - x0) * scale), int((y1 - y0) * scale), QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        self.draw(p, QPointF(x0, y0), scale)
        p.end()
        return img


def signature(reader):
    fitz = fitz_mod()
    dlg = Form(reader, t("Draw signature"), ok=t("Place on page"))
    pad = SignaturePad()
    dlg.v.addWidget(pad, 1)
    row = QHBoxLayout()
    color = QComboBox()
    for hexc, name in (("#1d3fbf", "Blue"), ("#1d1d1f", "Black"), ("#c00018", "Red")):
        color.addItem(t(name), hexc)
    color.currentIndexChanged.connect(lambda _i: (setattr(pad, "color", QColor(color.currentData())), pad.update()))
    thick = QSlider(Qt.Horizontal)
    thick.setRange(1, 8)
    thick.setValue(3)
    thick.setFixedWidth(140)
    thick.valueChanged.connect(lambda v: (setattr(pad, "width_px", float(v)), pad.update()))
    clear = QPushButton(t("Clear"))
    clear.setObjectName("plain")
    clear.clicked.connect(pad.clear)
    for w in (QLabel(t("Color")), color, QLabel(t("Thickness")), thick):
        row.addWidget(w)
    row.addStretch(1)
    row.addWidget(clear)
    dlg.v.addLayout(row)
    dlg.v.addWidget(QLabel(t("It is placed at the bottom right of the current page; drag it where you need it.")))
    if not dlg.finish():
        return False
    img = pad.image()
    if img is None:
        return False
    i = reader.current_page()
    page = reader.doc[i]
    pr = page.rect
    w = min(170, pr.width * 0.35)
    h = w * img.height() / max(1, img.width())
    if h > 80:
        h = 80
        w = h * img.width() / max(1, img.height())
    r = fitz.Rect(pr.x1 - 60 - w, pr.y1 - 90 - h, pr.x1 - 60, pr.y1 - 90)
    a = page.add_stamp_annot(r, stamp=qimage_png(img))
    a.set_info(title="RemindMe", subject="rm-image", content=t("Signature"))
    a.update()
    reader.cache.pop(i, None)
    reader.changed(i, a)
    reader.select_objects([(i, a.xref)])
    return False


def flatten(reader):
    if not ask(reader, t("Make all marks, drawings, notes and form fields a permanent part of the pages? "
                         "They can no longer be moved or edited afterwards (Undo still works until you close the file).")):
        return False
    reader.snapshot()
    reader.doc.bake(annots=True, widgets=True)
    reader.selected = []
    return True


def clean_private(reader):
    dlg = Form(reader, t("Remove hidden data"))
    boxes = []
    for key, name, on in (("metadata", t("Author, title and other properties"), True),
                          ("javascript", t("Scripts (JavaScript)"), True),
                          ("files", t("Attached and embedded files"), True),
                          ("thumbnails", t("Stored thumbnails"), True),
                          ("links", t("All links"), False)):
        c = QCheckBox(name)
        c.setChecked(on)
        dlg.v.addWidget(c)
        boxes.append((key, c))
    dlg.v.addWidget(QLabel(t("Useful before sending a PDF to someone else.")))
    if not dlg.finish():
        return False
    on = {k: c.isChecked() for k, c in boxes}
    if not any(on.values()):
        return False
    reader.snapshot()
    reader.doc.scrub(attached_files=on["files"], clean_pages=False, embedded_files=on["files"], hidden_text=False,
                     javascript=on["javascript"], metadata=on["metadata"], redactions=False, redact_images=0,
                     remove_links=on["links"], reset_fields=False, reset_responses=False, thumbnails=on["thumbnails"],
                     xml_metadata=on["metadata"])
    return True


def extract_images(reader):
    folder = QFileDialog.getExistingDirectory(reader, t("Choose a folder"), os.path.dirname(reader.path or ""))
    if not folder:
        return 0
    base = os.path.splitext(os.path.basename(reader.path or "pdf"))[0]
    seen, n = set(), 0
    for pno, page in enumerate(reader.doc):
        for img in page.get_images(full=True):
            xref = img[0]
            if xref in seen:
                continue
            seen.add(xref)
            try:
                data = reader.doc.extract_image(xref)
            except Exception:
                continue
            if not data or data.get("width", 0) < 24 or data.get("height", 0) < 24:
                continue
            n += 1
            name = f"{base} - {t('page')} {pno + 1} - {n}.{data.get('ext', 'png')}"
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data["image"])
    if not n:
        info(reader, t("This PDF has no images to extract."))
    else:
        os.startfile(folder)
    return n
