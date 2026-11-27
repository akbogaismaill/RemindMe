import difflib
import html
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                               QVBoxLayout)

from remindme import core
from remindme.ui.i18n import t

FONT_FILE = r"C:\Windows\Fonts\arial.ttf"
STAMPS = ["APPROVED", "DRAFT", "CONFIDENTIAL", "FINAL", "REJECTED", "IMPORTANT"]
PAPER = {"A4": "a4", "A5": "a5", "Letter": "letter", "Legal": "legal"}


def fitz_mod():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


def font_kw():
    return {"fontname": "rmarial", "fontfile": FONT_FILE} if os.path.isfile(FONT_FILE) else {"fontname": "helv"}


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[k:k + 2], 16) / 255 for k in (0, 2, 4))


def html_text(text, size, color, bold=False, align="left"):
    body = "<br>".join(html.escape(line) for line in text.split("\n"))
    return (f'<div style="font-family:sans-serif;font-size:{size}pt;color:{color};text-align:{align};'
            f'font-weight:{"bold" if bold else "normal"}">{body}</div>')


class Form(QDialog):
    def __init__(self, parent, title, ok=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(20, 18, 20, 18)
        h = QLabel(title)
        h.setObjectName("h2")
        self.v.addWidget(h)
        self.f = QFormLayout()
        self.v.addLayout(self.f)
        self.ok_text = ok or t("Apply")

    def finish(self):
        row = QHBoxLayout()
        row.addStretch(1)
        for name, slot, obj in ((t("Cancel"), self.reject, "plain"), (self.ok_text, self.accept, "primary")):
            b = QPushButton(name)
            b.setObjectName(obj)
            b.clicked.connect(slot)
            row.addWidget(b)
        self.v.addLayout(row)
        return self.exec()

    def color_box(self, default="#1d1d1f"):
        c = QComboBox()
        for hexc, name in (("#1d1d1f", "Black"), ("#86868b", "Gray"), ("#ff3b30", "Red"), ("#0a84ff", "Blue"),
                           ("#30d158", "Green"), ("#ff9500", "Orange")):
            c.addItem(t(name), hexc)
        c.setCurrentIndex(max(0, c.findData(default)))
        return c


def info(parent, text):
    QMessageBox.information(parent, core.APP_TITLE, text)


def warn(parent, text):
    QMessageBox.warning(parent, core.APP_TITLE, text)


def parse_ranges(text, count):
    pages = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a or 1), int(b or count)
            pages.extend(range(min(a, b), max(a, b) + 1))
        else:
            pages.append(int(part))
    return [p - 1 for p in pages if 1 <= p <= count]


def replace_rect(page, rect, text, size, color="#1d1d1f", fill=(1, 1, 1)):
    fitz = fitz_mod()
    page.add_redact_annot(rect, fill=fill)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    if text:
        box = fitz.Rect(rect.x0, rect.y0 - 1, max(rect.x1, rect.x0 + len(text) * size * .62), rect.y1 + size * .6)
        page.insert_htmlbox(box, html_text(text, size, color), scale_low=0)


def edit_text(reader, i, rect, old):
    dlg = Form(reader, t("Change text"), t("Replace"))
    edit = QLineEdit(old)
    dlg.f.addRow(t("New text"), edit)
    size = QDoubleSpinBox()
    size.setRange(4, 72)
    size.setValue(max(6, round(rect.height * .78, 1)))
    dlg.f.addRow(t("Size"), size)
    color = dlg.color_box()
    dlg.f.addRow(t("Color"), color)
    if not dlg.finish():
        return False
    reader.snapshot()
    replace_rect(reader.doc[i], rect, edit.text(), size.value(), color.currentData())
    return True


def delete_text(reader, i, rect):
    reader.snapshot()
    replace_rect(reader.doc[i], rect, "", 10)


def find_replace(reader):
    dlg = Form(reader, t("Find and replace"), t("Replace all"))
    old = QLineEdit(reader.search_edit.text())
    new = QLineEdit()
    dlg.f.addRow(t("Find"), old)
    dlg.f.addRow(t("Replace with"), new)
    dlg.v.addWidget(QLabel(t("The old text is removed and the new text is written in its place; the font may look slightly different.")))
    if not dlg.finish() or not old.text().strip():
        return 0
    reader.snapshot()
    n = 0
    for page in reader.doc:
        hits = page.search_for(old.text())
        if not hits:
            continue
        sizes = [max(6, r.height * .78) for r in hits]
        for r in hits:
            page.add_redact_annot(r, fill=(1, 1, 1))
        fitz = fitz_mod()
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
        for r, s in zip(hits, sizes):
            if new.text():
                box = fitz.Rect(r.x0, r.y0 - 1, max(r.x1, r.x0 + len(new.text()) * s * .62), r.y1 + s * .6)
                page.insert_htmlbox(box, html_text(new.text(), s, "#1d1d1f"), scale_low=0)
            n += 1
    return n


def add_link(reader, i, rect):
    fitz = fitz_mod()
    dlg = Form(reader, t("Add link"), t("Add"))
    kind = QComboBox()
    kind.addItem(t("Web address"), "uri")
    kind.addItem(t("Page in this PDF"), "page")
    target = QLineEdit("https://")
    dlg.f.addRow(t("Type"), kind)
    dlg.f.addRow(t("Address or page number"), target)
    kind.currentIndexChanged.connect(lambda _: target.setText("https://" if kind.currentData() == "uri" else "1"))
    if not dlg.finish():
        return False
    page = reader.doc[i]
    if kind.currentData() == "uri":
        page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": target.text().strip()})
    else:
        try:
            n = max(1, min(len(reader.doc), int(target.text()))) - 1
        except ValueError:
            return False
        page.insert_link({"kind": fitz.LINK_GOTO, "from": rect, "page": n, "to": fitz.Point(0, 0)})
    page = reader.doc.reload_page(page)
    a = page.add_underline_annot(rect)
    a.set_colors(stroke=(0.04, 0.52, 1))
    a.update()
    return True


def qimage_png(img):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def text_image(text, color, px, angle=0, border=False, bold=True):
    import math
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen
    f = QFont("Arial")
    f.setPixelSize(int(px))
    f.setBold(bold)
    fm = QFontMetricsF(f)
    tw, th = fm.horizontalAdvance(text), fm.height()
    pad = px * (.45 if border else .1)
    bw, bh = tw + 2 * pad, th + pad * (1.1 if border else .4)
    rad = math.radians(abs(angle) % 180)
    w = int(abs(bw * math.cos(rad)) + abs(bh * math.sin(rad))) + 4
    h = int(abs(bw * math.sin(rad)) + abs(bh * math.cos(rad))) + 4
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.translate(w / 2, h / 2)
    p.rotate(-angle)
    box = QRectF(-bw / 2, -bh / 2, bw, bh)
    c = QColor(color)
    if border:
        p.setPen(QPen(c, max(3, px * .09)))
        p.drawRoundedRect(box.adjusted(px * .05, px * .05, -px * .05, -px * .05), px * .22, px * .22)
    p.setPen(c)
    p.setFont(f)
    p.drawText(box, Qt.AlignCenter, text)
    p.end()
    return img


def add_stamp(reader, i, point):
    import uuid
    fitz = fitz_mod()
    names = [t(s.title()) for s in STAMPS]
    name, ok = QInputDialog.getItem(reader, t("Stamp"), t("Choose a stamp"), names, 0, False)
    if not ok:
        return False
    from remindme.ui.i18n import lang
    label = (name.replace("i", "İ").replace("ı", "I") if lang() == "tr" else name).upper()
    color = "#d70015" if STAMPS[names.index(name)] in ("REJECTED", "CONFIDENTIAL", "IMPORTANT") else "#1f9a40"
    img = text_image(label, color, 64, 0, border=True)
    w = 30 + len(label) * 12.5
    h = w * img.height() / img.width()
    page = reader.doc[i]
    a = page.add_stamp_annot(fitz.Rect(point.x, point.y, point.x + w, point.y + h), stamp=qimage_png(img))
    a.set_info(title="RemindMe", subject="rm-stamp:" + uuid.uuid4().hex[:8], content=label)
    a.update()
    return a


def add_field(reader, i, rect, kind):
    fitz = fitz_mod()
    page = reader.doc[i]
    name, ok = QInputDialog.getText(reader, t("Form field"), t("Field name"), text=f"{kind}_{len(list(page.widgets())) + 1}")
    if not ok or not name.strip():
        return False
    w = fitz.Widget()
    w.rect = rect
    w.field_name = name.strip()
    w.border_color = (0.6, 0.6, 0.65)
    w.border_width = 1
    if kind == "text":
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.text_fontsize = 0
    elif kind == "check":
        w.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
        w.field_value = False
    else:
        opts, ok = QInputDialog.getText(reader, t("Form field"), t("Options (comma-separated)"), text="A, B, C")
        if not ok:
            return False
        w.field_type = fitz.PDF_WIDGET_TYPE_COMBOBOX
        w.choice_values = [o.strip() for o in opts.split(",") if o.strip()] or ["-"]
        w.field_value = w.choice_values[0]
    page.add_widget(w)
    return True


def fill_field(reader, i, point):
    fitz = fitz_mod()
    page = reader.doc[i]
    for w in page.widgets():
        if not w.rect.contains(point):
            continue
        if w.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
            w.field_value = not (w.field_value in (True, "Yes", "On") or str(w.field_value).lower() in ("yes", "on", "true"))
        elif w.field_type in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
            vals = [v if isinstance(v, str) else v[0] for v in (w.choice_values or [])]
            if not vals:
                return False
            cur = vals.index(w.field_value) if w.field_value in vals else 0
            v, ok = QInputDialog.getItem(reader, w.field_name or t("Form field"), t("Choose"), vals, cur, False)
            if not ok:
                return False
            w.field_value = v
        elif w.field_type == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
            w.field_value = True
        elif w.field_type == fitz.PDF_WIDGET_TYPE_TEXT:
            v, ok = QInputDialog.getMultiLineText(reader, w.field_name or t("Form field"), t("Value"), w.field_value or "")
            if not ok:
                return False
            w.field_value = v
        else:
            return False
        w.update()
        return True
    return False


def has_field(page, point):
    return any(w.rect.contains(point) for w in page.widgets())


def watermark(reader):
    import uuid
    fitz = fitz_mod()
    dlg = Form(reader, t("Watermark"))
    text = QLineEdit(t("DRAFT"))
    size = QSpinBox()
    size.setRange(12, 160)
    size.setValue(64)
    opacity = QSpinBox()
    opacity.setRange(5, 100)
    opacity.setValue(18)
    opacity.setSuffix(" %")
    angle = QSpinBox()
    angle.setRange(-90, 90)
    angle.setValue(45)
    color = dlg.color_box("#86868b")
    for lab, w in ((t("Text"), text), (t("Size"), size), (t("Opacity"), opacity), (t("Angle"), angle), (t("Color"), color)):
        dlg.f.addRow(lab, w)
    dlg.v.addWidget(QLabel(t("You can move it with the Select tool and lock it from the format bar.")))
    if not dlg.finish() or not text.text().strip():
        return False
    reader.snapshot()
    img = text_image(text.text(), color.currentData(), size.value() * 3, angle.value())
    png = qimage_png(img)
    group = "rm-wm:" + uuid.uuid4().hex[:8]
    for page in reader.doc:
        r = page.rect
        w = img.width() / 3
        h = img.height() / 3
        scale = min(1, r.width * .95 / w, r.height * .95 / h)
        w, h = w * scale, h * scale
        rect = fitz.Rect((r.width - w) / 2, (r.height - h) / 2, (r.width + w) / 2, (r.height + h) / 2) * page.derotation_matrix
        rect.normalize()
        a = page.add_stamp_annot(rect, stamp=png)
        a.set_opacity(opacity.value() / 100)
        a.set_info(title="RemindMe", subject=group, content=text.text())
        a.update()
    return True


def header_footer(reader):
    fitz = fitz_mod()
    dlg = Form(reader, t("Header, footer and page numbers"))
    header = QLineEdit()
    footer = QLineEdit()
    numbers = QComboBox()
    for key, name in (("none", t("No page numbers")), ("n", "1, 2, 3"), ("page", t("Page {n}", n="1")),
                      ("of", t("Page {n} / {total}", n="1", total="10"))):
        numbers.addItem(name, key)
    numbers.setCurrentIndex(3)
    pos = QComboBox()
    for key, name in (("center", t("Center")), ("right", t("Right")), ("left", t("Left"))):
        pos.addItem(name, key)
    size = QSpinBox()
    size.setRange(6, 24)
    size.setValue(9)
    start = QSpinBox()
    start.setRange(1, 9999)
    start.setValue(1)
    for lab, w in ((t("Header"), header), (t("Footer"), footer), (t("Page numbers"), numbers), (t("Position"), pos),
                   (t("Size"), size), (t("Start from page"), start)):
        dlg.f.addRow(lab, w)
    if not dlg.finish():
        return False
    reader.snapshot()
    total = len(reader.doc)
    align = pos.currentData()
    for k, page in enumerate(reader.doc):
        if k + 1 < start.value():
            continue
        r = page.rect
        n = k + 1
        num = {"none": "", "n": str(n), "page": t("Page {n}", n=n), "of": t("Page {n} / {total}", n=n, total=total)}[numbers.currentData()]
        bottom = " · ".join(x for x in (footer.text().strip(), num) if x)
        for text, y in ((header.text().strip(), 22), (bottom, r.height - 22)):
            if not text:
                continue
            tw = fitz.get_text_length(text, fontsize=size.value())
            x = {"left": 36, "right": r.width - 36 - tw, "center": (r.width - tw) / 2}[align]
            page.insert_text(fitz.Point(x, y), text, fontsize=size.value(), color=(.35, .35, .38), **font_kw())
    return True


def background(reader):
    from PySide6.QtWidgets import QColorDialog
    from PySide6.QtGui import QColor
    c = QColorDialog.getColor(QColor("#fff8e1"), reader, t("Background color"))
    if not c.isValid():
        return False
    reader.snapshot()
    for page in reader.doc:
        page.draw_rect(page.rect, color=None, fill=(c.redF(), c.greenF(), c.blueF()), overlay=False)
    return True


def crop_page(reader, i, rect, all_pages=False):
    reader.snapshot()
    targets = range(len(reader.doc)) if all_pages else [i]
    for k in targets:
        page = reader.doc[k]
        r = rect & page.mediabox
        if not r.is_empty:
            page.set_cropbox(r)
    return True


def page_size(reader):
    fitz = fitz_mod()
    name, ok = QInputDialog.getItem(reader, t("Page size"), t("Fit every page to"), list(PAPER), 0, False)
    if not ok:
        return False
    reader.snapshot()
    src = fitz.open(stream=reader.doc.tobytes(), filetype="pdf")
    src.bake()
    out = fitz.open()
    paper = fitz.paper_rect(PAPER[name])
    for k, page in enumerate(src):
        landscape = page.rect.width > page.rect.height
        r = fitz.Rect(0, 0, paper.height, paper.width) if landscape else paper
        np = out.new_page(width=r.width, height=r.height)
        np.show_pdf_page(np.rect, src, k)
    out.set_toc(reader.doc.get_toc())
    out.set_metadata(reader.doc.metadata or {})
    src.close()
    reader.replace_doc(out)
    return True


def split_pdf(reader):
    dlg = Form(reader, t("Split PDF"), t("Split"))
    mode = QComboBox()
    mode.addItem(t("Every N pages"), "n")
    mode.addItem(t("By ranges (e.g. 1-3, 4-10)"), "ranges")
    value = QLineEdit("1")
    dlg.f.addRow(t("How"), mode)
    dlg.f.addRow(t("Value"), value)
    mode.currentIndexChanged.connect(lambda _: value.setText("1" if mode.currentData() == "n" else "1-3, 4-"))
    if not dlg.finish():
        return 0
    folder = QFileDialog.getExistingDirectory(reader, t("Choose a folder"), os.path.dirname(reader.path))
    if not folder:
        return 0
    fitz = fitz_mod()
    count = len(reader.doc)
    groups = []
    if mode.currentData() == "n":
        try:
            n = max(1, int(value.text()))
        except ValueError:
            return 0
        groups = [list(range(k, min(k + n, count))) for k in range(0, count, n)]
    else:
        for part in value.text().split(","):
            pages = parse_ranges(part, count)
            if pages:
                groups.append(pages)
    base = os.path.splitext(os.path.basename(reader.path))[0]
    for k, pages in enumerate(groups, 1):
        out = fitz.open()
        for p in pages:
            out.insert_pdf(reader.doc, from_page=p, to_page=p)
        out.save(os.path.join(folder, f"{base} - {k}.pdf"))
        out.close()
    return len(groups)


def extract_pages(reader):
    text, ok = QInputDialog.getText(reader, t("Extract pages"), t("Pages (e.g. 1-3, 7)"), text=str(reader.current_page() + 1))
    if not ok:
        return False
    pages = parse_ranges(text, len(reader.doc))
    if not pages:
        return False
    base = os.path.splitext(reader.path)[0] + f" ({text.replace(',', ' ').strip()}).pdf"
    path, _ = QFileDialog.getSaveFileName(reader, t("Extract pages"), base, "PDF (*.pdf)")
    if not path:
        return False
    fitz = fitz_mod()
    out = fitz.open()
    for p in pages:
        out.insert_pdf(reader.doc, from_page=p, to_page=p)
    out.save(path)
    out.close()
    return path


def protect(reader):
    fitz = fitz_mod()
    dlg = Form(reader, t("Password and permissions"), t("Save protected copy"))
    user = QLineEdit()
    user.setEchoMode(QLineEdit.Password)
    owner = QLineEdit()
    owner.setEchoMode(QLineEdit.Password)
    dlg.f.addRow(t("Password to open"), user)
    dlg.f.addRow(t("Owner password"), owner)
    perms = {}
    for key, name in (("print", t("Allow printing")), ("copy", t("Allow copying text")), ("modify", t("Allow editing")),
                      ("annotate", t("Allow comments and forms"))):
        cb = QCheckBox(name)
        cb.setChecked(key in ("print", "annotate"))
        perms[key] = cb
        dlg.v.addWidget(cb)
    if not dlg.finish():
        return False
    if not user.text() and not owner.text():
        warn(reader, t("Enter at least one password."))
        return False
    p = fitz.PDF_PERM_ACCESSIBILITY
    for key, flag in (("print", fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ), ("copy", fitz.PDF_PERM_COPY),
                      ("modify", fitz.PDF_PERM_MODIFY | fitz.PDF_PERM_ASSEMBLE), ("annotate", fitz.PDF_PERM_ANNOTATE | fitz.PDF_PERM_FORM)):
        if perms[key].isChecked():
            p |= flag
    base = os.path.splitext(reader.path)[0] + f" ({t('protected')}).pdf"
    path, _ = QFileDialog.getSaveFileName(reader, t("Save protected copy"), base, "PDF (*.pdf)")
    if not path:
        return False
    reader.doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw=owner.text() or user.text(), user_pw=user.text(),
                    permissions=p, garbage=1, deflate=True)
    return path


def redact(reader, i, rect):
    fitz = fitz_mod()
    reader.snapshot()
    page = reader.doc[i]
    page.add_redact_annot(rect, fill=(0, 0, 0))
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)
    return True


def metadata(reader):
    dlg = Form(reader, t("Document properties"), t("Save"))
    md = reader.doc.metadata or {}
    fields = {}
    for key, name in (("title", t("Title")), ("author", t("Author")), ("subject", t("Subject")), ("keywords", t("Keywords"))):
        e = QLineEdit(md.get(key) or "")
        fields[key] = e
        dlg.f.addRow(name, e)
    dlg.v.addWidget(QLabel(t("{n} pages", n=len(reader.doc)) + (f" · {md.get('producer')}" if md.get("producer") else "")))
    if not dlg.finish():
        return False
    new = dict(md)
    new.update({k: e.text() for k, e in fields.items()})
    reader.doc.set_metadata(new)
    return True


def compress(reader):
    fitz = fitz_mod()
    dlg = Form(reader, t("Reduce file size"), t("Save smaller copy"))
    level = QComboBox()
    for key, name in ((150, t("Good quality")), (110, t("Balanced")), (72, t("Smallest file"))):
        level.addItem(name, key)
    level.setCurrentIndex(1)
    dlg.f.addRow(t("Images"), level)
    if not dlg.finish():
        return None
    base = os.path.splitext(reader.path)[0] + f" ({t('small')}).pdf"
    path, _ = QFileDialog.getSaveFileName(reader, t("Reduce file size"), base, "PDF (*.pdf)")
    if not path:
        return None
    tmp = fitz.open(stream=reader.doc.tobytes(), filetype="pdf")
    dpi = level.currentData()
    tmp.rewrite_images(dpi_threshold=dpi + 30, dpi_target=dpi, quality=70 if dpi > 100 else 55)
    tmp.save(path, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True)
    tmp.close()
    return os.path.getsize(reader.path), os.path.getsize(path), path


def compare(reader):
    fitz = fitz_mod()
    path, _ = QFileDialog.getOpenFileName(reader, t("Compare with another PDF"), os.path.dirname(reader.path), "PDF (*.pdf)")
    if not path:
        return
    other = fitz.open(path)
    out = []
    for k in range(max(len(reader.doc), len(other))):
        a = reader.doc[k].get_text().splitlines() if k < len(reader.doc) else []
        b = other[k].get_text().splitlines() if k < len(other) else []
        diff = [d for d in difflib.unified_diff(a, b, lineterm="", n=0) if d[:1] in "+-" and not d.startswith(("+++", "---"))]
        if diff:
            out.append(f"── {t('Page')} {k + 1} ──")
            out.extend(diff)
    other.close()
    dlg = QDialog(reader)
    dlg.setWindowTitle(t("Comparison"))
    dlg.resize(760, 620)
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel(f"{os.path.basename(reader.path)}  ↔  {os.path.basename(path)}   ( − {t('only in this file')}, + {t('only in the other file')} )"))
    box = QPlainTextEdit("\n".join(out) if out else t("No text differences found."))
    box.setReadOnly(True)
    v.addWidget(box, 1)
    dlg.exec()


def export_images(reader, fmt):
    fitz = fitz_mod()
    folder = QFileDialog.getExistingDirectory(reader, t("Choose a folder"), os.path.dirname(reader.path))
    if not folder:
        return 0
    base = os.path.splitext(os.path.basename(reader.path))[0]
    for k, page in enumerate(reader.doc, 1):
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        out = os.path.join(folder, f"{base} - {k}.{fmt}")
        if fmt == "jpg":
            pix.save(out, jpg_quality=88)
        else:
            pix.save(out)
    return len(reader.doc)


def export_text(reader, kind):
    ext = {"txt": "txt", "html": "html", "docx": "docx"}[kind]
    base = os.path.splitext(reader.path)[0] + "." + ext
    path, _ = QFileDialog.getSaveFileName(reader, t("Convert"), base, f"{ext.upper()} (*.{ext})")
    if not path:
        return None
    if kind == "txt":
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n\f".join(p.get_text() for p in reader.doc))
    elif kind == "html":
        with open(path, "w", encoding="utf-8") as f:
            f.write("<!doctype html><meta charset='utf-8'><title>" + html.escape(os.path.basename(reader.path)) + "</title>\n")
            f.write("\n".join(p.get_text("html") for p in reader.doc))
    else:
        from pdf2docx import Converter
        src = reader.path
        tmp = None
        if reader.dirty:
            tmp = reader.path + ".rm-conv.pdf"
            reader.doc.save(tmp)
            src = tmp
        cv = Converter(src)
        try:
            cv.convert(path)
        finally:
            cv.close()
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
    return path


def images_to_pdf(parent):
    fitz = fitz_mod()
    files, _ = QFileDialog.getOpenFileNames(parent, t("Create PDF from images"), os.path.expanduser("~"),
                                            "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
    if not files:
        return None
    path, _ = QFileDialog.getSaveFileName(parent, t("Save PDF"), os.path.splitext(files[0])[0] + ".pdf", "PDF (*.pdf)")
    if not path:
        return None
    out = fitz.open()
    for f in files:
        img = fitz.open(f)
        out.insert_pdf(fitz.open("pdf", img.convert_to_pdf()))
        img.close()
    out.save(path, garbage=1, deflate=True)
    out.close()
    return path


def text_to_pdf(parent):
    fitz = fitz_mod()
    src, _ = QFileDialog.getOpenFileName(parent, t("Create PDF from a text file"), os.path.expanduser("~"),
                                         "Text (*.txt *.md *.py *.csv *.log *.json)")
    if not src:
        return None
    path, _ = QFileDialog.getSaveFileName(parent, t("Save PDF"), os.path.splitext(src)[0] + ".pdf", "PDF (*.pdf)")
    if not path:
        return None
    with open(src, "rb") as f:
        data = f.read()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1254", "replace")
    body = "".join(f"<p>{html.escape(line) or '&nbsp;'}</p>" for line in text.splitlines())
    story = fitz.Story(html=f"<body style='font-family:sans-serif;font-size:11pt'>{body}</body>")
    writer = fitz.DocumentWriter(path)
    media = fitz.paper_rect("a4")
    where = media + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(media)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return path


def add_bookmark(reader):
    title, ok = QInputDialog.getText(reader, t("Add bookmark"), t("Title"), text=t("Page") + f" {reader.current_page() + 1}")
    if not ok or not title.strip():
        return False
    toc = reader.doc.get_toc()
    toc.append([1, title.strip(), reader.current_page() + 1])
    toc.sort(key=lambda e: e[2])
    reader.doc.set_toc(toc)
    return True


def remove_bookmark(reader, index):
    toc = reader.doc.get_toc()
    if 0 <= index < len(toc):
        level = toc[index][0]
        del toc[index]
        if index < len(toc) and toc[index][0] > level + 1:
            toc[index][0] = level
        reader.doc.set_toc(toc)
        return True
    return False
