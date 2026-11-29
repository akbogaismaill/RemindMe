import os

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
                               QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from remindme import core
from remindme.ui import frame, theme
from remindme.ui.dialogs import CourseDialog, LogDialog, error
from remindme.ui.i18n import t
from remindme.ui.pages.general import HelpPage, HomePage, LibraryPage, SettingsPage
from remindme.ui.pages.details import CalendarPage, DetailPage, HistoryPage, NotesPage, RemindersPage, SearchPage
from remindme.ui.windows.mini import MiniWindow, PlayerBar, Timer

NAV = [
    (None, [("home", "play", "Study now"), ("calendar", "calendar", "Calendar"), ("reminders", "bell", "Reminders")]),
    ("Library", [("lib:all", "grid", "All courses"), ("lib:youtube", "youtube", "Playlists"),
                 ("lib:folder", "folder", "Folders"), ("lib:manual", "book", "Books")]),
    ("Other", [("notes", "book", "Notes"), ("history", "history", "History"), ("settings", "settings", "Settings"), ("help", "help", "Help")]),
]



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.items, self.today = [], []
        self.quitting = False
        self.history = []
        self.timer = Timer()
        self.mini = None
        self.reader = None
        self.setWindowTitle(core.APP_TITLE)
        self.setWindowIcon(theme.app_icon())
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self.resize(1260, 820)
        self.setMinimumSize(900, 600)

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setAttribute(Qt.WA_StyledBackground, True)
        self.sidebar.setFixedWidth(240)
        h.addWidget(self.sidebar)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        self.topbar = QWidget()
        self.topbar.setObjectName("topbar")
        self.topbar.setAttribute(Qt.WA_StyledBackground, True)
        self.topbar.setFixedHeight(40)
        rv.addWidget(self.topbar)
        self.stack = QStackedWidget()
        rv.addWidget(self.stack, 1)
        self.player = PlayerBar(self)
        self.player.hide()
        h.addWidget(right, 1)
        self.setCentralWidget(root)
        self.toast_label = QLabel(self)
        self.toast_label.setStyleSheet("background:rgba(29,29,31,.92);color:white;border-radius:10px;padding:9px 16px;font-size:13px")
        self.toast_label.hide()

        self.pages = {"home": HomePage(self), "library": LibraryPage(self), "settings": SettingsPage(self),
                      "help": HelpPage(self), "history": HistoryPage(self), "calendar": CalendarPage(self),
                      "detail": DetailPage(self), "notes": NotesPage(self), "search": SearchPage(self),
                      "reminders": RemindersPage(self)}
        for p in self.pages.values():
            self.stack.addWidget(p)
        self.current = "home"
        self.build_sidebar()
        self.build_topbar()
        self.build_tray()
        self.trim_timer = QTimer(self, interval=10 * 60 * 1000,
                                 timeout=lambda: None if self.isVisible() and not self.isMinimized() else self.release_memory())
        self.trim_timer.start()
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence("Ctrl+J"), self, activated=lambda: self.go("notes"))
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.add_course)

        QTimer.singleShot(8000, core.app_map)
        self.refresher = QTimer(self, timeout=self.reload, interval=15000)
        self.refresher.start()
        self.reload(refresh_page=False)

    def build_sidebar(self):
        old = self.sidebar.layout()
        if old:
            QWidget().setLayout(old)
        v = QVBoxLayout(self.sidebar)
        v.setContentsMargins(12, 16, 12, 12)
        v.setSpacing(2)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(22, 22))
        brand.addWidget(logo)
        name = QLabel(core.APP_TITLE)
        name.setObjectName("brand")
        brand.addWidget(name, 1)
        v.addLayout(brand)
        v.addSpacing(10)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(t("Search") + "   Ctrl+K")
        self.search.setClearButtonEnabled(True)
        self.search_timer = QTimer(self, singleShot=True, interval=250, timeout=self.run_search)
        self.search.textChanged.connect(lambda _: self.search_timer.start())
        v.addWidget(self.search)
        v.addSpacing(8)
        self.nav = QButtonGroup(self)
        self.nav_buttons = {}
        for sec, entries in NAV:
            if sec:
                s = QLabel(t(sec))
                s.setObjectName("navsec")
                v.addWidget(s)
            for key, ic, text in entries:
                b = QPushButton(t(text))
                b.setObjectName("nav")
                b.setIcon(theme.icon(ic))
                b.setIconSize(QSize(18, 18))
                b.setCheckable(True)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, k=key: self.go(k))
                self.nav.addButton(b)
                self.nav_buttons[key] = b
                v.addWidget(b)
        v.addStretch(1)
        self.status = QLabel()
        v.addWidget(self.status)
        self.mark_nav()

    def build_topbar(self):
        old = self.topbar.layout()
        if old:
            QWidget().setLayout(old)
        h = QHBoxLayout(self.topbar)
        h.setContentsMargins(20, 0, 0, 0)
        h.setSpacing(2)
        h.addStretch(1)
        self.top_buttons = {}
        for ic, tip, slot in (("mini", t("Mini window"), lambda: self.open_mini()),):
            b = QPushButton()
            b.setObjectName("flat")
            b.setIcon(theme.icon(ic, theme.TEXT, 16))
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(36, 30)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            h.addWidget(b)
            self.top_buttons[ic] = b
        h.addSpacing(4)
        for ic, text, slot in (("lock", t("Lock"), self.lock_now), ("book", t("Notes"), lambda: self.go("notes"))):
            b = QPushButton(text)
            b.setIcon(theme.icon(ic, theme.TEXT, 15))
            b.setCursor(Qt.PointingHandCursor)
            b.setObjectName("flat")
            b.clicked.connect(slot)
            h.addWidget(b)
            self.top_buttons["notes" if ic == "book" else ic] = b
        h.addSpacing(10)
        sep = QWidget()
        sep.setFixedSize(1, 18)
        sep.setStyleSheet(f"background:{theme.C['line']}")
        h.addWidget(sep)
        h.addSpacing(4)
        self.max_btn = None
        for ic, tip, slot, name in (("minimize", t("Minimize"), self.animated_minimize, "wc"),
                                    ("expand", t("Maximize"), self.toggle_max, "wc"),
                                    ("close", t("Close (tracking continues in the background)"), self.close, "wcClose")):
            b = QPushButton()
            b.setObjectName(name)
            b.setIcon(theme.icon(ic, theme.TEXT, 11))
            b.setFixedSize(46, 40)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            h.addWidget(b, 0, Qt.AlignTop)
            if ic == "expand":
                self.max_btn = b
        self.update_max_icon()

    def reader_gone(self, *_):
        self.reader = None
        QTimer.singleShot(500, self.release_memory)

    def release_memory(self):
        from PySide6.QtGui import QPixmapCache
        QPixmapCache.clear()
        core.trim_memory()

    def hideEvent(self, e):
        super().hideEvent(e)
        QTimer.singleShot(1500, self.release_memory)

    def animated_minimize(self):
        from remindme.ui import anim
        anim.minimize_to_taskbar(self)

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def update_max_icon(self):
        if getattr(self, "max_btn", None):
            self.max_btn.setIcon(theme.icon("restore" if self.isMaximized() else "expand", theme.TEXT, 11))
            self.max_btn.setToolTip(t("Restore") if self.isMaximized() else t("Maximize"))

    def changeEvent(self, e):
        super().changeEvent(e)
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.WindowStateChange:
            from remindme.ui import anim
            if self.isMinimized():
                anim.minimized(self)
                QTimer.singleShot(1500, self.release_memory)
            elif e.oldState() & Qt.WindowMinimized:
                anim.restored(self)
            self.update_max_icon()
            frame.fit_maximized(self)
            QTimer.singleShot(60, lambda: frame.fit_maximized(self))

    def showEvent(self, e):
        super().showEvent(e)
        from remindme.ui import anim
        QTimer.singleShot(1500, anim.refresh_taskbar_button)
        if not getattr(self, "_framed", False):
            self._framed = True
            frame.enable(self)
            theme.style_window(self)
        QTimer.singleShot(60, lambda: frame.fit_maximized(self))

    def nativeEvent(self, event_type, message):
        if frame.is_minimize_command(message) and self.isVisible() and not self.isMinimized():
            QTimer.singleShot(0, self.animated_minimize)
            return True, 0
        try:
            handled, result = frame.handle(self, message, 40)
            if handled:
                return True, result
        except Exception:
            pass
        return super().nativeEvent(event_type, message)

    def build_tray(self):
        self.tray = QSystemTrayIcon(theme.app_icon(), self)
        self.tray.setToolTip(core.APP_TITLE)
        self.tray.activated.connect(lambda r: self.show_window() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.retranslate_tray()
        self.tray.show()

    def retranslate_tray(self):
        menu = QMenu()
        for text, slot in ((t("Open this window"), self.show_window), (t("Mini window"), lambda: self.open_mini()),
                           (t("Lock now"), self.lock_now)):
            a = QAction(text, menu)
            a.triggered.connect(slot)
            menu.addAction(a)
        menu.addSeparator()
        q = QAction(t("Quit the app completely"), menu)
        q.triggered.connect(self.quit_all)
        menu.addAction(q)
        self.tray.setContextMenu(menu)
        self._menu = menu

    def key_of(self):
        return f"lib:{self.pages['library'].filter}" if self.current == "library" else self.current

    def mark_nav(self):
        b = self.nav_buttons.get(self.key_of())
        if b:
            b.setChecked(True)
        else:
            self.nav.setExclusive(False)
            for x in self.nav_buttons.values():
                x.setChecked(False)
            self.nav.setExclusive(True)

    def go(self, key, remember=True):
        if remember and self.current not in ("detail",) or (remember and self.current == "detail"):
            self.history.append((self.current, self.pages["library"].filter, self.pages["detail"].iid))
            self.history = self.history[-30:]
        new_filter = key[4:] if key.startswith("lib:") else None
        lib = self.pages["library"]
        if getattr(lib, "selecting", False) and (not new_filter or new_filter != lib.filter):
            lib.selecting, lib.selected = False, set()
        notes = self.pages["notes"]
        if getattr(notes, "selecting", False) and key != "notes":
            notes.selecting, notes.selected = False, set()
        hist = self.pages["history"]
        if getattr(hist, "selecting", False) and key != "history":
            hist.selecting, hist.selected = False, set()
        if key.startswith("lib:"):
            self.pages["library"].filter = key[4:]
            key = "library"
        self.current = key
        self.stack.setCurrentWidget(self.pages[key])
        self.pages[key].refresh()
        self.mark_nav()

    def back(self):
        while self.history:
            key, flt, iid = self.history.pop()
            if key == "detail" and iid == self.pages["detail"].iid and self.current == "detail":
                continue
            self.pages["library"].filter = flt
            if key == "detail" and iid:
                self.pages["detail"].iid = iid
            self.go(key, remember=False)
            return
        self.go("home", remember=False)

    def open_detail(self, iid):
        if not iid:
            return
        self.show_window()
        self.pages["detail"].iid = iid
        self.pages["detail"].filter = "all"
        self.go("detail")

    def open_note(self, nid):
        self.show_window()
        self.go("notes")
        self.pages["notes"].refresh(select=nid)

    def new_note(self, item_id=None):
        self.go("notes")
        self.pages["notes"].new(item_id)

    def run_search(self):
        q = self.search.text().strip()
        self.pages["search"].query = q
        if q:
            if self.current != "search":
                self.go("search")
            else:
                self.pages["search"].refresh()
        elif self.current == "search":
            self.back()

    def reload(self, refresh_page=True):
        try:
            self.items = core.items()
            self.today = core.today_plan()
        except Exception:
            return
        tracking = core.get_setting("tracking", "0") == "1"
        self.status.setText(("● " if tracking else "○ ") + (t("Tracking on") if tracking else t("Tracking off")))
        self.status.setStyleSheet(f"color:{'#1fa855' if tracking else theme.MUTED};font-size:12px;font-weight:600;padding:6px 4px 0 4px")
        self.player.refresh()
        if self.mini and self.mini.isVisible():
            self.mini.refresh()
        if not refresh_page or not self.isVisible():
            return
        if self.current in ("home", "library"):
            page = self.pages[self.current]
            bar = page.verticalScrollBar()
            pos = bar.value()
            page.refresh()
            QTimer.singleShot(0, lambda: bar.setValue(pos))

    def apply_theme(self, theme_name=None, accent=None):
        if theme_name:
            core.set_setting("theme", theme_name)
        if accent:
            core.set_setting("accent", accent)
        theme.load()
        QApplication.instance().setStyleSheet(theme.style())
        theme.style_window(self)
        if getattr(self, "reader", None) is not None:
            self.reader.apply_style()
        if self.mini:
            theme.style_window(self.mini)
            self.mini.refresh()
            self.mini.update()
        self.retranslate()

    def retranslate(self):
        self.build_sidebar()
        self.build_topbar()
        self.retranslate_tray()
        self.reload(refresh_page=False)
        self.pages[self.current].refresh()

    def player_item(self):
        st = self.timer.state
        if st:
            it = next((i for i in self.items if i["id"] == st["id"]), None)
            if it:
                return it
            self.timer.clear()
        return core.focus_item(self.items)

    def resume(self, it):
        if core.is_auto(it) and it.get("next_part"):
            try:
                if not self.open_part(it["next_part"]["id"]):
                    self.toast(t("Opening — progress is saved automatically as you watch"))
            except Exception as e:
                error(self, e)
            QTimer.singleShot(1500, lambda: self.reload(refresh_page=False))
        else:
            self.timer_start(it["id"])
            path = it.get("source_url") or ""
            if it["source"] == "manual" and os.path.isfile(path):
                self.open_book(path, int(it.get("done") or 0) if it.get("unit") == "page" else 0)

    def open_book(self, path, page=0):
        """Opens a book's file: in the reader at the page reached, or in its default program."""
        from remindme.ui.pdf import reader
        try:
            if reader.supported(path):
                if self.reader is None:
                    self.reader = reader.Reader(self)
                    self.reader.setAttribute(Qt.WA_DeleteOnClose, True)
                    self.reader.destroyed.connect(self.reader_gone)
                self.reader.open_file(path)
                if page > 1:
                    # after the reader restores the last page it showed; keep that one if it is further on
                    QTimer.singleShot(150, lambda r=self.reader: r and r.doc is not None and r.current_page() < page - 1
                                      and r.goto_page(page - 1))
            else:
                os.startfile(path)
        except Exception as e:
            error(self, e)

    def open_part(self, pid):
        from remindme.ui.pdf import reader
        p = core.q1("SELECT parts.*, items.source, items.source_url FROM parts JOIN items ON items.id=parts.item_id WHERE parts.id=?", (pid,))
        if p and p["source"] == "folder":
            path = os.path.join(p["source_url"], p["ext_id"])
            if reader.supported(path) and os.path.isfile(path):
                if self.reader is None:
                    self.reader = reader.Reader(self)
                    self.reader.setAttribute(Qt.WA_DeleteOnClose, True)
                    self.reader.destroyed.connect(self.reader_gone)
                self.reader.open_file(path, p)
                QTimer.singleShot(500, lambda: self.reload(refresh_page=False))
                return True
        core.open_part(pid)
        return False

    def timer_start(self, iid):
        st = self.timer.state
        if st and st["id"] != iid and self.timer.elapsed() > 0:
            from remindme.ui.dialogs import ask
            if not ask(self, t("Another timer is running. Switch to this one?")):
                return
            self.timer_stop()
        self.timer.start(iid)
        it = next((i for i in self.items if i["id"] == iid), None)
        if it:
            self.toast(t("Timer started: ") + it["title"])
        self.refresh_timer_views()

    def timer_pause(self):
        self.timer.pause()
        self.refresh_timer_views()

    def timer_stop(self):
        st = self.timer.state
        if not st:
            return
        secs = self.timer.elapsed()
        self.timer.pause()
        it = core.get_item(st["id"])
        if it and secs >= 30:
            parent = self.mini if self.mini and self.mini.isVisible() and not self.isVisible() else self
            if LogDialog(parent, it, secs).exec():
                self.toast(t("Session saved"))
        self.timer.clear()
        self.reload(refresh_page=True)

    def refresh_timer_views(self):
        self.player.refresh()
        if self.mini and self.mini.isVisible():
            self.mini.refresh()

    def open_mini(self, kind=None):
        if self.mini is None:
            self.mini = MiniWindow(self)
        self.mini.show_kind(kind or core.get_setting("mini_kind", "study"))

    def add_course(self, source=None):
        d = CourseDialog(self, source=source)
        if d.exec():
            self.reload(refresh_page=False)
            self.open_detail(d.result_item["id"])

    def lock_now(self):
        if not core.lock_has():
            self.toast(t("No password yet. Set one before locking."))
            self.go("settings")
            return
        try:
            core.lock_now()
        except ValueError as e:
            error(self, e)

    def toast(self, text):
        self.toast_label.setText(text)
        self.toast_label.adjustSize()
        self.toast_label.move((self.width() - self.toast_label.width()) // 2 + 120, self.height() - 130)
        self.toast_label.show()
        self.toast_label.raise_()
        if not hasattr(self, "_toast_timer"):
            self._toast_timer = QTimer(self, singleShot=True, interval=2600, timeout=self.toast_label.hide)
        self._toast_timer.start()

    def show_window(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        if self.pages[self.current].body is None:
            self.pages[self.current].refresh()

    def closeEvent(self, e):
        if self.quitting:
            e.accept()
            return
        e.ignore()
        from remindme.ui import anim
        anim.close_to_taskbar(self, self.hide, self.tray)

    def quit_all(self):
        from remindme.ui.dialogs import ask
        if not ask(self, t("Quit everything, including tracking?")):
            return
        self.quitting = True
        if self.timer.running():
            self.timer.pause()
        if self.mini:
            self.mini.close()
        self.tray.hide()
        QApplication.quit()
