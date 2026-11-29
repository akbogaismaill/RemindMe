import os
import re

from PySide6.QtCore import QDate, QDateTime, Qt, QTime
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QDialog, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLineEdit, QMessageBox,
                               QPlainTextEdit, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from remindme import core
from remindme.ui import frame, theme
from remindme.ui.i18n import t
from remindme.ui.widgets import button, label

KINDS = [("lesson", "Lesson / book"), ("course", "Online course"), ("video", "Video"), ("other", "Other")]
UNITS = ["page", "chapter", "lesson", "question", "file", "video"]
EVENT_KINDS = [("exam", "Exam"), ("holiday", "Holiday"), ("registration", "Registration"), ("term", "Term"), ("other", "Other")]
PRIORITIES = [(1, "High"), (2, "Medium"), (3, "Low")]

def error(parent, e):
    msg = core.translate_error(str(e))
    QMessageBox.warning(parent, core.APP_TITLE, t(msg))


def ask(parent, text):
    return QMessageBox.question(parent, core.APP_TITLE, text) == QMessageBox.Yes


class Base(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        theme.glass_dialog(self)
        frame.dialog_init(self)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(24, 20, 24, 20)
        self.v.setSpacing(12)
        self.v.addWidget(label(title, "h2"))

    def showEvent(self, e):
        super().showEvent(e)
        frame.dialog_shown(self)
        theme.style_date_pickers(self)

    def nativeEvent(self, event_type, message):
        handled, result = frame.dialog_native(self, message)
        if handled:
            return True, result
        return super().nativeEvent(event_type, message)

    def paintEvent(self, e):        theme.paint_dialog_bg(self)

    def buttons(self, ok_text, extra=None):
        row = QHBoxLayout()
        if extra:
            row.addWidget(extra)
        row.addStretch(1)
        row.addWidget(button(t("Cancel"), "plain", self.reject))
        ok = button(ok_text, "primary", self.accept_clicked)
        ok.setDefault(True)
        row.addWidget(ok)
        self.v.addLayout(row)

    def accept_clicked(self):
        try:
            self.save()
            self.accept()
        except ValueError as e:
            error(self, e)


class CourseDialog(Base):
    def __init__(self, parent, item=None, source=None):
        super().__init__(parent, t("Edit") if item else t("Add a new course"))
        self.item = item
        src = item["source"] if item else (source if source in ("youtube", "folder", "manual") else "youtube")
        self.kind_group = QButtonGroup(self)
        seg = QWidget()
        seg.setObjectName("segbox")
        seg.setAttribute(Qt.WA_StyledBackground, True)
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(2, 2, 2, 2)
        self.sources = ["youtube", "folder", "manual"]
        for i, (key, name) in enumerate((("youtube", "Playlist"), ("folder", "Course folder"), ("manual", "Book / other"))):
            b = button(t(name), "seg")
            b.setCheckable(True)
            b.setChecked(key == src)
            b.setEnabled(item is None or key == src)
            self.kind_group.addButton(b, i)
            sh.addWidget(b)
        self.v.addWidget(seg)

        self.stack = QStackedWidget()
        yt = QWidget()
        f = QFormLayout(yt)
        self.url = QLineEdit(item["source_url"] if item and src == "youtube" else "")
        self.url.setPlaceholderText("https://…")
        f.addRow(t("Playlist link"), self.url)
        f.addRow("", label(t("A link to a video in the playlist also works (if it contains &list=)."), "small", wrap=True))
        self.stack.addWidget(yt)
        fo = QWidget()
        f = QFormLayout(fo)
        row = QHBoxLayout()
        self.folder = QLineEdit(item["source_url"] if item and src == "folder" else "")
        row.addWidget(self.folder, 1)
        row.addWidget(button(t("Choose…"), "plain", self.pick_folder))
        f.addRow(t("Course folder"), row)
        f.addRow("", label(t("Its videos and PDFs are listed in order and tracked as you open them."), "small", wrap=True))
        self.stack.addWidget(fo)
        ma = QWidget()
        f = QFormLayout(ma)
        self.kind = QComboBox()
        for k, n in KINDS:
            self.kind.addItem(t(n), k)
        self.unit = QComboBox()
        for u in UNITS:
            self.unit.addItem(t(u), u)
        self.total = QDoubleSpinBox()
        self.total.setRange(0, 1_000_000)
        self.total.setDecimals(0)
        self.done_box = QDoubleSpinBox()
        self.done_box.setRange(0, 1_000_000)
        self.done_box.setDecimals(0)
        frow = QHBoxLayout()
        self.book_file = QLineEdit(item["source_url"] if item and src == "manual" else "")
        frow.addWidget(self.book_file, 1)
        frow.addWidget(button(t("Choose…"), "plain", self.pick_file))
        f.addRow(t("File"), frow)
        f.addRow(t("Type"), self.kind)
        f.addRow(t("Unit"), self.unit)
        f.addRow(t("Total"), self.total)
        f.addRow(t("Current {u}", u=t("position")), self.done_box)
        self.stack.addWidget(ma)
        self.v.addWidget(self.stack)
        self.kind_group.idClicked.connect(self.switch)
        self.switch(self.sources.index(src))

        f = QFormLayout()
        self.title = QLineEdit(item["title"] if item and item["title"] != core.LOADING else "")
        self.title.setPlaceholderText(t("e.g. Physics 1, English Grammar"))
        f.addRow(t("Name"), self.title)
        self.has_exam = QCheckBox(t("Exam / due date"))
        self.exam = QDateTimeEdit()
        self.exam.setCalendarPopup(True)
        self.exam.setDisplayFormat("dd.MM.yyyy HH:mm")
        dl = core.parse_dl(item["deadline"]) if item and item.get("deadline") else None
        self.has_exam.setChecked(bool(dl))
        self.exam.setDateTime(QDateTime(QDate(dl.year, dl.month, dl.day), QTime(dl.hour, dl.minute)) if dl
                              else QDateTime.currentDateTime().addDays(14))
        self.exam.setEnabled(bool(dl))
        self.has_exam.toggled.connect(self.exam.setEnabled)
        er = QHBoxLayout()
        er.addWidget(self.has_exam)
        er.addWidget(self.exam, 1)
        f.addRow("", er)
        self.label_ = QLineEdit((item.get("deadline_label") or "") if item else "")
        self.label_.setPlaceholderText(t("e.g. Midterms"))
        f.addRow(t("Label"), self.label_)
        tgt = item.get("target") if item else None
        self.target = QLineEdit("" if tgt in (None, "") or (item and tgt == item.get("total")) else str(int(tgt)))
        self.target.setPlaceholderText(t("automatic if left empty"))
        f.addRow(t("Target before the exam"), self.target)
        self.priority = QComboBox()
        for k, n in PRIORITIES:
            self.priority.addItem(t(n), k)
        self.priority.setCurrentIndex(max(0, self.priority.findData(item.get("priority") or 2)) if item else 1)
        f.addRow(t("Priority"), self.priority)
        self.keywords = QLineEdit((item.get("keywords") or "") if item else "")
        self.keywords.setPlaceholderText(t("e.g. physics, optics, serway.pdf"))
        f.addRow(t("Auto-tracking keywords"), self.keywords)
        self.v.addLayout(f)
        if item and src == "manual":
            self.kind.setCurrentIndex(max(0, self.kind.findData(item["kind"])))
            self.unit.setCurrentIndex(max(0, self.unit.findData(item["unit"])))
            self.total.setValue(item["total"] or 0)
            self.done_box.setValue(item["done"] or 0)
        self.buttons(t("Save"))

    def switch(self, i):
        from PySide6.QtWidgets import QSizePolicy
        for k in range(self.stack.count()):
            self.stack.widget(k).setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred if k == i else QSizePolicy.Ignored)
        self.stack.setCurrentIndex(i)
        self.adjustSize()

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, t("Choose a folder"),
                                             self.folder.text() or core.get_setting("courses_dir", core.DEFAULT_COURSES))
        if d:
            self.folder.setText(os.path.normpath(d))
            if not self.title.text():
                self.title.setText(os.path.basename(d))

    def pick_file(self):
        start = os.path.dirname(self.book_file.text()) or core.get_setting("courses_dir", core.DEFAULT_COURSES)
        path, _ = QFileDialog.getOpenFileName(self, t("Choose a file"), start)
        if not path:
            return
        path = os.path.normpath(path)
        self.book_file.setText(path)
        if not self.title.text():
            self.title.setText(os.path.splitext(os.path.basename(path))[0])
        if path.lower().endswith(".pdf") and not self.total.value():
            try:
                import fitz
                with fitz.open(path) as d:
                    self.total.setValue(d.page_count)
                self.unit.setCurrentIndex(max(0, self.unit.findData("page")))
            except Exception:
                pass

    def save(self):
        src = self.sources[self.kind_group.checkedId()]
        data = {"source": src, "title": self.title.text().strip(), "deadline_label": self.label_.text().strip(),
                "priority": self.priority.currentData(), "keywords": self.keywords.text().strip(),
                "deadline": self.exam.dateTime().toString("yyyy-MM-ddTHH:mm") if self.has_exam.isChecked() else "",
                "target": self.target.text().strip()}
        if data["target"] and not re.fullmatch(r"\d+(\.\d+)?", data["target"]):
            raise ValueError(t("Example: 1-80"))
        if src == "youtube":
            url = self.url.text().strip()
            if not re.match(r"https?://\S+\.\S+", url):
                raise ValueError(t("Enter a valid playlist link"))
            data["source_url"] = url
        elif src == "folder":
            path = self.folder.text().strip().strip('"')
            if not os.path.isdir(path):
                raise ValueError("Folder not found: " + path)
            data["source_url"] = path
        else:
            if not data["title"]:
                raise ValueError(t("Title and date are required"))
            path = self.book_file.text().strip().strip('"')
            if path and not os.path.isfile(path):
                raise ValueError(t("File not found: {p}", p=path))
            data.update(kind=self.kind.currentData(), unit=self.unit.currentData() or "page", total=self.total.value(),
                        done=self.done_box.value(), source_url=path)
        self.result_item = core.save_item(data, self.item["id"] if self.item else None)


class LogDialog(Base):
    def __init__(self, parent, item, seconds=0):
        super().__init__(parent, t("Log progress"))
        self.item, self.seconds = item, seconds
        f = QFormLayout()
        self.pos = QDoubleSpinBox()
        self.pos.setRange(0, 1_000_000)
        self.pos.setDecimals(0)
        self.pos.setValue(item["done"] or 0)
        if item["source"] == "manual":
            f.addRow(t("Current {u}", u=t(item["unit"] or "position")), self.pos)
        self.text = QLineEdit()
        self.text.setPlaceholderText(t("e.g. page 112, middle of the optics chapter"))
        f.addRow(t("Where did you stop / what did you do?"), self.text)
        if seconds:
            f.addRow(t("Duration"), label(t("{m} min", m=max(1, seconds // 60))))
        self.v.addLayout(f)
        self.buttons(t("Save"))

    def save(self):
        data = {"text": self.text.text(), "seconds": self.seconds}
        if self.item["source"] == "manual":
            data["done"] = self.pos.value()
        core.add_log(self.item["id"], data)


class EventDialog(Base):
    def __init__(self, parent, event=None):
        super().__init__(parent, t("Edit event") if event else t("New event"))
        self.event = event
        f = QFormLayout()
        self.title = QLineEdit(event["title"] if event else "")
        self.title.setPlaceholderText(t("e.g. Midterms"))
        f.addRow(t("Title"), self.title)
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("dd.MM.yyyy")
        self.start.setDate(QDate.fromString(event["start"], "yyyy-MM-dd") if event else QDate.currentDate())
        f.addRow(t("Start"), self.start)
        self.has_end = QCheckBox(t("End (if a range)"))
        self.end = QDateEdit()
        self.end.setCalendarPopup(True)
        self.end.setDisplayFormat("dd.MM.yyyy")
        has_end = bool(event and event.get("end"))
        self.has_end.setChecked(has_end)
        self.end.setEnabled(has_end)
        self.end.setDate(QDate.fromString(event["end"], "yyyy-MM-dd") if has_end else self.start.date())
        self.has_end.toggled.connect(self.end.setEnabled)
        er = QHBoxLayout()
        er.addWidget(self.has_end)
        er.addWidget(self.end, 1)
        f.addRow("", er)
        self.kind = QComboBox()
        for k, n in EVENT_KINDS:
            self.kind.addItem(t(n), k)
        if event:
            self.kind.setCurrentIndex(max(0, self.kind.findData(event.get("kind"))))
        f.addRow(t("Type"), self.kind)
        self.note = QLineEdit((event.get("note") or "") if event else "")
        self.note.setPlaceholderText(t("time, room"))
        f.addRow(t("Note (time, room…)"), self.note)
        self.v.addLayout(f)
        extra = None
        if event:
            extra = button(t("Delete"), "plain", self.delete)
            extra.setStyleSheet("QPushButton{color:#d70015}")
        self.buttons(t("Save"), extra)

    def delete(self):
        if ask(self, t("Delete") + "?"):
            core.event_delete(self.event["id"])
            self.accept()

    def save(self):
        e = {"title": self.title.text(), "start": self.start.date().toString("yyyy-MM-dd"),
             "end": self.end.date().toString("yyyy-MM-dd") if self.has_end.isChecked() else "",
             "kind": self.kind.currentData(), "note": self.note.text()}
        if not e["title"].strip():
            raise ValueError(t("Title and date are required"))
        if self.event:
            core.event_update(self.event["id"], e)
        else:
            core.events_save(e)


class ReminderDialog(Base):
    def __init__(self, parent):
        super().__init__(parent, t("New reminder"))
        f = QFormLayout()
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("dd.MM.yyyy  HH:mm")
        self.when.setMinimumDateTime(QDateTime.currentDateTime())
        f.addRow(t("Date and time"), self.when)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(t("e.g. Revise chapter 4 before the lab"))
        self.note.setFixedHeight(110)
        f.addRow(t("Note"), self.note)
        self.v.addLayout(f)
        self.buttons(t("Save"))
        self.note.setFocus()

    def save(self):
        core.reminder_add(self.when.dateTime().toSecsSinceEpoch(), self.note.toPlainText())


class PasteDialog(Base):
    def __init__(self, parent):
        super().__init__(parent, t("Paste calendar text"))
        self.v.addWidget(label(t("Paste the lines you copied from the PDF or the university website. Each line should have an event and its date."), "small", wrap=True))
        self.text = QPlainTextEdit()
        self.text.setMinimumHeight(260)
        self.v.addWidget(self.text)
        self.buttons(t("Find dates"))

    def save(self):
        self.parsed = core.calendar_import.parse_text(self.text.toPlainText(), core.lang())


class ReviewDialog(Base):
    def __init__(self, parent, parsed, source):
        super().__init__(parent, t("{n} events found", n=len(parsed["events"])))
        self.source = source
        self.setMinimumSize(760, 560)
        self.v.addWidget(label(t("Check before saving; fix or untick anything wrong."), "small"))
        self.table = QTableWidget(len(parsed["events"]), 5)
        self.table.setHorizontalHeaderLabels(["", t("Start"), t("End (optional)"), t("Event"), t("Type")])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.rows = []
        for r, e in enumerate(parsed["events"]):
            chk = QTableWidgetItem()
            chk.setCheckState(Qt.Checked)
            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, QTableWidgetItem(e.get("start", "")))
            self.table.setItem(r, 2, QTableWidgetItem(e.get("end") or ""))
            self.table.setItem(r, 3, QTableWidgetItem(e.get("title", "")))
            cb = QComboBox()
            for k, n in EVENT_KINDS:
                cb.addItem(t(n), k)
            cb.setCurrentIndex(max(0, cb.findData(e.get("kind"))))
            self.table.setCellWidget(r, 4, cb)
            self.rows.append((e, cb))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.v.addWidget(self.table, 1)
        self.replace = QCheckBox(t("Replace events previously imported from this file"))
        self.replace.setChecked(True)
        self.v.addWidget(self.replace)
        self.buttons(t("Save {n} events", n=len(parsed["events"])))

    def save(self):
        out = []
        for r, (e, cb) in enumerate(self.rows):
            if self.table.item(r, 0).checkState() != Qt.Checked:
                continue
            out.append({"title": self.table.item(r, 3).text(), "start": self.table.item(r, 1).text(),
                        "end": self.table.item(r, 2).text(), "kind": cb.currentData(), "note": e.get("note", "")})
        self.added = core.events_save({"events": out, "source": self.source, "replace": self.replace.isChecked()})["added"]


class PasswordDialog(Base):
    def __init__(self, parent):
        has = core.lock_has()
        super().__init__(parent, t("Change lock password") if has else t("Set lock password"))
        f = QFormLayout()
        self.old = QLineEdit()
        self.old.setEchoMode(QLineEdit.Password)
        if has:
            f.addRow(t("Current password"), self.old)
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.Password)
        self.new.setPlaceholderText(t("New password"))
        f.addRow(t("Password"), self.new)
        self.rep = QLineEdit()
        self.rep.setEchoMode(QLineEdit.Password)
        f.addRow(t("Repeat new password"), self.rep)
        self.v.addLayout(f)
        self.v.addWidget(label(t("When the screen is locked it only opens with this password. Restarting the computer removes the lock."), "small", wrap=True))
        self.buttons(t("Save"))

    def save(self):
        if self.new.text() != self.rep.text():
            raise ValueError(t("Passwords do not match"))
        core.lock_set_password(self.old.text(), self.new.text())


class AppPicker(Base):
    def __init__(self, parent):
        super().__init__(parent, t("Choose an app to track"))
        from PySide6.QtCore import QFileInfo, QSize
        from PySide6.QtWidgets import QFileIconProvider, QListWidget, QListWidgetItem
        self.setMinimumSize(520, 600)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search apps"))
        self.search.textChanged.connect(self.filter)
        self.v.addWidget(self.search)
        self.list = QListWidget()
        self.list.setIconSize(QSize(28, 28))
        self.list.setStyleSheet("QListWidget{border-radius:8px;font-size:13px}QListWidget::item{padding:6px}")
        icons = QFileIconProvider()
        chosen = {a["path"].lower() for a in core.resume_apps()}
        for a in core.installed_apps():
            if a["path"].lower() in chosen:
                continue
            text = a["name"] + ("\n" + a["publisher"] if a.get("publisher") else "")
            li = QListWidgetItem(icons.icon(QFileInfo(a["path"])), text)
            li.setData(Qt.UserRole, a)
            self.list.addItem(li)
        self.list.itemDoubleClicked.connect(lambda _: self.accept_clicked())
        self.v.addWidget(self.list, 1)
        self.v.addWidget(label(t("Not in the list? Choose the program file or its shortcut."), "small", wrap=True))
        self.buttons(t("Add"), button(t("Browse…"), "plain", self.browse))
        self.picked = None

    def filter(self, text):
        q = text.strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(q) and q not in it.text().lower())

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Add an app"), os.environ.get("ProgramFiles", "C:/"),
                                              "Programs (*.exe *.lnk)")
        if path:
            path = os.path.normpath(path)
            self.picked = {"name": os.path.splitext(os.path.basename(path))[0], "path": path}
            self.accept_clicked()

    def save(self):
        if self.picked is None:
            it = self.list.currentItem()
            if it is None or it.isHidden():
                raise ValueError(t("Choose an app from the list"))
            self.picked = it.data(Qt.UserRole)
        core.resume_app_add(self.picked["name"], self.picked["path"])


class RenameDialog(Base):
    def __init__(self, parent, item):
        super().__init__(parent, t("Rename"))
        self.item = item
        self.name = QLineEdit(item["title"])
        self.name.selectAll()
        self.v.addWidget(self.name)
        self.buttons(t("Save"))
        self.name.setFocus()

    def save(self):
        core.rename_item(self.item["id"], self.name.text())


def change_cover(parent, item):
    from PySide6.QtWidgets import QFileDialog
    start = core.get_setting("cover_dir", "") or os.path.expanduser("~/Pictures")
    path, _ = QFileDialog.getOpenFileName(parent, t("Choose a cover image"), start,
                                          t("Images") + " (*.png *.jpg *.jpeg *.gif *.webp)")
    if not path:
        return False
    try:
        core.set_cover(item["id"], path)
        core.set_setting("cover_dir", os.path.dirname(path))
        return True
    except (ValueError, OSError) as e:
        error(parent, e)
        return False


def course_menu(parent, window, item, on_change, details=True):
    from PySide6.QtGui import QCursor
    build_course_menu(parent, window, item, on_change, details).exec(QCursor.pos())


def build_course_menu(parent, window, item, on_change, details=True):
    from PySide6.QtWidgets import QMenu

    def rename():
        if RenameDialog(parent, item).exec():
            on_change()

    def edit():
        if CourseDialog(parent, item).exec():
            on_change()

    def cover():
        if change_cover(parent, item):
            on_change()

    def uncover():
        core.clear_cover(item["id"])
        on_change()

    def delete():
        if ask(parent, t("Delete this course and all its notes?") + "\n\n" + item["title"]):
            core.delete_item(item["id"])
            on_change(deleted=True)

    m = QMenu(parent)
    if details:
        m.addAction(t("Open"), lambda: window.open_detail(item["id"]))
        m.addSeparator()
    m.addAction(t("Rename…"), rename)
    m.addAction(t("Edit…"), edit)
    m.addSeparator()
    m.addAction(t("Change cover image…"), cover)
    if item.get("custom_cover"):
        m.addAction(t("Remove cover image"), uncover)
    if item["source"] == "folder" and os.path.isdir(item.get("source_url") or ""):
        m.addSeparator()
        m.addAction(t("Open folder"), lambda: os.startfile(item["source_url"]))
    elif item["source"] == "youtube" and item.get("source_url"):
        m.addSeparator()
        m.addAction(t("Open in browser"), lambda: __import__("webbrowser").open(item["source_url"]))
    m.addSeparator()
    m.addAction(t("Delete"), delete)
    return m


class ExcludePicker(Base):

    def __init__(self, parent):
        super().__init__(parent, t("Add apps to exclude"))
        from PySide6.QtCore import QFileInfo, QSize
        from PySide6.QtWidgets import QAbstractItemView, QFileIconProvider, QListWidget, QListWidgetItem
        from remindme.ui.i18n import duration
        self.setMinimumSize(520, 620)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search apps"))
        self.search.textChanged.connect(self.filter)
        self.v.addWidget(self.search)
        self.list = QListWidget()
        self.list.setIconSize(QSize(24, 24))
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setStyleSheet("QListWidget{border-radius:8px;font-size:13px}QListWidget::item{padding:5px}")
        excluded = {core.norm(x) for x in core.ignore_list()}

        def header(text):
            h = QListWidgetItem(text)
            h.setFlags(Qt.NoItemFlags)
            f = h.font()
            f.setBold(True)
            h.setFont(f)
            self.list.addItem(h)

        recent = [r for r in core.recent_processes() if core.norm(r["process"]) not in excluded]
        if recent:
            header(t("Recently used"))
            for r in recent:
                li = QListWidgetItem(f"{r['process']}   ·   {duration(r['secs'])}")
                li.setData(Qt.UserRole, r["process"])
                self.list.addItem(li)
        header(t("Installed apps"))
        icons = QFileIconProvider()
        shown = {core.norm(r["process"]) for r in recent}
        for a in sorted(core.app_map(wait=True).values(), key=lambda a: a["name"].lower()):
            proc = os.path.basename(a["path"])
            if core.norm(proc) in excluded or core.norm(proc) in shown:
                continue
            li = QListWidgetItem(icons.icon(QFileInfo(a["path"])), f"{a['name']}   ·   {proc}")
            li.setData(Qt.UserRole, proc)
            self.list.addItem(li)
        self.list.itemDoubleClicked.connect(lambda _: self.accept_clicked())
        self.v.addWidget(self.list, 1)
        self.v.addWidget(label(t("You can select several with Ctrl. Not in the list? Choose the program file or its shortcut."),
                               "small", wrap=True))
        self.buttons(t("Add"), button(t("Browse…"), "plain", self.browse))
        self.picked = []

    def filter(self, text):
        q = text.strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.flags() != Qt.NoItemFlags:
                it.setHidden(bool(q) and q not in it.text().lower())

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Choose a program"), os.environ.get("ProgramFiles", "C:/"),
                                              t("Programs") + " (*.exe *.lnk)")
        if path:
            self.picked = [core.process_name(os.path.normpath(path))]
            self.accept_clicked()

    def save(self):
        if not self.picked:
            self.picked = [it.data(Qt.UserRole) for it in self.list.selectedItems() if not it.isHidden()]
        if not self.picked:
            raise ValueError(t("Choose an app from the list"))
        for name in self.picked:
            core.ignore_add(name)
