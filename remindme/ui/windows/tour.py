from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from remindme import core
from remindme.ui import frame, theme
from remindme.ui.i18n import t
from remindme.ui.widgets import button, label

# (page to open, widget to highlight, title, explanation)
STEPS = [
    ("home", None, "Welcome to teaching mode",
     "This short walkthrough shows every part of RemindMe and what it is for. The highlighted area is the one being explained. "
     "Use Next and Back to move, and you can leave at any time with Skip."),
    ("home", "nav:home", "Study now",
     "Your starting page. It shows the course you were last working on with a Continue button that opens exactly where you "
     "stopped, today's plan for each exam and how much you studied today."),
    ("calendar", "nav:calendar", "Calendar",
     "All your exams, holidays and registration dates. Drag your school's academic calendar PDF here and the dates are read "
     "for you. Cards show how many days are left, and you get a reminder 7, 3 and 1 day before an exam."),
    ("reminders", "nav:reminders", "Reminders",
     "Reminders for anything: pick a date and a time and write a note. A Windows notification appears at that moment, "
     "even when the window is closed."),
    ("lib:all", "nav:lib:all", "All courses",
     "Your whole library as cards. Click the + card (or press Ctrl+N) to add a course. Click a card to open its details; "
     "right-click it to rename, change the cover, archive or delete it."),
    ("lib:youtube", "nav:lib:youtube", "Playlists",
     "Only your online playlists. Paste a playlist link and every video is listed with its duration. When you watch from "
     "RemindMe, finished videos are marked done and Continue opens the next one at the right second."),
    ("lib:folder", "nav:lib:folder", "Folders",
     "Course folders on your computer. Videos, PDFs and slides are listed in order and marked as you open them. PDFs open "
     "in the built-in editor where you can highlight, draw and write notes."),
    ("lib:manual", "nav:lib:manual", "Books",
     "Books and other material without a file. Enter the total (pages, chapters, questions…) and after each session use "
     "Log progress to write where you got to. RemindMe works out what is left per day."),
    ("notes", "nav:notes", "Notes",
     "Your notebook. Write free notes or link a note to a course. Notes are saved by themselves as you type. Ctrl+J opens "
     "and closes this page from anywhere."),
    ("history", "nav:history", "History",
     "A day by day timeline of the programs and pages you used and how much of that time went to your courses. "
     "It only fills up when Window tracking is turned on in Settings."),
    ("settings", "nav:settings", "Settings",
     "Theme and colour, language, window tracking, programs to ignore, the courses folder, screen lock password, "
     "backups and starting with Windows are all set here."),
    ("settings", "settings:tracking", "Turn on window tracking",
     "Tick this box and RemindMe counts the time you spend on each course by itself and fills History and its "
     "charts. It only reads window titles, never takes screenshots, and nothing leaves your computer."),
    ("settings", "search", "Search",
     "Search across courses, videos, files, notes and history at once. Click here or press Ctrl+K and start typing."),
    ("home", "top:mini", "Mini window",
     "Opens a small window that always stays on top: the course you are studying, a timer and controls for the music "
     "that is playing. Handy while a video or PDF fills the screen."),
    ("home", "top:lock", "Screen lock",
     "Locks the screen with your password so no one can use the computer while you are away. Ctrl+Alt+L also locks it. "
     "The default password is remindme; change it in Settings."),
    ("home", "status", "Tracking indicator",
     "Shows whether window tracking is on. When it is on, RemindMe counts the time you spend on each course by itself. "
     "It is off until you turn it on in Settings, and nothing leaves your computer."),
    ("help", "nav:help", "Help and you are ready",
     "Help has the full user guide and explains every page in detail. You can start teaching mode again from there "
     "whenever you like. Good luck with your studies!"),
]


def _target(win, key):
    if not key:
        return None
    if key.startswith("nav:"):
        return win.nav_buttons.get(key[4:])
    if key.startswith("top:"):
        return getattr(win, "top_buttons", {}).get(key[4:])
    if key == "settings:tracking":
        row = getattr(win.pages.get("settings"), "tracking_row", None)
        if row is not None:
            # the settings page scrolls; bring the box into view before it is highlighted
            from PySide6.QtWidgets import QScrollArea
            p = row.parentWidget()
            while p is not None and not isinstance(p, QScrollArea):
                p = p.parentWidget()
            if p is not None:
                p.ensureWidgetVisible(row, 0, 80)
            from PySide6.QtWidgets import QCheckBox
            return row.findChild(QCheckBox) or row
        return row
    return getattr(win, key, None)


class Spotlight(QWidget):
    """Dims the main window and draws an accent ring around the part being explained."""

    def __init__(self, win):
        super().__init__(win)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.hole = None
        self.setGeometry(win.rect())

    def focus(self, rect):
        self.hole = rect
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if self.hole:
            r = QRectF(self.hole.adjusted(-5, -4, 5, 4))
            hole = QPainterPath()
            hole.addRoundedRect(r, 10, 10)
            shade = shade.subtracted(hole)
        p.fillPath(shade, QColor(0, 0, 0, 70 if theme.STATE["mode"] == "light" else 110))
        if self.hole:
            p.setPen(QPen(QColor(theme.ACCENT), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.hole.adjusted(-5, -4, 5, 4)), 10, 10)
        p.end()


class Tour(QDialog):
    def __init__(self, win):
        super().__init__(win)
        theme.glass_dialog(self)
        frame.dialog_init(self)
        self.win = win
        self.i = 0
        self.spot = Spotlight(win)
        self.setWindowTitle(t("Teaching mode"))
        self.setModal(True)
        self.setFixedWidth(400)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 18)
        v.setSpacing(8)
        self.step = label("", "small")
        self.title = label("", "h2")
        self.body = label("", "sub", wrap=True)
        self.body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        v.addWidget(self.step)
        v.addWidget(self.title)
        v.addWidget(self.body)
        v.addSpacing(6)
        row = QHBoxLayout()
        self.skip = button(t("Skip"), "plain", self.finish)
        self.prev = button(t("Back"), "plain", lambda: self.show_step(self.i - 1))
        self.next = button(t("Next"), "primary", self.forward)
        self.next.setDefault(True)
        row.addWidget(self.skip)
        row.addStretch(1)
        row.addWidget(self.prev)
        row.addWidget(self.next)
        v.addLayout(row)
        self.show_step(0)

    def showEvent(self, e):
        super().showEvent(e)
        frame.dialog_shown(self)
        self.place()

    def nativeEvent(self, event_type, message):
        handled, result = frame.dialog_native(self, message)
        if handled:
            return True, result
        return super().nativeEvent(event_type, message)

    def paintEvent(self, e):
        theme.paint_dialog_bg(self)

    def show_step(self, i):
        self.i = max(0, min(len(STEPS) - 1, i))
        page, _, title, body = STEPS[self.i]
        self.step.setText(t("Step {n} of {total}", n=self.i + 1, total=len(STEPS)))
        self.title.setText(t(title))
        self.body.setText(t(body))
        self.prev.setVisible(self.i > 0)
        last = self.i == len(STEPS) - 1
        self.skip.setVisible(not last)
        self.next.setText(t("Finish") if last else t("Next"))
        try:
            self.win.go(page, remember=False)
        except Exception:
            pass
        self.adjustSize()
        if self.isVisible():
            self.place()
            # the page was just rebuilt; measure the highlighted widget again once its layout has settled
            QTimer.singleShot(80, self.place)

    def place(self):
        """Puts the card next to the highlighted part, or at the lower right when nothing is highlighted."""
        win = self.win
        w = _target(win, STEPS[self.i][1])
        rect = None
        if w is not None and w.isVisible():
            rect = QRect(w.mapTo(win, QPoint(0, 0)), w.size())
        self.spot.focus(rect)
        area = QRect(win.mapToGlobal(QPoint(0, 0)), win.size())
        size = self.sizeHint().expandedTo(self.size())
        gap = 18
        if rect is None:
            x = area.right() - size.width() - 40
            y = area.bottom() - size.height() - 40
        else:
            g = QRect(win.mapToGlobal(rect.topLeft()), rect.size())
            if g.center().x() < area.left() + area.width() // 3:
                x = g.right() + gap
                y = g.center().y() - size.height() // 2
            else:
                x = g.right() - size.width()
                y = g.bottom() + gap
                if y + size.height() > area.bottom():
                    y = g.top() - gap - size.height()
        x = max(area.left() + 12, min(x, area.right() - size.width() - 12))
        y = max(area.top() + 12, min(y, area.bottom() - size.height() - 12))
        self.move(x, y)

    def forward(self):
        if self.i == len(STEPS) - 1:
            self.finish()
        else:
            self.show_step(self.i + 1)

    def finish(self):
        core.set_setting("tour_done", "1")
        self.spot.hide()
        self.spot.deleteLater()
        self.accept()

    def reject(self):
        self.finish()


def offer_tracking(win):
    """After the tour: ask once whether window tracking should be turned on (it is off by default)."""
    if core.get_setting("tracking", "0") == "1":
        return
    from remindme.ui.dialogs import Base
    d = Base(win, t("Turn on window tracking?"))
    d.v.addWidget(label(t("RemindMe can count the time you spend on each course by itself and show it in History. "
                          "It only reads window titles, takes no screenshots and nothing leaves your computer. "
                          "You can change this any time in Settings."), "sub", wrap=True))
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(button(t("Not now"), "plain", d.reject))
    yes = button(t("Yes, turn it on"), "primary", d.accept)
    yes.setDefault(True)
    row.addWidget(yes)
    d.v.addLayout(row)
    if d.exec():
        core.settings_set({"tracking": True})
        win.reload(refresh_page=False)
        try:
            win.toast(t("Window tracking is on"))
        except Exception:
            pass


def maybe_start(win, force=False):
    if force or core.get_setting("tour_done", "") != "1":
        Tour(win).exec()
        win.go("home", remember=False)
        offer_tracking(win)
