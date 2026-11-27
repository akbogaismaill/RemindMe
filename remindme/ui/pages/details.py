import os
from datetime import date, datetime, timedelta

from PySide6.QtCore import QLocale, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QGridLayout, QLabel, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget)

from remindme import core
from remindme.ui import theme
from remindme.ui.dialogs import (CourseDialog, EventDialog, LogDialog, PasteDialog, ReviewDialog, ask, error)
from remindme.ui.i18n import duration, locale_name, num, pct, t, tn, unit
from remindme.ui.pages.general import Page, in_days, where_text
from remindme.ui.widgets import Card, Clickable, Cover, button, label, progress, section

KIND_NAMES = {"lesson": "Lesson / book", "course": "Online course", "video": "Video", "other": "Other"}
EV_NAMES = {"exam": "Exam", "holiday": "Holiday", "registration": "Registration", "term": "Term", "other": "Other"}


def seg(options, current, slot):
    box = QWidget()
    box.setObjectName("segbox")
    box.setAttribute(Qt.WA_StyledBackground, True)
    h = QHBoxLayout(box)
    h.setContentsMargins(2, 2, 2, 2)
    grp = QButtonGroup(box)
    for key, name in options:
        b = button(name, "seg", lambda _=False, k=key: slot(k))
        b.setCheckable(True)
        b.setChecked(key == current)
        grp.addButton(b)
        h.addWidget(b)
    return box


def fmt_day(d):
    return QLocale(locale_name()).toString(d, "d MMMM yyyy dddd")


def fmt_ts(ts, fmt="d MMM HH:mm"):
    from PySide6.QtCore import QDateTime
    return QLocale(locale_name()).toString(QDateTime.fromSecsSinceEpoch(int(ts)), fmt)


class DetailPage(Page):
    def __init__(self, window):
        super().__init__(window)
        self.iid = None
        self.filter = "all"
        self.show_hidden = False

    def sort_mode(self):
        v = core.get_setting(f"sort:{self.iid}", "order")
        key, _, rev = v.partition(":")
        return key or "order", rev == "rev"

    def set_sort(self, key=None, rev=None):
        k, r = self.sort_mode()
        k = k if key is None else key
        r = r if rev is None else rev
        core.set_setting(f"sort:{self.iid}", k + (":rev" if r else ""))
        self.refresh()

    def copy_list(self, parts):
        from PySide6.QtWidgets import QApplication
        lines = [f"{p['idx']}. {p['title']}" + (f" ({core.mmss(p['duration'])})" if p.get("duration") else "") for p in parts]
        QApplication.clipboard().setText(chr(10).join(lines))
        self.window.toast(t("{n} items copied", n=len(lines)))

    def open(self, iid):
        self.iid = iid
        self.filter = "all"
        self.refresh()

    def refresh(self):
        it = core.get_item(self.iid) if self.iid else None
        v = self.reset()
        v.addWidget(button("‹ " + t("Back"), "link", self.window.back), 0, Qt.AlignLeft)
        if not it:
            v.addWidget(label(t("No results"), "sub"))
            v.addStretch(1)
            return
        self.item = it
        head = QHBoxLayout()
        head.setSpacing(26)
        cov = Cover(it, 200, 14)
        cov.setToolTip(t("Right-click to change the cover image"))
        cov.setContextMenuPolicy(Qt.CustomContextMenu)
        cov.customContextMenuRequested.connect(lambda _p: self.more())
        head.addWidget(cov, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        kind = t("YouTube playlist") if it["source"] == "youtube" else t("Course folder") if it["source"] == "folder" else t(KIND_NAMES.get(it["kind"], "Other"))
        k = label(kind)
        k.setStyleSheet(f"color:{theme.ACCENT};font-weight:600;font-size:13px")
        col.addWidget(k)
        col.addWidget(label(it["title"], "h1", wrap=True))
        bits = []
        if core.is_auto(it):
            bits.append(tn(it.get("file_count") or 0, "{n} video", "{n} videos") if it["source"] == "youtube" else tn(it.get("file_count") or 0, "{n} file", "{n} files"))
        elif it["total"]:
            bits.append(f"{num(it['total'])} {unit(it['unit'])}")
        if it["time"]:
            bits.append(t("{d} studied", d=duration(it["time"])))
        col.addWidget(label(" · ".join(bits), "sub"))
        if it["total"]:
            pb = progress(it["pct"])
            pb.setMaximumWidth(420)
            col.addWidget(pb)
            line = f"{num(it['done'])} / {num(it['total'])} {unit(it['unit'])} {t('done')} · {pct(it['pct'])}"
            if it["days_left"] and it["days_left"] > 0:
                line += f" · {it['deadline_label'] or t('Exam')} " + tn(int(-(-it['days_left'] // 1)), "{n} day left", "{n} days left")
                if it["per_day"] and it["remain"] > 0:
                    line += " · " + t("{n} {u} per day", n=int(-(-it["per_day"] // 1)), u=unit(it["unit"]))
            col.addWidget(label(line, "small"))
        col.addWidget(label(where_text(it), "small", wrap=True))
        if it.get("missing"):
            ml = label(t("This course's folder was not found: {p}", p=it["source_url"]) + "\n" +
                       t("Choose its new location with Edit, or delete the course."), "small", wrap=True)
            ml.setStyleSheet("color:#d70015")
            col.addWidget(ml)
        row = QHBoxLayout()
        if not it.get("missing"):
            row.addWidget(button(t("Continue"), "primary", lambda: self.window.resume(it)))
        if it["source"] == "manual":
            row.addWidget(button(t("Log progress"), "plain", self.log))
        if core.is_auto(it):
            row.addWidget(button(t("Refresh"), "plain", self.resync))
        if it["source"] == "folder":
            row.addWidget(button(t("Open folder"), "plain", lambda: os.startfile(it["source_url"]) if os.path.isdir(it["source_url"]) else None))
        row.addWidget(button(t("Edit"), "plain", self.edit))
        dl = button(t("Delete"), "plain", self.delete)
        dl.setStyleSheet("QPushButton{color:#d70015}")
        row.addWidget(dl)
        mb = button("⋯", "plain", self.more)
        mb.setToolTip(t("More: rename, cover image…"))
        row.addWidget(mb)
        row.addStretch(1)
        col.addSpacing(6)
        col.addLayout(row)
        col.addStretch(1)
        head.addLayout(col, 1)
        v.addSpacing(8)
        v.addLayout(head)
        if core.is_auto(it):
            self.parts_section(v, it)
        self.notes_section(v, it)
        logs = core.logs_of(it["id"])
        if logs:
            v.addWidget(section(t("Progress notes")))
            for lg in logs[:30]:
                r = Clickable("row")
                h = QHBoxLayout(r)
                h.setContentsMargins(10, 6, 10, 6)
                txt = lg["text"] or (f"{num(lg['done'])} {unit(it['unit'])}" if lg["done"] is not None else "")
                if lg["seconds"]:
                    txt = (txt + " · " if txt else "") + duration(lg["seconds"])
                h.addWidget(label(txt or "—"), 1)
                h.addWidget(label(fmt_ts(lg["ts"]), "small"))
                r.setContextMenuPolicy(Qt.CustomContextMenu)
                r.customContextMenuRequested.connect(lambda _p, lid=lg["id"]: self.log_menu(lid))
                v.addWidget(r)
        v.addStretch(1)

    def parts_section(self, v, it):
        parts = core.parts_of(it["id"])
        visible = [p for p in parts if self.show_hidden or not p["hidden"]]
        done = sum(1 for p in parts if p["status"] >= 2 and not p["hidden"])
        note = f"{done} / {len([p for p in parts if not p['hidden']])} {t('done')}"
        live = [p for p in parts if not p["hidden"]]
        total_sec = sum(p["duration"] or 0 for p in live)
        if total_sec:
            left = sum(max(0, (p["duration"] or 0) - (p["watched"] or 0)) for p in live if p["status"] < 2)
            note += f" · {t('Total')}: {duration(total_sec)} · {t('Remaining')}: {duration(left)}"
        v.addWidget(section(t("Videos") if it["source"] == "youtube" else t("Files"), note))
        bar = QHBoxLayout()
        bar.addWidget(seg([("all", t("All")), ("todo", t("Not done")), ("started", t("Started")), ("done", t("Done"))], self.filter, self.set_filter))
        bar.addSpacing(12)
        bar.addWidget(label(t("Sort"), "small"))
        skey, srev = self.sort_mode()
        opts = [("order", t("Playlist order") if it["source"] == "youtube" else t("Order")), ("az", t("A → Z")), ("za", t("Z → A"))]
        if it["source"] == "youtube":
            opts += [("long", t("Longest first")), ("short", t("Shortest first"))]
        else:
            opts += [("new", t("Newest first")), ("old", t("Oldest first"))]
        sc = QComboBox()
        for k, name in opts:
            sc.addItem(name, k)
        sc.setCurrentIndex(max(0, sc.findData(skey)))
        sc.currentIndexChanged.connect(lambda _i, c=sc: self.set_sort(key=c.currentData()))
        bar.addWidget(sc)
        rb = button("⇅", "plain", lambda: self.set_sort(rev=not srev))
        rb.setToolTip(t("Reverse sort order"))
        rb.setCheckable(True)
        rb.setChecked(srev)
        bar.addWidget(rb)
        bar.addStretch(1)
        hid = QCheckBox(t("Show hidden"))
        hid.setChecked(self.show_hidden)
        hid.toggled.connect(self.set_hidden)
        bar.addWidget(hid)
        bar.addSpacing(8)
        copy_btn = button(t("Copy list"), "plain", lambda: self.copy_list(self._shown))
        bar.addWidget(copy_btn)
        v.addLayout(bar)
        v.addSpacing(6)
        flt = {"todo": lambda p: p["status"] < 2, "started": lambda p: p["status"] == 1, "done": lambda p: p["status"] >= 2}.get(self.filter, lambda p: True)
        shown = [p for p in visible if flt(p)]
        big = 10 ** 9
        keyf = {"az": lambda p: core.natural_key(p["title"] or ""),
                "za": lambda p: core.natural_key(p["title"] or ""),
                "long": lambda p: -(p["duration"] or -1),
                "short": lambda p: p["duration"] if p["duration"] else big,
                "new": lambda p: -(p.get("mtime") or 0),
                "old": lambda p: p.get("mtime") or big}.get(skey, lambda p: p["idx"])
        shown.sort(key=keyf, reverse=(skey == "za"))
        if srev:
            shown.reverse()
        self._shown = shown
        copy_btn.setEnabled(bool(shown))
        if not shown:
            v.addWidget(label(t("No files match this filter") if it["source"] == "folder" else t("No videos match this filter"), "sub"))
        nxt = (it.get("next_part") or {}).get("id")
        for p in shown[:600]:
            r = Clickable("row")
            r.clicked.connect(lambda pid=p["id"]: self.open_part(pid))
            h = QHBoxLayout(r)
            h.setContentsMargins(10, 6, 10, 6)
            h.setSpacing(12)
            ck = button("", "check")
            ck.setFixedSize(24, 24)
            ck.setToolTip(t("Mark as not done") if p["status"] >= 2 else t("Mark as done"))
            ck.setIcon(theme.icon("check", "white" if p["status"] >= 2 else "#c7c7cc", 14))
            ck.setStyleSheet(f"QPushButton{{border-radius:12px;border:{'none' if p['status'] >= 2 else '1.5px solid #c7c7cc'};background:{theme.ACCENT if p['status'] >= 2 else 'transparent'}}}")
            ck.clicked.connect(lambda _=False, pp=p: self.toggle(pp))
            h.addWidget(ck)
            idx = label(str(p["idx"]), "small")
            idx.setFixedWidth(30)
            h.addWidget(idx)
            title = label(p["title"])
            if p["id"] == nxt:
                title.setStyleSheet(f"color:{theme.ACCENT};font-weight:600")
            elif p["hidden"]:
                title.setStyleSheet(f"color:{theme.MUTED}")
            h.addWidget(title, 1)
            extra = ""
            if p["id"] == nxt:
                extra = t("Up next")
            elif p["status"] == 1:
                extra = t("Started")
            if p.get("duration"):
                extra = (extra + " · " if extra else "") + core.mmss(p["duration"])
            if extra:
                h.addWidget(label(extra, "small"))
            r.setContextMenuPolicy(Qt.CustomContextMenu)
            r.customContextMenuRequested.connect(lambda _p, pp=p: self.part_menu(pp))
            v.addWidget(r)

    def notes_section(self, v, it):
        notes = core.notes_list(it["id"])
        s = section(t("Notes"))
        s.layout().addWidget(button(t("Add note"), "plain", lambda: self.window.new_note(it["id"])))
        v.addWidget(s)
        if not notes:
            v.addWidget(label(t("No notes for this course."), "sub"))
        for n in notes:
            r = Clickable("row")
            r.clicked.connect(lambda nid=n["id"]: self.window.open_note(nid))
            h = QHBoxLayout(r)
            h.setContentsMargins(10, 6, 10, 6)
            first = (n["title"] or n["body"] or "").strip().splitlines()
            h.addWidget(label(first[0] if first else t("New note")), 1)
            h.addWidget(label(fmt_ts(n["updated"]), "small"))
            v.addWidget(r)

    def set_filter(self, k):
        self.filter = k
        self.refresh()

    def set_hidden(self, on):
        self.show_hidden = on
        self.refresh()

    def open_part(self, pid):
        try:
            self.window.open_part(pid)
        except Exception as e:
            error(self, e)
        QTimer.singleShot(800, self.refresh)

    def toggle(self, p):
        core.set_part(p["id"], status=0 if p["status"] >= 2 else 2)
        self.window.reload(refresh_page=False)
        self.refresh()

    def part_menu(self, p):
        m = QMenu(self)
        m.addAction(t("Mark as not done") if p["status"] >= 2 else t("Mark as done"), lambda: self.toggle(p))
        m.addAction(t("Mark everything from 1 up to here as done"), lambda: self.upto(p))
        m.addAction(t("Show") if p["hidden"] else t("Hide"), lambda: (core.set_part(p["id"], hidden=not p["hidden"]), self.refresh()))
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())

    def upto(self, p):
        if ask(self, t("Mark items 1 to {n} as done?", n=p["idx"])):
            core.bulk_parts(self.iid, {"upto": p["idx"], "status": 2})
            self.window.reload(refresh_page=False)
            self.refresh()

    def log_menu(self, lid):
        m = QMenu(self)
        m.addAction(t("Delete record"), lambda: (core.delete_log(lid), self.refresh()))
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())

    def log(self):
        if LogDialog(self, self.item).exec():
            self.window.reload(refresh_page=False)
            self.refresh()

    def resync(self):
        core.resync(self.iid)
        self.window.toast(t("Refreshing list…"))
        QTimer.singleShot(4000, self.refresh)

    def edit(self):
        if CourseDialog(self, self.item).exec():
            self.window.reload(refresh_page=False)
            self.refresh()

    def more(self):
        from remindme.ui.dialogs import course_menu

        def changed(deleted=False):
            self.window.reload(refresh_page=False)
            if deleted:
                self.window.back()
            else:
                self.refresh()
        course_menu(self, self.window, self.item, changed, details=False)

    def delete(self):
        if ask(self, t("Delete this course and all its notes?")):
            core.delete_item(self.iid)
            self.window.reload(refresh_page=False)
            self.window.back()


class NotesPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.body = True
        self.current = None
        self.loading = False
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        split = QSplitter()
        h.addWidget(split)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(24, 26, 12, 16)
        self.title_label = label(t("Notes"), "h1")
        lv.addWidget(self.title_label)
        self.new_btn = button(t("New note"), "primary", lambda: self.new())
        lv.addWidget(self.new_btn, 0, Qt.AlignLeft)
        self.list = QListWidget()
        self.list.setStyleSheet("QListWidget{border:none;background:transparent;font-size:13px}QListWidget::item{padding:8px;border-radius:8px}")
        self.list.currentItemChanged.connect(self.pick)
        lv.addWidget(self.list, 1)
        split.addWidget(left)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(16, 26, 30, 16)
        top = QHBoxLayout()
        self.course = QComboBox()
        self.course.currentIndexChanged.connect(self.changed)
        top.addWidget(self.course, 1)
        self.del_btn = button(t("Delete note"), "plain", self.delete)
        top.addWidget(self.del_btn)
        rv.addLayout(top)
        self.title = QLineEdit()
        self.title.setStyleSheet("QLineEdit{border:none;font-size:22px;font-weight:700;background:transparent}")
        self.title.textChanged.connect(self.changed)
        rv.addWidget(self.title)
        self.text = QPlainTextEdit()
        self.text.setStyleSheet("QPlainTextEdit{border:none;font-size:14px;background:transparent}")
        self.text.textChanged.connect(self.changed)
        rv.addWidget(self.text, 1)
        self.saved = label("", "small")
        rv.addWidget(self.saved)
        split.addWidget(right)
        split.setSizes([300, 700])
        self.timer = QTimer(self, singleShot=True, interval=600, timeout=self.save)

    def refresh(self, select=None):
        self.title_label.setText(t("Notes"))
        self.new_btn.setText(t("New note"))
        self.del_btn.setText(t("Delete note"))
        self.title.setPlaceholderText(t("Title"))
        self.text.setPlaceholderText(t("Start writing…"))
        self.loading = True
        self.course.clear()
        self.course.addItem(t("General note"), None)
        for it in self.window.items:
            self.course.addItem(it["title"], it["id"])
        self.list.clear()
        notes = core.notes_list()
        target = select if select is not None else self.current
        for n in notes:
            first = (n["title"] or (n["body"] or "").strip().split("\n")[0] or t("New note"))[:60]
            li = QListWidgetItem(f"{first}\n{(n['item'] or t('General note'))} · {fmt_ts(n['updated'])}")
            li.setData(Qt.UserRole, n)
            self.list.addItem(li)
            if n["id"] == target:
                self.list.setCurrentItem(li)
        self.loading = False
        if self.list.currentItem() is None:
            self.show_note(None)
        else:
            self.show_note(self.list.currentItem().data(Qt.UserRole))

    def pick(self, cur, _prev):
        if self.loading or cur is None:
            return
        target = cur.data(Qt.UserRole)
        if self.drop_if_empty():

            self.refresh(select=target["id"])
            return
        self.save()
        self.show_note(target)

    def item_of(self, nid):
        for i in range(self.list.count()):
            li = self.list.item(i)
            d = li.data(Qt.UserRole)
            if d and d["id"] == nid:
                return li
        return None

    def drop_if_empty(self):
        if self.current and not self.title.text().strip() and not self.text.toPlainText().strip():
            self.timer.stop()
            core.delete_note(self.current)
            self.current = None
            return True
        return False

    def show_note(self, n):
        self.loading = True
        self.current = n["id"] if n else None
        enabled = n is not None
        for w in (self.title, self.text, self.course, self.del_btn):
            w.setEnabled(enabled)
        self.title.setText(n["title"] if n else "")
        self.text.setPlainText(n["body"] if n else "")
        self.course.setCurrentIndex(max(0, self.course.findData(n["item_id"])) if n else 0)
        self.saved.setText(t("Last saved {a}", a=fmt_ts(n["updated"])) if n else t("No notes yet."))
        self.loading = False

    def changed(self, *_):
        if not self.loading and self.current:
            self.timer.start()

    def save(self):
        self.timer.stop()
        if not self.current:
            return
        n = core.note_save({"title": self.title.text(), "body": self.text.toPlainText(), "item_id": self.course.currentData()}, self.current)
        self.saved.setText(t("Last saved {a}", a=fmt_ts(n["updated"])))
        li = self.item_of(n["id"])
        if li:
            first = (n["title"] or (n["body"] or "").strip().split("\n")[0] or t("New note"))[:60]
            li.setText(f"{first}\n{(n['item'] or t('General note'))} · {fmt_ts(n['updated'])}")
            li.setData(Qt.UserRole, n)

    def new(self, item_id=None):
        if not self.drop_if_empty():
            self.save()
        n = core.note_save({"item_id": item_id, "title": "", "body": ""})
        self.refresh(select=n["id"])
        self.title.setFocus()

    def delete(self):
        if self.current and ask(self, t("Delete this note?")):
            core.delete_note(self.current)
            self.current = None
            self.refresh()


class SearchPage(Page):
    def __init__(self, window):
        super().__init__(window)
        self.query = ""

    def refresh(self):
        v = self.reset()
        v.addWidget(label(t("Search"), "h1"))
        if not self.query:
            v.addWidget(label(t("Type a course name or topic to see where you left off."), "sub"))
            v.addStretch(1)
            return
        r = core.search(self.query)
        if not any(r.values()):
            v.addWidget(label(t("No results"), "sub"))
        by_id = {i["id"]: i for i in self.window.items}
        if r["items"]:
            v.addWidget(section(t("Courses")))
            for i in r["items"]:
                it = by_id.get(i["id"])
                row = Clickable("row")
                row.clicked.connect(lambda iid=i["id"]: self.window.open_detail(iid))
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                if it:
                    h.addWidget(Cover(it, 36, 7))
                h.addWidget(label(i["title"], "rowTitle"))
                h.addWidget(label(where_text(it) if it else "", "small"), 1)
                v.addWidget(row)
        if r["parts"]:
            v.addWidget(section(t("Videos and files")))
            for p in r["parts"]:
                row = Clickable("row")
                row.clicked.connect(lambda pid=p["id"]: self.window.open_part(pid))
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                h.addWidget(label(f"{p['idx']}. {p['title']}"), 1)
                h.addWidget(label(p["item"], "small"))
                v.addWidget(row)
        if r["notes"]:
            v.addWidget(section(t("Notebook")))
            for n in r["notes"]:
                row = Clickable("row")
                row.clicked.connect(lambda nid=n["id"]: self.window.open_note(nid))
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                h.addWidget(label((n["title"] or (n["body"] or "")[:80]).strip()), 1)
                h.addWidget(label(n["item"] or t("General note"), "small"))
                v.addWidget(row)
        if r["logs"]:
            v.addWidget(section(t("Progress notes")))
            for lg in r["logs"]:
                row = Clickable("row")
                row.clicked.connect(lambda iid=lg["item_id"]: self.window.open_detail(iid))
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                h.addWidget(label(lg["text"]), 1)
                h.addWidget(label(f"{lg['item']} · {fmt_ts(lg['ts'])}", "small"))
                v.addWidget(row)
        if r["activity"]:
            v.addWidget(section(t("Watched / opened")))
            for a in r["activity"]:
                row = QWidget()
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 6, 10, 6)
                h.addWidget(label(a["clean"]), 1)
                h.addWidget(label(f"{duration(a['dur'])} · {fmt_ts(a['end'])}", "small"))
                v.addWidget(row)
        v.addStretch(1)


class AppBars(QWidget):
    ROW, BAR, NAME_W, MAX_ROWS = 30, 12, 160, 10

    def __init__(self, apps, on_click):
        super().__init__()
        apps = sorted(apps, key=lambda a: -a[1])
        if len(apps) > self.MAX_ROWS:
            rest = sum(s for _n, s in apps[self.MAX_ROWS - 1:])
            apps = apps[:self.MAX_ROWS - 1] + [(None, rest)]
        self.apps, self.on_click = apps, on_click
        self.total = sum(s for _n, s in apps) or 1
        self.hover = -1
        self.setMouseTracking(True)
        self.setFixedHeight(len(apps) * self.ROW)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(400, len(self.apps) * self.ROW)

    def minimumSizeHint(self):
        return self.sizeHint()

    def name(self, n):
        return t("Other apps") if n is None else n.replace(".exe", "")

    def geom(self):
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(self.font())
        val_w = max(fm.horizontalAdvance(duration(s)) for _n, s in self.apps) + 12
        x0 = self.NAME_W
        return x0, max(40, self.width() - x0 - val_w)

    def row_at(self, y):
        i = int(y // self.ROW)
        return i if 0 <= i < len(self.apps) else -1

    def mouseMoveEvent(self, e):
        i = self.row_at(e.position().y())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 and self.apps[i][0] else Qt.ArrowCursor)
            self.update()
        if i >= 0:
            n, s = self.apps[i]
            from PySide6.QtWidgets import QToolTip
            QToolTip.showText(e.globalPosition().toPoint(),
                              self.name(n) + chr(10) + f"{duration(s)} · %{round(100 * s / self.total)}", self)

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mouseReleaseEvent(self, e):
        i = self.row_at(e.position().y())
        if e.button() in (Qt.LeftButton, Qt.RightButton) and i >= 0 and self.apps[i][0]:
            self.on_click(self.apps[i][0])

    def paintEvent(self, _):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QFontMetrics, QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, w = self.geom()
        top = max(s for _n, s in self.apps) or 1
        fm = QFontMetrics(self.font())
        text, muted = theme.qcolor(theme.C["text"]), theme.qcolor(theme.C["muted"])
        acc = QColor(theme.ACCENT)
        for i, (n, s) in enumerate(self.apps):
            y = i * self.ROW
            if i == self.hover and n:
                bg = theme.qcolor(theme.C["fill2"])
                p.setPen(Qt.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(QRectF(0, y + 2, self.width(), self.ROW - 4), 7, 7)
            p.setPen(text)
            p.drawText(QRectF(8, y, self.NAME_W - 16, self.ROW), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(self.name(n), Qt.ElideRight, self.NAME_W - 16))
            bw = max(4.0, w * s / top)
            col = QColor(acc) if n else theme.qcolor(theme.C["border"])
            if self.hover >= 0 and i != self.hover:
                col.setAlpha(150)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x0, y + (self.ROW - self.BAR) / 2, bw, self.BAR), 4, 4)
            p.setPen(muted)
            p.drawText(QRectF(x0 + bw + 8, y, 200, self.ROW), Qt.AlignVCenter | Qt.AlignLeft, duration(s))


class HistoryPage(Page):
    def __init__(self, window):
        super().__init__(window)
        self.day = date.today()

    def refresh(self):
        v = self.reset()
        v.addWidget(label(t("History"), "h1"))
        v.addWidget(label(t("Timeline of what you looked at on your computer"), "sub"))
        nav = QHBoxLayout()
        nav.addWidget(button("‹", "plain", lambda: self.move(-1)))
        d = label(fmt_day(self.day), "rowTitle")
        nav.addWidget(d)
        nav.addWidget(button("›", "plain", lambda: self.move(1)))
        if self.day != date.today():
            nav.addWidget(button(t("Today"), "plain", lambda: self.move(0)))
        nav.addStretch(1)
        v.addSpacing(10)
        v.addLayout(nav)
        data = core.activity(self.day.isoformat())
        rows = data["rows"]
        total = sum(r["end"] - r["start"] for r in rows)
        course = sum(r["end"] - r["start"] for r in rows if r["item_id"])
        v.addWidget(label(f"{t('Total')}: {duration(total)} · {t('Spent on courses')}: {duration(course)}", "small"))
        if data["apps"]:
            v.addWidget(section(t("Most used apps"), t("Most to least, {d}", d=fmt_day(self.day))))
            c = Card()
            ch = QVBoxLayout(c)
            ch.setContentsMargins(16, 14, 16, 14)
            ch.addWidget(AppBars(data["apps"], self.app_menu))
            v.addWidget(c)
            v.addWidget(label(t("Click a bar to hide that app or delete its records."), "small"))
        v.addWidget(section(t("Records")))
        if not rows:
            v.addWidget(label(t("No records for this day."), "sub"))
        names = {i["id"]: i["title"] for i in self.window.items}
        for r in rows:
            row = Clickable("row")
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 6, 10, 6)
            tm = label(f"{datetime.fromtimestamp(r['start']):%H:%M}–{datetime.fromtimestamp(r['end']):%H:%M}", "small")
            tm.setFixedWidth(90)
            h.addWidget(tm)
            h.addWidget(label(r["clean"]), 1)
            if r["item_id"] and r["item_id"] in names:
                c = label(names[r["item_id"]], "small")
                c.setStyleSheet(f"color:{theme.ACCENT}")
                h.addWidget(c)
            h.addWidget(label(f"{r['process'].replace('.exe', '')} · {duration(r['end'] - r['start'])}", "small"))
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda _p, aid=r["id"], pr=r["process"]: self.menu(aid, pr))
            v.addWidget(row)
        v.addStretch(1)

    def move(self, step):
        self.day = date.today() if step == 0 else min(date.today(), self.day + timedelta(days=step))
        self.refresh()

    def menu(self, aid, proc=None):
        m = QMenu(self)
        m.addAction(t("Delete record"), lambda: (core.delete_activity(aid), self.refresh()))
        if proc:
            m.addSeparator()
            self.app_actions(m, proc)
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())

    def app_menu(self, proc):
        m = QMenu(self)
        self.app_actions(m, proc)
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())

    def app_actions(self, m, proc):
        name = proc.replace(".exe", "")
        m.addAction(t("Hide {a} and never record it", a=name), lambda: self.hide_app(proc))
        m.addAction(t("Delete all records of {a}", a=name), lambda: self.delete_app(proc))

    def hide_app(self, proc):
        if ask(self, t("{a} will no longer be recorded and all its past records will be deleted. You can undo this in Settings → Excluded.", a=proc.replace(".exe", ""))):
            core.ignore_app(proc)
            self.refresh()

    def delete_app(self, proc):
        if ask(self, t("Delete all records of {a}?", a=proc.replace(".exe", ""))):
            core.delete_app_activity(proc)
            self.refresh()


class UrgencyLegend(QWidget):

    def __init__(self):
        super().__init__()
        self.setFixedSize(300, 30)

    def paintEvent(self, _):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QFont, QLinearGradient, QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bar = QRectF(4, 4, self.width() - 8, 7)
        g = QLinearGradient(bar.topLeft(), bar.topRight())
        for d in range(0, 31):
            g.setColorAt(d / 30, QColor(theme.urgency_color(d)))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(bar, 3.5, 3.5)
        f = QFont(self.font())
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(theme.qcolor(theme.MUTED))
        for d, text in ((0, t("Today")), (7, t("1 week")), (14, t("2 weeks")), (21, t("3 weeks")), (30, t("1 month"))):
            x = bar.left() + bar.width() * d / 30
            w = 60
            align = Qt.AlignLeft if d == 0 else Qt.AlignRight if d == 30 else Qt.AlignHCenter
            rx = x if d == 0 else x - w if d == 30 else x - w / 2
            p.drawText(QRectF(rx, 13, w, 16), align | Qt.AlignVCenter, text)


class CalendarPage(Page):
    def __init__(self, window):
        super().__init__(window)
        self.filter = "all"
        self.show_past = False

    def all_events(self):
        data = core.events_list()
        evs = [dict(e) for e in data["events"]]
        for it in self.window.items:
            if it.get("deadline"):
                evs.append({"id": None, "course": it["id"], "title": f"{it['deadline_label'] or t('Exam')}: {it['title']}",
                            "start": it["deadline"][:10], "end": None, "kind": "exam",
                            "note": it["deadline"][11:16] if len(it["deadline"]) > 10 else ""})
        evs.sort(key=lambda e: (e["start"], e["title"]))
        return evs, data["sources"]

    def refresh(self):
        v = self.reset()
        v.addWidget(label(t("Calendar"), "h1"))
        top = QHBoxLayout()
        top.addWidget(button(t("Import PDF"), "primary", self.pdf))
        top.addWidget(button(t("Paste text"), "plain", self.paste))
        top.addWidget(button(t("New event"), "plain", self.new))
        top.addStretch(1)
        v.addSpacing(6)
        v.addLayout(top)
        evs, sources = self.all_events()
        today = date.today().isoformat()

        def past(e):
            return (e["end"] or e["start"]) < today
        self.countdown(v, [e for e in evs if self.filter == "all" or
                           (e.get("course") if self.filter == "course" else e["kind"] == self.filter)])
        bar = QHBoxLayout()
        bar.addWidget(seg([("all", t("All")), ("exam", t("Exams")), ("holiday", t("Holidays")), ("registration", t("Registration")),
                           ("term", t("Term")), ("course", t("My courses"))], self.filter, self.set_filter))
        bar.addStretch(1)
        v.addSpacing(8)
        v.addLayout(bar)
        cb = QCheckBox(t("Show past"))
        cb.setChecked(self.show_past)
        cb.toggled.connect(self.set_past)
        v.addWidget(cb)
        shown = [e for e in evs if (self.filter == "all" or (e.get("course") if self.filter == "course" else e["kind"] == self.filter))
                 and (self.show_past or not past(e))]
        if not evs:
            v.addSpacing(30)
            v.addWidget(label(t("No academic calendar"), "h2"))
            v.addWidget(label(t("Drag your academic calendar PDF here") + " — " + t("or click to choose. Dates and events are shown to you before saving."), "sub", wrap=True))
        elif not shown:
            v.addWidget(label(t("No upcoming events for this filter"), "sub"))
        month = None
        loc = QLocale(locale_name())
        from PySide6.QtCore import QDate
        for e in shown:
            d = QDate.fromString(e["start"], "yyyy-MM-dd")
            if e["start"][:7] != month:
                month = e["start"][:7]
                v.addWidget(section(loc.toString(d, "MMMM yyyy")))
            row = Clickable("row")
            row.clicked.connect(lambda ev=e: self.edit(ev))
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 8, 10, 8)
            h.setSpacing(14)
            days = (datetime.strptime(e["start"], "%Y-%m-%d").date() - date.today()).days
            box = QVBoxLayout()
            box.setSpacing(0)
            big = label(str(d.day()))
            big.setStyleSheet(f"font-size:20px;font-weight:700;color:{theme.urgency_color(days) if 0 <= days <= 30 else theme.TEXT}")
            box.addWidget(big, 0, Qt.AlignHCenter)
            box.addWidget(label(loc.toString(d, "ddd"), "small"), 0, Qt.AlignHCenter)
            w = QWidget()
            w.setFixedWidth(44)
            w.setLayout(box)
            h.addWidget(w)
            col = QVBoxLayout()
            col.addWidget(label(e["title"], "rowTitle", wrap=True))
            rng = loc.toString(d, "d MMMM")
            if e.get("end"):
                rng += " – " + loc.toString(QDate.fromString(e["end"], "yyyy-MM-dd"), "d MMMM")
            kind = t("Course") if e.get("course") else t(EV_NAMES.get(e["kind"], "Other"))
            extra = [kind, rng] + ([e["note"]] if e.get("note") else []) + ([in_days(days)] if days >= 0 else [])
            sub = label(" · ".join(extra), "small", wrap=True)
            col.addWidget(sub)
            h.addLayout(col, 1)
            v.addWidget(row)
        if sources:
            v.addWidget(section(t("Imported files")))
            for s in sources:
                r = QHBoxLayout()
                r.addWidget(label(f"{s['source']} · {tn(s['n'], '{n} event', '{n} events')}", wrap=True), 1)
                r.addWidget(button(t("Delete"), "plain", lambda _=False, src=s["source"]: self.del_source(src)))
                v.addLayout(r)
        v.addStretch(1)

    def set_filter(self, k):
        self.filter = k
        self.refresh()

    HORIZON, CARD_W, CARD_H = 30, 150, 172

    def countdown(self, v, evs):
        today = date.today()
        soon = []
        for e in evs:
            start = datetime.strptime(e["start"], "%Y-%m-%d").date()
            end = datetime.strptime(e["end"], "%Y-%m-%d").date() if e.get("end") else start
            days = (start - today).days
            if 0 <= days <= self.HORIZON or (days < 0 and end >= today):
                soon.append((max(days, -1), e))
        self.cd_cards = []
        if not soon:
            return
        soon.sort(key=lambda x: (x[0], x[1]["title"]))
        head = QHBoxLayout()
        head.addWidget(label(t("Next 30 days"), "h2"))
        head.addStretch(1)
        head.addWidget(UrgencyLegend())
        v.addSpacing(10)
        v.addLayout(head)
        v.addSpacing(4)
        self.cd_grid = QGridLayout()
        self.cd_grid.setHorizontalSpacing(12)
        self.cd_grid.setVerticalSpacing(12)
        self.cd_cards = [self.countdown_card(d, e) for d, e in soon]
        v.addLayout(self.cd_grid)
        self.layout_countdown()
        v.addSpacing(8)

    def countdown_card(self, days, e):
        loc = QLocale(locale_name())
        from PySide6.QtCore import QDate
        ongoing = days < 0
        color = "#6e6e73" if ongoing else theme.urgency_color(days)
        c = Clickable("cdcard")
        c.setFixedSize(self.CARD_W, self.CARD_H)
        c.setStyleSheet(f"#cdcard{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {color},stop:1 {QColor(color).darker(118).name()});"
                        f"border-radius:16px}}#cdcard QLabel{{color:white;background:transparent}}")
        kind = t("Course") if e.get("course") else t(EV_NAMES.get(e["kind"], "Other"))
        c.setToolTip(f"{e['title']}\n{kind}")
        c.clicked.connect(lambda ev=e: self.edit(ev))
        lay = QVBoxLayout(c)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(0)
        top = label(kind.upper())
        top.setStyleSheet("font-size:9px;font-weight:700;letter-spacing:1px;color:rgba(255,255,255,.8)")
        lay.addWidget(top)
        lay.addStretch(1)
        if ongoing:
            big, unit_text = "●", t("Ongoing")
        elif days == 0:
            big, unit_text = t("Today"), ""
        else:
            big, unit_text = str(days), (t("day left") if days == 1 else t("days left"))
        n = label(big)
        n.setAlignment(Qt.AlignCenter)
        n.setStyleSheet(f"font-size:{24 if days == 0 and not ongoing else 44}px;font-weight:800")
        lay.addWidget(n)
        if unit_text:
            u = label(unit_text)
            u.setAlignment(Qt.AlignCenter)
            u.setStyleSheet("font-size:11px;font-weight:600;color:rgba(255,255,255,.85)")
            lay.addWidget(u)
        lay.addStretch(1)
        name = QLabel()
        name.setWordWrap(True)
        name.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        name.setStyleSheet("font-size:12px;font-weight:700")
        title = e["title"] if len(e["title"]) <= 34 else e["title"][:32].rstrip() + "…"
        name.setText(title)
        name.setFixedHeight(32)
        lay.addWidget(name)
        when = loc.toString(QDate.fromString(e["start"], "yyyy-MM-dd"), "d MMMM ddd")
        wl = label(when)
        wl.setStyleSheet("font-size:10px;color:rgba(255,255,255,.85)")
        lay.addWidget(wl)
        return c

    def layout_countdown(self):
        cards = getattr(self, "cd_cards", [])
        if not cards:
            return
        cols = max(1, (self.viewport().width() - 80 + 12) // (self.CARD_W + 12))
        for i, c in enumerate(cards):
            self.cd_grid.addWidget(c, i // cols, i % cols, Qt.AlignTop | Qt.AlignLeft)
        self.cd_grid.setColumnStretch(cols, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        try:
            self.layout_countdown()
        except RuntimeError:
            pass

    def set_past(self, on):
        self.show_past = on
        self.refresh()

    def new(self):
        if EventDialog(self).exec():
            self.refresh()

    def edit(self, e):
        if e.get("course"):
            self.window.open_detail(e["course"])
            return
        if EventDialog(self, e).exec():
            self.refresh()

    def pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Import PDF"), os.path.expanduser("~"), "PDF (*.pdf)")
        if not path:
            return
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(b"%PDF"):
            error(self, t("PDF files only"))
            return
        self.window.toast(t("Reading PDF…"))
        try:
            parsed = core.calendar_import.parse_pdf(data, core.lang())
        except Exception as e:
            error(self, t("Could not read: ") + str(e))
            return
        self.review(parsed, os.path.basename(path))

    def paste(self):
        d = PasteDialog(self)
        if d.exec():
            self.review(d.parsed, t("Pasted text"))

    def review(self, parsed, source):
        if not parsed["events"]:
            msg = t("This PDF has no readable text; it is probably a scanned image. You can paste the text or add events by hand.") if not parsed.get("chars") \
                else t("The PDF was read but no known date format was found. You can paste the text or add events by hand.")
            error(self, msg)
            return
        d = ReviewDialog(self, parsed, source)
        if d.exec():
            self.window.toast(t("{n} events added to the calendar", n=d.added))
            self.refresh()

    def del_source(self, src):
        if ask(self, t('Delete all events imported from "{f}"?', f=src)):
            core.events_delete_source(src)
            self.refresh()
