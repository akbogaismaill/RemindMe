import json
import os
from datetime import datetime

from PySide6.QtCore import QEvent, QLocale, QPoint, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from remindme import core
from remindme.ui import theme
from remindme.ui.i18n import duration, lang, locale_name, num, pct, set_lang, t, tn, unit
from remindme.ui.widgets import Card, Clickable, Cover, ItemRow, button, label, progress, section


def where_text(it):
    if core.is_auto(it):
        np = it.get("next_part")
        if not np:
            return t("Completed") if it["finished"] else (t("Loading…") if it.get("sync") == "loading" else "")
        lp = it.get("last_part")
        cont = bool(lp and lp["id"] == np["id"])
        u = t("video") if it["source"] == "youtube" else t("file")
        at = ""
        if it["source"] == "youtube" and cont and (np.get("watched") or 0) >= 30:
            at = " · " + core.mmss(max(0, np["watched"] - 10))
        head = t("Where you left off") if cont else t("Up next")
        return f"{head}: {t('{u} {i}', u=u, i=np['idx'])} · {np['title']}{at}"
    if it.get("where_left"):
        return it["where_left"]
    if it.get("last_seen"):
        return t("Last open: ") + it["last_seen"]["title"]
    if it["total"]:
        return f"{num(it['done'])}/{num(it['total'])} {unit(it['unit'])}"
    return t("Not started yet")


def in_days(days):
    if days == 0:
        return t("today")
    if days == 1:
        return t("tomorrow")
    return tn(days, "in {n} day", "in {n} days")


class Page(QScrollArea):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = None

    def reset(self):
        self.body = QWidget()
        self.body.setObjectName("content")
        v = QVBoxLayout(self.body)
        v.setContentsMargins(40, 30, 40, 40)
        v.setSpacing(4)
        v.setSizeConstraint(QLayout.SetNoConstraint)
        self.setWidget(self.body)
        self.body.installEventFilter(self)
        QTimer.singleShot(0, self.fit)
        return v

    def eventFilter(self, obj, ev):
        if obj is self.body and ev.type() == QEvent.LayoutRequest:
            QTimer.singleShot(0, self.fit)
        return super().eventFilter(obj, ev)

    def fit(self):
        if not self.body or not self.body.layout():
            return
        lay = self.body.layout()
        w = self.viewport().width()
        h = lay.heightForWidth(w) if lay.hasHeightForWidth() else -1
        need = max(h, lay.sizeHint().height(), lay.totalMinimumSize().height())
        if need != self.body.minimumHeight():
            self.body.setMinimumHeight(need)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def refresh(self):
        pass


class HomePage(Page):
    def add_menu(self, row, it):
        from remindme.ui.dialogs import course_menu
        row.clicked.connect(lambda i=it: self.window.open_detail(i["id"]))
        row.setContextMenuPolicy(Qt.CustomContextMenu)
        row.customContextMenuRequested.connect(
            lambda _p, i=it: course_menu(self, self.window, i, lambda deleted=False: self.window.reload()))

    def refresh(self):
        items = self.window.items
        v = self.reset()
        h = datetime.now().hour
        greet = t("Good night") if h < 6 else t("Good morning") if h < 12 else t("Good afternoon") if h < 18 else t("Good evening")
        v.addWidget(label(greet, "h1"))
        today_sec = sum(i["today"] for i in items)
        date = QLocale(locale_name()).toString(datetime.now().date(), "d MMMM dddd")
        v.addWidget(label(f"{date} · {t('You studied {d} today', d=duration(today_sec))}", "sub"))
        if not items:
            v.addSpacing(40)
            e = label(t("Your library is empty"), "h2")
            e.setAlignment(Qt.AlignCenter)
            v.addWidget(e)
            s = label(t("Add a playlist link, a course folder or a book.") + "\n" +
                      t("RemindMe keeps track of what you watch and where you left off."), "sub")
            s.setAlignment(Qt.AlignCenter)
            v.addWidget(s)
            v.addSpacing(12)
            v.addWidget(button(t("Add a course"), "primary", lambda: self.window.add_course()), 0, Qt.AlignCenter)
            v.addStretch(1)
            return
        focus = core.focus_item(items)
        if focus:
            v.addSpacing(18)
            v.addWidget(self.hero(focus))
        plan = self.window.today
        if plan:
            ok = sum(1 for p in plan if p["done"] >= p["quota"])
            note = t("All done for today") if ok == len(plan) else t("{ok} of {n} done", ok=ok, n=len(plan))
            v.addWidget(section(t("Today"), note))
            for p in plan:
                it = next((i for i in items if i["id"] == p["id"]), None)
                if not it:
                    continue
                sub = f"{p['label'] or t('Exam')} {in_days(p['days'])} · {t('{n} {u} left', n=num(p['remain']), u=unit(p['unit']))}"
                right = f"{num(min(p['done'], p['quota']))} / {num(p['quota'])} {unit(p['unit'])}"
                row = ItemRow(it, sub, right, min(100, p["done"] / max(p["quota"], 1) * 100),
                              on_play=lambda _=False, i=it: self.window.resume(i))
                self.add_menu(row, it)
                v.addWidget(row)
        exams = sorted((i for i in items if i["days_left"] and i["days_left"] > 0), key=lambda i: i["days_left"])[:4]
        if exams:
            v.addWidget(section(t("Upcoming exams")))
            g = QHBoxLayout()
            g.setSpacing(12)
            for it in exams:
                g.addWidget(self.exam_card(it))
            for _ in range(4 - len(exams)):
                g.addStretch(1)
            v.addLayout(g)
        recent = sorted((i for i in items if not i["finished"] and i["last_ts"]), key=lambda i: -i["last_ts"])[:6]
        if recent:
            v.addWidget(section(t("Continue studying")))
            for it in recent:
                row = ItemRow(it, where_text(it), pct(it["pct"]) if it["total"] else "", it["pct"] if it["total"] else None,
                              on_play=lambda _=False, i=it: self.window.resume(i))
                self.add_menu(row, it)
                v.addWidget(row)
        v.addStretch(1)

    def hero(self, it):
        a, b = theme.hero_colors()
        card = Card()
        card.setStyleSheet(f"#card{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {a},stop:1 {b});border-radius:18px}}"
                           "#card QLabel{color:white;background:transparent}")
        h = QHBoxLayout(card)
        h.setContentsMargins(24, 22, 24, 22)
        h.setSpacing(22)
        h.addWidget(Cover(it, 132, 12))
        v = QVBoxLayout()
        v.setSpacing(6)
        tag = label(t("PICK UP WHERE YOU LEFT OFF"))
        tag.setStyleSheet("font-size:11px;font-weight:700;letter-spacing:1px")
        v.addWidget(tag)
        title = label(it["title"])
        title.setStyleSheet("font-size:26px;font-weight:700")
        v.addWidget(title)
        v.addWidget(label(where_text(it), wrap=True))
        if it["total"]:
            pb = progress(it["pct"])
            pb.setStyleSheet("QProgressBar{background:rgba(255,255,255,.35)}QProgressBar::chunk{background:white}")
            pb.setMaximumWidth(380)
            v.addWidget(pb)
            v.addWidget(label(f"{num(it['done'])} / {num(it['total'])} {unit(it['unit'])} · {pct(it['pct'])}"))
        row = QHBoxLayout()
        go = button(t("Continue"), "plain", lambda: self.window.resume(it))
        go.setStyleSheet("QPushButton{background:white;color:#1d1d1f;border:none;border-radius:8px;padding:8px 20px;font-weight:600}")
        row.addWidget(go)
        row.addStretch(1)
        v.addSpacing(6)
        v.addLayout(row)
        h.addLayout(v, 1)
        return card

    def exam_card(self, it):
        c = Card()
        v = QVBoxLayout(c)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(2)
        days = int(it["days_left"]) + (0 if it["days_left"] == int(it["days_left"]) else 1)
        big = label(str(days))
        big.setStyleSheet(f"font-size:28px;font-weight:700;color:{theme.urgency_color(days) if days <= 30 else theme.TEXT}")
        v.addWidget(big)
        v.addWidget(label(t("days left"), "small"))
        v.addSpacing(6)
        name = label(f"{it['deadline_label'] or t('Exam')}: {it['title']}", wrap=True)
        name.setStyleSheet("font-weight:600")
        v.addWidget(name)
        if it["per_day"] and it["remain"] > 0:
            v.addWidget(label(t("{n} {u}/day", n=int(-(-it["per_day"] // 1)), u=unit(it["unit"])), "small"))
        v.addStretch(1)
        return c


class PlusTile(QWidget):
    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size, size)
        self.hover = False
        self.setAttribute(Qt.WA_Hover, True)

    def event(self, e):
        if e.type() in (QEvent.HoverEnter, QEvent.HoverLeave):
            self.hover = e.type() == QEvent.HoverEnter
            self.update()
        return super().event(e)

    def paintEvent(self, _):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QColor, QPainter, QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if theme.STATE["glass"]:
            edge = "rgba(0,0,0,.10)" if theme.STATE["mode"] == "light" else "rgba(255,255,255,.14)"
            p.setPen(QPen(theme.qcolor(edge), 1))
            r = r.adjusted(0.5, 0.5, -0.5, -0.5)
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(theme.C["fill2"] if self.hover else theme.C["fill"]))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        c = r.center()
        rad = self.width() * 0.3
        acc = QColor(theme.ACCENT)
        bg = QColor(acc)
        bg.setAlpha(46 if self.hover else 30)
        p.setBrush(bg)
        p.drawEllipse(c, rad, rad)
        pen = QPen(acc, max(6, self.width() * 0.045), Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        arm = rad * 0.6
        p.drawLine(QPointF(c.x() - arm, c.y()), QPointF(c.x() + arm, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - arm), QPointF(c.x(), c.y() + arm))


class DragTile(Clickable):
    """A course card that can be picked up and dropped somewhere else in the library."""

    def __init__(self, page, iid):
        super().__init__("tile")
        self.page, self.iid = page, iid
        self.press_pos = QPoint()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press_pos = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if (e.buttons() & Qt.LeftButton and not self.page.selecting
                and (e.position().toPoint() - self.press_pos).manhattanLength() >= QApplication.startDragDistance()):
            self.page.start_drag(self)
            return
        super().mouseMoveEvent(e)


class LibraryPage(Page):
    TITLES = {"all": "All courses", "youtube": "Playlists", "folder": "Folders", "manual": "Books"}
    SORTS = [("custom", "My order"), ("recent", "Recently studied"), ("az", "Name A → Z"), ("za", "Name Z → A"),
             ("new", "Newest added"), ("old", "Oldest added"), ("most", "Most progress"), ("least", "Least progress"),
             ("exam", "Nearest exam")]
    MIME = "application/x-remindme-card"

    def sort_key(self):
        k = core.get_setting("lib_sort", "recent")
        return k if k in dict(self.SORTS) else "recent"

    def set_sort(self, k):
        core.set_setting("lib_sort", k)
        self.refresh()

    def custom_order(self):
        try:
            return [int(x) for x in json.loads(core.get_setting("lib_order", "[]") or "[]")]
        except (ValueError, TypeError):
            return []

    def sorted_items(self, items):
        k = self.sort_key()
        if k == "custom":
            pos = {iid: i for i, iid in enumerate(self.custom_order())}
            # courses never placed by hand come after the placed ones, newest last
            return sorted(items, key=lambda i: (pos.get(i["id"], len(pos)), i.get("created") or 0))
        far = float("inf")
        keyf = {"az": lambda i: core.natural_key(i["title"] or ""),
                "za": lambda i: core.natural_key(i["title"] or ""),
                "new": lambda i: -(i.get("created") or 0),
                "old": lambda i: i.get("created") or far,
                "most": lambda i: -(i.get("pct") or 0),
                "least": lambda i: i.get("pct") or 0,
                "exam": lambda i: i.get("deadline") or "9999"}.get(k, lambda i: -(i.get("last_ts") or 0))
        return sorted(items, key=keyf, reverse=(k == "za"))

    def __init__(self, window):
        super().__init__(window)
        self.filter = "all"
        self.cards = []
        self.selecting = False
        self.selected = set()
        self.drag = None

    def refresh(self):
        items = [i for i in self.window.items if self.filter == "all" or i["source"] == self.filter]
        ids = {i["id"] for i in items}
        self.selected &= ids
        v = self.reset()
        v.addWidget(label(t(self.TITLES[self.filter]), "h1"))

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label(tn(len(items), "{n} course", "{n} courses") if not self.selecting
                            else t("{n} selected", n=len(self.selected)), "sub"))
        top.addStretch(1)
        if items:
            if self.selecting:
                top.addWidget(button(t("Select all") if len(self.selected) < len(items) else t("Clear selection"), "plain",
                                     lambda: self.select_all(ids)))
                db = button(t("Delete selected ({n})", n=len(self.selected)), "primary", self.delete_selected)
                db.setEnabled(bool(self.selected))
                db.setStyleSheet("QPushButton{background:#d70015;color:white}QPushButton:disabled{background:#e5a0a7}")
                top.addWidget(db)
                top.addWidget(button(t("Cancel"), "plain", lambda: self.set_selecting(False)))
            else:
                top.addWidget(label(t("Sort"), "small"))
                sc = QComboBox()
                for k, name in self.SORTS:
                    sc.addItem(t(name), k)
                sc.setCurrentIndex(max(0, sc.findData(self.sort_key())))
                sc.currentIndexChanged.connect(lambda _i, c=sc: self.set_sort(c.currentData()))
                top.addWidget(sc)
                top.addSpacing(4)
                top.addWidget(button(t("Select"), "plain", lambda: self.set_selecting(True)))
        v.addSpacing(4)
        v.addLayout(top)
        missing = [i for i in items if i.get("missing")]
        if missing:
            v.addSpacing(10)
            warn = Card()
            wh = QHBoxLayout(warn)
            wh.setContentsMargins(14, 10, 14, 10)
            wl = label(t("The folder of {n} course(s) was not found on disk (moved or deleted).", n=len(missing)), wrap=True)
            wl.setStyleSheet("color:#d70015")
            wh.addWidget(wl, 1)
            wb = button(t("Remove them"), "plain", self.remove_missing)
            wb.setStyleSheet("QPushButton{color:#d70015}")
            wh.addWidget(wb)
            v.addWidget(warn)
        v.addSpacing(16)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(22)
        self.cards = [self.card(it) for it in self.sorted_items(items)]
        if not self.selecting:
            self.cards.insert(0, self.add_card())
        v.addLayout(self.grid)
        v.addStretch(1)
        self.body.setAcceptDrops(not self.selecting)
        self.layout_cards()

    def card(self, it):
        c = DragTile(self, it["id"])
        c.clicked.connect(lambda i=it: self.card_clicked(i))
        c.setContextMenuPolicy(Qt.CustomContextMenu)
        c.customContextMenuRequested.connect(lambda _p, i=it: self.card_menu(i))
        c.setFixedWidth(180)
        v = QVBoxLayout(c)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        cover = Cover(it, 180, 12)
        if self.selecting:
            on = it["id"] in self.selected
            mark = QLabel("✓" if on else "", cover)
            mark.setAlignment(Qt.AlignCenter)
            mark.setFixedSize(30, 30)
            mark.move(142, 8)
            mark.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            mark.setStyleSheet(f"border-radius:15px;font-size:17px;font-weight:700;color:white;"
                               f"background:{'#d70015' if on else 'rgba(0,0,0,.35)'};border:2px solid white")
            cover.ring = "#d70015" if on else None
        v.addWidget(cover)
        name = label(it["title"])
        name.setStyleSheet("font-weight:600;font-size:13px")
        v.addWidget(name)
        sub = label(t("Folder not found") if it.get("missing") else where_text(it), "small")
        if it.get("missing"):
            sub.setStyleSheet("color:#d70015")
        sub.setFixedWidth(180)
        v.addWidget(sub)
        if it["total"]:
            v.addWidget(progress(it["pct"]))
        return c

    def add_card(self):
        names = {"youtube": "Add playlist", "folder": "Add course folder", "manual": "Add book"}
        c = Clickable("tile")
        c.setFixedWidth(180)
        c.setToolTip(t(names.get(self.filter, "New course")))
        c.clicked.connect(lambda: self.window.add_course(self.filter if self.filter in names else None))
        v = QVBoxLayout(c)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        v.addWidget(PlusTile(180))
        name = label(t(names.get(self.filter, "New course")))
        name.setStyleSheet("font-weight:600;font-size:13px")
        v.addWidget(name)
        return c

    def card_clicked(self, it):
        if self.selecting:
            self.selected ^= {it["id"]}
            QTimer.singleShot(0, self.refresh)
        else:
            self.window.open_detail(it["id"])

    def set_selecting(self, on):
        self.selecting = on
        self.selected = set()
        self.refresh()

    def select_all(self, ids):
        self.selected = set() if self.selected >= ids else set(ids)
        self.refresh()

    def delete_selected(self):
        from remindme.ui.dialogs import ask
        if not self.selected:
            return
        if ask(self, t("Delete {n} course(s) and all their notes? Your files on disk are not touched.", n=len(self.selected))):
            for iid in list(self.selected):
                core.delete_item(iid)
            n = len(self.selected)
            self.selecting = False
            self.selected = set()
            self.window.reload()
            self.window.toast(t("{n} course(s) removed", n=n))

    def card_menu(self, it):
        from remindme.ui.dialogs import course_menu
        if self.selecting:
            return
        course_menu(self, self.window, it, lambda deleted=False: self.window.reload())

    def remove_missing(self):
        from remindme.ui.dialogs import ask
        if ask(self, t("Remove all courses whose folder no longer exists? Your files are not touched.")):
            n = core.delete_missing_folders()
            self.window.reload()
            self.window.toast(t("{n} course(s) removed", n=n))

    def layout_cards(self):
        if not self.cards:
            return
        cols = max(1, (self.viewport().width() - 80 + 18) // (180 + 18))
        for c in self.cards:
            self.grid.removeWidget(c)
        for i, c in enumerate(self.cards):
            self.grid.addWidget(c, i // cols, i % cols, Qt.AlignTop | Qt.AlignLeft)
        for col in range(self.grid.columnCount()):
            self.grid.setColumnStretch(col, 0)
        self.grid.setColumnStretch(cols, 1)

    # ---------------------------------------------------------------- drag and drop ordering
    def start_drag(self, tile):
        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QDrag, QPainter
        if self.selecting or tile not in self.cards:
            return
        before = list(self.cards)
        self.drag = tile
        pm = tile.grab()
        faded = pm.copy()
        faded.fill(Qt.transparent)
        p = QPainter(faded)
        p.setOpacity(.85)
        p.drawPixmap(0, 0, pm)
        p.end()
        d = QDrag(tile)
        md = QMimeData()
        md.setData(self.MIME, str(tile.iid).encode())
        d.setMimeData(md)
        d.setPixmap(faded)
        d.setHotSpot(tile.press_pos)
        tile.setGraphicsEffect(None)
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        eff = QGraphicsOpacityEffect(tile)
        eff.setOpacity(.25)
        tile.setGraphicsEffect(eff)
        result = d.exec(Qt.MoveAction)
        tile.setGraphicsEffect(None)
        self.drag = None
        if result == Qt.MoveAction and self.cards != before:
            # rebuilding the page deletes the card whose mouse handler is still running; do it right after
            QTimer.singleShot(0, self.save_order)
        elif self.cards != before:
            self.cards = before
            self.layout_cards()

    def drop_index(self, pos):
        """Index in self.cards the dragged card should take for a cursor at `pos` (body coordinates)."""
        first = 0 if self.cards and isinstance(self.cards[0], DragTile) else 1
        best, best_d = None, None
        for i in range(first, len(self.cards)):
            g = self.cards[i].geometry()
            if g.adjusted(-9, -11, 9, 11).contains(pos):
                return i
            c = g.center()
            dist = (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2
            if best_d is None or dist < best_d:
                best, best_d = i, dist
        return best

    def drag_move(self, pos):
        if self.drag is None:
            return
        i = self.drop_index(pos)
        if i is not None and self.cards.index(self.drag) != i:
            self.cards.remove(self.drag)
            self.cards.insert(i, self.drag)
            self.layout_cards()
        # scroll while the card is held near the top or bottom edge
        y = self.body.mapTo(self.viewport(), pos).y()
        bar = self.verticalScrollBar()
        if y < 50:
            bar.setValue(bar.value() - 24)
        elif y > self.viewport().height() - 50:
            bar.setValue(bar.value() + 24)

    def save_order(self):
        shown = [c.iid for c in self.cards if isinstance(c, DragTile)]
        everything = [i["id"] for i in self.sorted_items(list(self.window.items))]
        subset = set(shown)
        it = iter(shown)
        merged = [next(it) if iid in subset else iid for iid in everything]
        core.set_setting("lib_order", json.dumps(merged))
        if self.sort_key() != "custom":
            core.set_setting("lib_sort", "custom")
            self.window.toast(t("Sorted by your own order"))
        self.refresh()

    def eventFilter(self, obj, ev):
        if obj is self.body and self.drag is not None:
            if ev.type() in (QEvent.DragEnter, QEvent.DragMove) and ev.mimeData().hasFormat(self.MIME):
                ev.setDropAction(Qt.MoveAction)
                ev.accept()
                self.drag_move(ev.position().toPoint())
                return True
            if ev.type() == QEvent.Drop and ev.mimeData().hasFormat(self.MIME):
                ev.setDropAction(Qt.MoveAction)
                ev.accept()
                return True
        return super().eventFilter(obj, ev)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.layout_cards()
        self.fit()


class SettingsPage(Page):
    def refresh(self):
        s = core.settings_get()
        v = self.reset()
        v.addWidget(label(t("Settings"), "h1"))

        v.addWidget(section(t("Appearance")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(12)
        tw = QWidget()
        tw.setObjectName("segbox")
        tw.setAttribute(Qt.WA_StyledBackground, True)
        th = QHBoxLayout(tw)
        th.setContentsMargins(2, 2, 2, 2)
        tg = QButtonGroup(tw)
        for code, name in (("system", "System"), ("light", "Light"), ("dark", "Dark"), ("glass", "Frosted glass"), ("glass_dark", "Frosted glass dark")):
            b = button(t(name), "seg", lambda _=False, cc=code: self.window.apply_theme(theme_name=cc))
            b.setCheckable(True)
            b.setChecked(theme.STATE["theme"] == code)
            tg.addButton(b)
            th.addWidget(b)
        cv.addWidget(tw, 0, Qt.AlignLeft)
        ar = QHBoxLayout()
        ar.setSpacing(10)
        for code, color in theme.ACCENTS.items():
            b = button("", "plain", lambda _=False, cc=code: self.window.apply_theme(accent=cc))
            b.setFixedSize(30, 30)
            on = theme.STATE["accent"] == code
            b.setStyleSheet(f"QPushButton{{background:{color};border-radius:15px;border:{'3px solid ' + theme.C['bg'] if on else 'none'};"
                            f"outline:none}}" + (f"QPushButton{{border:3px solid {theme.C['text']}}}" if on else ""))
            b.setToolTip(t({"red": "Red", "blue": "Blue", "graphite": "Graphite", "green": "Green"}[code]))
            ar.addWidget(b)
        ar.addSpacing(8)
        ar.addWidget(label(t("Accent color"), "small"))
        ar.addStretch(1)
        cv.addLayout(ar)
        v.addWidget(c)

        v.addWidget(section(t("Language")))
        c = Card()
        h = QHBoxLayout(c)
        h.setContentsMargins(16, 12, 16, 12)
        col = QVBoxLayout()
        col.addWidget(label(t("App language"), "rowTitle"))
        h.addLayout(col, 1)
        seg = QWidget()
        seg.setObjectName("segbox")
        seg.setAttribute(Qt.WA_StyledBackground, True)
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(2, 2, 2, 2)
        grp = QButtonGroup(seg)
        for code, name in (("en", "English"), ("tr", "Türkçe")):
            b = button(name, "seg", lambda _=False, c=code: self.change_lang(c))
            b.setCheckable(True)
            b.setChecked(lang() == code)
            grp.addButton(b)
            sh.addWidget(b)
        h.addWidget(seg)
        v.addWidget(c)

        v.addWidget(section(t("Tracking")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(12)
        self.tracking_row = self.toggle(t("Window tracking"), t("Records the active window title every 3 seconds. Pauses after 5 minutes of inactivity, keeps going while you watch videos."),
                                        s["tracking"], self.set_tracking)
        cv.addWidget(self.tracking_row)
        cv.addWidget(self.toggle(t("Start with Windows"), t("Runs quietly in the background so no tracking is missed."),
                                 s["autostart"], lambda on: core.settings_set({"autostart": on})))
        cv.addWidget(self.toggle(t("Exam reminders"), t("Windows notifications 7, 3 and 1 day before an exam and on the day itself, with how many videos or pages are left. After 20:00 you get one reminder if today's plan is unfinished. Only between 09:00 and 22:00."),
                                 s["notify"], lambda on: core.settings_set({"notify": on})))
        row = QVBoxLayout()
        row.addWidget(label(t("Courses folder"), "rowTitle"))
        line = QHBoxLayout()
        self.cdir = QLineEdit(s["courses_dir"])
        line.addWidget(self.cdir, 1)
        line.addWidget(button(t("Choose…"), "plain", self.pick_dir))
        line.addWidget(button(t("Save and scan"), "primary", self.save_dir))
        row.addLayout(line)
        cv.addLayout(row)

        v.addWidget(c)

        self.apps_section(v)

        v.addWidget(section(t("Screen lock")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(12)
        has = core.lock_has()
        r = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(label(t("Lock password"), "rowTitle"))
        r.addLayout(col, 1)
        r.addWidget(button(t("Change password") if has else t("Set password"), "plain", self.password))
        if has:
            r.addWidget(button(t("Lock now"), "primary", self.window.lock_now))
        cv.addLayout(r)
        r = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(label(t("Lock screen image"), "rowTitle"))
        r.addLayout(col, 1)
        r.addWidget(button(t("Choose image"), "plain", self.pick_bg))
        if core.lock_bg_file():
            r.addWidget(button(t("Back to default"), "plain", self.reset_bg))
        cv.addLayout(r)
        v.addWidget(c)

        v.addWidget(section(t("Browser tabs")))
        fx = core.fx_info()
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(12)
        cv.addWidget(self.toggle(t("Reopen browsers with their tabs when the computer starts"),
                                 t("If you shut down or restart while Chrome, Edge, Brave, Opera, Vivaldi or Firefox is open, it opens again at the next start with the windows and tabs you had. Browsers you closed yourself before shutting down stay closed."),
                                 fx["boot"], lambda on: core.settings_set({"fx_boot": on})))
        cv.addWidget(self.toggle(t("Restore tabs if a browser opens empty"),
                                 t("If Chrome, Edge, Brave, Opera, Vivaldi or Firefox is closed and then opens again with a single empty tab, the tabs from the last session are brought back."),
                                 fx["reopen"], lambda on: core.settings_set({"fx_reopen": on})))
        last = fx.get("last")
        r = QHBoxLayout()
        if not fx["found"]:
            r.addStretch(1)
        elif last:
            n = len(core.fx_urls(last.get("windows")))
            r.addWidget(label(f"{t('Saved tabs')}: {tn(n, '{n} tab', '{n} tabs')}", "small"), 1)
            r.addWidget(button(t("Open all"), "plain", self.open_fx))
        else:
            r.addStretch(1)
        cv.addLayout(r)
        v.addWidget(c)

        v.addWidget(section(t("Apps to resume")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(10)
        cv.addWidget(self.toggle(t("Reopen these apps when the computer starts"),
                                 t("Each app opens where you left off: Chrome, Edge, Brave, Opera and Vivaldi restore their last tabs, Firefox reopens its saved tabs, VS Code reopens its last folder. Apps that are already open are skipped."),
                                 core.get_setting("apps_boot", "1") == "1", lambda on: core.set_setting("apps_boot", "1" if on else "0")))
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider, QLabel
        icons = QFileIconProvider()
        apps = core.resume_apps()
        if not apps:
            cv.addWidget(label(t("No apps added yet."), "small"))
        for a in apps:
            r = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(icons.icon(QFileInfo(a["path"])).pixmap(22, 22))
            r.addWidget(ic)
            r.addWidget(label(a["name"], "rowTitle"), 1)
            r.addWidget(button(t("Open now"), "plain", lambda _=False, app=a: self.open_app(app)))
            r.addWidget(button(t("Remove"), "plain", lambda _=False, app=a: (core.resume_app_remove(app["path"]), self.refresh())))
            cv.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(button(t("Add an app"), "primary", self.add_app))
        if apps:
            r.addWidget(button(t("Open all now"), "plain", self.open_all))
        r.addStretch(1)
        cv.addLayout(r)
        v.addWidget(c)

        v.addWidget(section(t("Backup")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        r = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(label(t("Automatic backup"), "rowTitle"))
        lb = s["last_backup"]
        if lb:
            col.addWidget(label(t("Last backup: {d}", d=datetime.fromtimestamp(lb).strftime("%d.%m.%Y %H:%M")), "small"))
        r.addLayout(col, 1)
        r.addWidget(button(t("Back up now"), "plain", self.backup))
        r.addWidget(button(t("Open folder"), "plain", core.open_backups))
        cv.addLayout(r)
        v.addWidget(c)

        v.addStretch(1)

    def add_app(self):
        from remindme.ui.dialogs import AppPicker
        if AppPicker(self).exec():
            self.refresh()

    def open_app(self, a):
        from remindme.ui.dialogs import error
        try:
            core.launch_app(a)
            self.window.toast(t("Opening") + ": " + a["name"])
        except Exception as e:
            error(self, e)

    def open_all(self):
        from remindme.ui.dialogs import error
        names = []
        for a in core.resume_apps():
            if core.process_running(a.get("exe")):
                continue
            try:
                core.launch_app(a)
                names.append(a["name"])
            except Exception as e:
                error(self, e)
        self.window.toast((t("Opening") + ": " + ", ".join(names)) if names else t("All apps are already open"))

    APPS_SHOWN = 10

    def apps_section(self, v):
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider
        tab = getattr(self, "apps_tab", "tracked")
        core.app_map()
        if not core.app_map_ready() and not getattr(self, "_map_wait", False):
            self._map_wait = True
            QTimer.singleShot(3000, lambda: self.keep_scroll() if core.app_map_ready() else QTimer.singleShot(4000, self.keep_scroll))
        tracked = core.tracked_apps()
        excluded = core.ignore_list()
        v.addWidget(section(t("App tracking")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(8)
        top = QHBoxLayout()
        box = QWidget()
        box.setObjectName("segbox")
        box.setAttribute(Qt.WA_StyledBackground, True)
        bh = QHBoxLayout(box)
        bh.setContentsMargins(2, 2, 2, 2)
        grp = QButtonGroup(box)
        for k, n in (("tracked", t("Tracked ({n})", n=len(tracked))), ("excluded", t("Not recorded ({n})", n=len(excluded)))):
            b = button(n, "seg", lambda _=False, kk=k: self.set_apps_tab(kk))
            b.setCheckable(True)
            b.setChecked(tab == k)
            grp.addButton(b)
            bh.addWidget(b)
        top.addWidget(box)
        top.addStretch(1)
        top.addWidget(button(t("Add program…"), "plain", self.add_excluded_app))
        cv.addLayout(top)
        icons = QFileIconProvider()

        def row(title, sub, exe, btn_text, slot, danger):
            r = QHBoxLayout()
            r.setSpacing(10)
            ic = QLabel()
            path = core.app_display(exe)[1] if exe else None
            if path:
                ic.setPixmap(icons.icon(QFileInfo(path)).pixmap(22, 22))
            else:
                ic.setPixmap(theme.icon("grid" if exe else "search", theme.MUTED, 18).pixmap(18, 18))
            ic.setFixedSize(24, 24)
            ic.setAlignment(Qt.AlignCenter)
            r.addWidget(ic)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(title, "rowTitle"))
            if sub:
                col.addWidget(label(sub, "small"))
            r.addLayout(col, 1)
            b = button(btn_text, "plain", slot)
            if danger:
                b.setStyleSheet("QPushButton{color:#d70015}")
            r.addWidget(b)
            cv.addLayout(r)

        def nice(exe):
            return t(core.app_display(exe)[0]), exe

        if tab == "tracked":
            if not tracked:
                cv.addWidget(label(t("No apps recorded in the last 30 days."), "small"))
            show_all = getattr(self, "apps_all", False)
            for r_ in (tracked if show_all else tracked[:self.APPS_SHOWN]):
                name, exe = nice(r_["process"])
                row(name, f"{exe} · {duration(r_['secs'])}", exe, t("Stop tracking"),
                    lambda _=False, p=r_["process"]: self.stop_tracking(p), True)
            if len(tracked) > self.APPS_SHOWN:
                more = button(t("Show fewer") if show_all else t("Show all {n} apps", n=len(tracked)), "link", self.toggle_apps_all)
                cv.addWidget(more, 0, Qt.AlignLeft)
        else:
            if not excluded:
                cv.addWidget(label(t("Nothing excluded."), "small"))
            for x in excluded:
                is_app = x.lower().endswith(".exe")
                name, exe = nice(x) if is_app else (x, "")
                row(name, exe if is_app else t("Word in window titles"), exe, t("Track again"),
                    lambda _=False, n=x: self.remove_excluded(n), False)
            wl = QHBoxLayout()
            self.ign_word = QLineEdit()
            self.ign_word.setPlaceholderText(t("A word in window titles, e.g. bank"))
            self.ign_word.returnPressed.connect(self.add_excluded_word)
            wl.addWidget(self.ign_word, 1)
            wl.addWidget(button(t("Add word"), "plain", self.add_excluded_word))
            cv.addLayout(wl)
        v.addWidget(c)

    def set_apps_tab(self, k):
        self.apps_tab = k
        self.keep_scroll()

    def toggle_apps_all(self):
        self.apps_all = not getattr(self, "apps_all", False)
        self.keep_scroll()

    def stop_tracking(self, proc):
        core.ignore_add(proc)
        self.keep_scroll()
        self.window.toast(t("{a} will not be recorded", a=proc))

    def keep_scroll(self):
        bar = self.verticalScrollBar()
        pos = bar.value()
        self.refresh()
        QTimer.singleShot(0, lambda: bar.setValue(pos))

    def add_excluded_app(self):
        from remindme.ui.dialogs import ExcludePicker
        d = ExcludePicker(self)
        if d.exec():
            self.keep_scroll()
            self.window.toast(t("{a} will not be recorded", a=", ".join(d.picked)))

    def add_excluded_word(self):
        w = self.ign_word.text().strip()
        if w:
            core.ignore_add(w)
            self.keep_scroll()

    def remove_excluded(self, name):
        core.ignore_remove(name)
        self.keep_scroll()

    def password(self):
        from remindme.ui.dialogs import PasswordDialog
        if PasswordDialog(self).exec():
            self.window.toast(t("Lock password saved"))
            self.refresh()

    def pick_bg(self):
        from remindme.ui.dialogs import error
        path, _ = QFileDialog.getOpenFileName(self, t("Lock screen image"), os.path.expanduser("~"), "Images (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        if os.path.getsize(path) > 30 * 1024 * 1024:
            error(self, t("Image is too large (max 30 MB)"))
            return
        try:
            with open(path, "rb") as f:
                core.lock_bg_save(f.read())
            self.window.toast(t("Lock screen image changed"))
        except ValueError as e:
            error(self, e)
        self.refresh()

    def reset_bg(self):
        core.lock_bg_reset()
        self.window.toast(t("Back to the default"))
        self.refresh()

    def open_fx(self):
        from remindme.ui.dialogs import error
        try:
            n = core.firefox_open()
            self.window.toast(t("Opening {n} tabs", n=n))
        except Exception as e:
            error(self, e)

    def backup(self):
        from remindme.ui.dialogs import error
        try:
            core.do_backup()
            self.window.toast(t("Backup created"))
        except Exception as e:
            error(self, t("Backup failed: ") + str(e))
        self.refresh()

    def set_tracking(self, on):
        core.settings_set({"tracking": on})
        self.window.reload(refresh_page=False)

    def toggle(self, title, desc, on, slot):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        col = QVBoxLayout()
        col.addWidget(label(title, "rowTitle"))
        h.addLayout(col, 1)
        cb = QCheckBox()
        cb.setChecked(bool(on))
        cb.toggled.connect(slot)
        h.addWidget(cb)
        return w

    def change_lang(self, code):
        set_lang(code)
        core.register_app_id()
        self.window.retranslate()

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, t("Choose a folder"), self.cdir.text())
        if d:
            self.cdir.setText(os.path.normpath(d))

    def save_dir(self):
        core.settings_set({"courses_dir": self.cdir.text()})
        core.import_courses()
        self.window.reload()


class HelpPage(Page):
    def start_tour(self):
        from remindme.ui.windows import tour
        QTimer.singleShot(0, lambda: tour.maybe_start(self.window, force=True))

    def refresh(self):
        with open(os.path.join(core.BASE, "data", "help.json"), encoding="utf-8") as f:
            data = json.load(f)
        v = self.reset()
        v.addWidget(label(t("Help"), "h1"))
        v.addWidget(label(t(data["intro"]), "sub", wrap=True))
        c = Card()
        r = QHBoxLayout(c)
        r.setContentsMargins(16, 14, 16, 14)
        col = QVBoxLayout()
        col.addWidget(label(t("Teaching mode"), "rowTitle"))
        col.addWidget(label(t("A guided walk through every page. Each part is highlighted on screen and explained step by step."),
                            "small", wrap=True))
        r.addLayout(col, 1)
        r.addWidget(button(t("Start teaching mode"), "primary", self.start_tour))
        v.addWidget(c)
        for title, rows in data["sections"]:
            v.addWidget(section(t(title)))
            c = Card()
            cv = QVBoxLayout(c)
            cv.setContentsMargins(16, 12, 16, 12)
            cv.setSpacing(10)
            for head, body in rows:
                cv.addWidget(label(t(head), "rowTitle"))
                cv.addWidget(label(t(body), "small", wrap=True))
            v.addWidget(c)
        v.addWidget(section(t("Keyboard shortcuts")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 12, 16, 12)
        for keys, desc in data["shortcuts"]:
            r = QHBoxLayout()
            r.addWidget(label(t(desc), "rowTitle"), 1)
            r.addWidget(label(keys, "small"))
            cv.addLayout(r)
        v.addWidget(c)
        self.add_about(v, data.get("about", []))
        v.addStretch(1)

    def add_about(self, v, rows):
        v.addWidget(section(t("About")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(10)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(40, 40))
        head.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = label(core.APP_TITLE, "h2")
        names.addWidget(title)
        names.addWidget(label(f"{t('Version')} {core.APP_VERSION} · {t('Developer')}: {core.APP_AUTHOR}", "small"))
        head.addLayout(names, 1)
        cv.addLayout(head)
        for h, body in rows:
            cv.addWidget(label(t(h), "rowTitle"))
            cv.addWidget(label(t(body, author=core.APP_AUTHOR), "small", wrap=True))
        r = QHBoxLayout()
        r.addWidget(label(t("Your data is kept in a single file in the app folder."), "small", wrap=True), 1)
        r.addWidget(button(t("Open folder"), "plain",
                           lambda: os.startfile(os.path.dirname(os.path.abspath(core.DB_PATH)))))
        cv.addLayout(r)
        v.addWidget(c)

        v.addWidget(section(t("Copyright")))
        c = Card()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(6)
        cv.addWidget(label(copyright_line(), "rowTitle"))
        cv.addWidget(label(t("RemindMe was designed and developed by {author}. The name, design, source code and content of "
                             "this application belong to {author}.", author=core.APP_AUTHOR), "small", wrap=True))
        cv.addWidget(label(t("Copying, modifying, selling or distributing this software, in whole or in part, without the "
                             "written permission of the developer is prohibited."), "small", wrap=True))
        v.addWidget(c)
        foot = label(copyright_line(), "small")
        foot.setAlignment(Qt.AlignCenter)
        v.addSpacing(18)
        v.addWidget(foot)


def copyright_line():
    return f"© {core.APP_YEAR} {core.APP_AUTHOR}. " + t("All rights reserved.")


class SoonPage(Page):
    def __init__(self, window, title):
        super().__init__(window)
        self.title = title

    def refresh(self):
        v = self.reset()
        v.addWidget(label(t(self.title), "h1"))
        v.addWidget(label(t("Coming in the next step of the desktop version."), "sub"))
        v.addStretch(1)
