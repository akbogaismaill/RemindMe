import faulthandler
import os
import sys
import threading
import time
import traceback


def _open_log():
    """The packaged app has no console, so errors go to logs/remindme.log next to the program."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    folder = os.path.join(base, "logs")
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "remindme.log")
        if os.path.exists(path) and os.path.getsize(path) > 2_000_000:
            os.replace(path, path + ".old")
        f = open(path, "a", encoding="utf-8", buffering=1)
        f.write(f"\n===== start {time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()} args {sys.argv[1:]} =====\n")
        return f
    except OSError:
        return None


_log = _open_log()
if _log is not None:
    faulthandler.enable(_log, all_threads=True)   # hard crashes (access violations, fatal Python errors)
    if sys.stderr is None or getattr(sys, "frozen", False):
        sys.stderr = _log
    if sys.stdout is None:
        sys.stdout = _log

    def _hook(kind):
        def handler(*args):
            if kind == "thread":
                a = args[0]
                text = "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback))
                where = f"thread {getattr(a.thread, 'name', '?')}"
            else:
                text = "".join(traceback.format_exception(*args))
                where = "main"
            _log.write(f"{time.strftime('%H:%M:%S')} unhandled error in {where}:\n{text}")
        return handler
    sys.excepthook = _hook("main")
    threading.excepthook = _hook("thread")

from remindme.ui.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
