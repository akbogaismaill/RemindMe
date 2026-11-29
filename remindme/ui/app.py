import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from remindme import core
from remindme.ui import theme

INSTANCE = "RemindMe.Desktop"


def already_running():
    s = QLocalSocket()
    s.connectToServer(INSTANCE)
    if s.waitForConnected(300):
        s.write(b"show")
        s.flush()
        s.waitForBytesWritten(300)
        s.disconnectFromServer()
        return True
    return False


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(core.APP_TITLE)
    if "--lock" in sys.argv:
        app.setFont(QFont("Segoe UI", 10))
        from remindme.ui.windows.lock import run_lock
        return run_lock()
    app.setQuitOnLastWindowClosed(False)
    if already_running():
        return 0
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(core.APP_ID)
    except Exception:
        pass
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(theme.app_icon())

    core.start_services()
    theme.load()
    app.setStyleSheet(theme.style())
    theme.round_popups(app)

    from remindme.ui.windows.main_window import MainWindow
    win = MainWindow()

    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE)
    server.listen(INSTANCE)

    def on_connect():
        sock = server.nextPendingConnection()
        if sock:
            sock.readyRead.connect(win.show_window)
    server.newConnection.connect(on_connect)

    win.setAttribute(Qt.WA_TranslucentBackground, True)
    if "--tray" not in sys.argv:
        win.show()
        theme.style_window(win)
        win.go("home")
        from PySide6.QtCore import QTimer
        from remindme.ui.windows import tour
        QTimer.singleShot(700, lambda: tour.maybe_start(win))
    return app.exec()
