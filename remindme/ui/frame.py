import ctypes
import ctypes.wintypes as wt

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QAbstractButton, QLineEdit

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084
HTCAPTION, HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 2, 10, 11, 12, 13, 14, 15, 16, 17
WS_THICKFRAME, WS_CAPTION, WS_MAXIMIZEBOX, WS_MINIMIZEBOX, WS_SYSMENU = 0x40000, 0xC00000, 0x10000, 0x20000, 0x80000
BORDER = 6


class MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wt.RECT * 3), ("lppos", ctypes.c_void_p)]


def enable(widget, dialog=False):
    hwnd = int(widget.winId())
    style = user32.GetWindowLongW(hwnd, -16)
    extra = WS_THICKFRAME | WS_CAPTION | WS_SYSMENU | (0 if dialog else WS_MAXIMIZEBOX | WS_MINIMIZEBOX)
    user32.SetWindowLongW(hwnd, -16, style | extra)
    dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0020 | 0x0002 | 0x0001 | 0x0004 | 0x0010)


def _frame_thickness(hwnd):
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        return user32.GetSystemMetricsForDpi(32, dpi) + user32.GetSystemMetricsForDpi(92, dpi)
    except Exception:
        return user32.GetSystemMetrics(32) + user32.GetSystemMetrics(92)


def overhang(widget):
    try:
        hwnd = int(widget.winId())
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        scr = widget.screen()
        dpr = scr.devicePixelRatio() if scr else 1.0
        mon = user32.MonitorFromWindow(hwnd, 2)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            w = mi.rcWork
            vals = (w.left - r.left, w.top - r.top, r.right - w.right, r.bottom - w.bottom)
            return tuple(max(0, round(v / dpr)) for v in vals)
        b = round(_frame_thickness(hwnd) / dpr)
        return b, b, b, b
    except Exception:
        return 0, 0, 0, 0


def fit_maximized(widget):
    if widget.isMaximized() and not widget.isFullScreen():
        widget.setContentsMargins(*overhang(widget))
    else:
        widget.setContentsMargins(0, 0, 0, 0)


def handle(widget, message, caption_height, resizable=True):
    msg = wt.MSG.from_address(int(message))
    if msg.message == WM_NCCALCSIZE:
        if msg.wParam:


            return True, 0
        return False, 0
    if msg.message == WM_NCHITTEST:
        pos = widget.mapFromGlobal(QCursor.pos())
        x, y, w, h = pos.x(), pos.y(), widget.width(), widget.height()
        if resizable and not widget.isMaximized():
            left, right, top, bottom = x < BORDER, x >= w - BORDER, y < BORDER, y >= h - BORDER
            if top and left:
                return True, HTTOPLEFT
            if top and right:
                return True, HTTOPRIGHT
            if bottom and left:
                return True, HTBOTTOMLEFT
            if bottom and right:
                return True, HTBOTTOMRIGHT
            if left:
                return True, HTLEFT
            if right:
                return True, HTRIGHT
            if top:
                return True, HTTOP
            if bottom:
                return True, HTBOTTOM
        if 0 <= y < caption_height + widget.contentsMargins().top():
            child = widget.childAt(pos)
            interactive = child is not None and (isinstance(child, (QAbstractButton, QLineEdit))
                                                 or isinstance(child.parent(), QAbstractButton))
            if not interactive:
                return True, HTCAPTION
    return False, 0


def dialog_init(dlg):
    # Dialogs drop the white Windows title bar and use the same custom frame as the main window
    dlg.setWindowFlags(dlg.windowFlags() | Qt.FramelessWindowHint)


def dialog_shown(dlg):
    if not dlg.property("_framed"):
        dlg.setProperty("_framed", True)
        enable(dlg, dialog=True)
        from remindme.ui import theme
        theme.style_window(dlg)


def dialog_native(dlg, message):
    try:
        return handle(dlg, message, 56, resizable=False)
    except Exception:
        return False, 0


WM_SYSCOMMAND, SC_MINIMIZE = 0x0112, 0xF020


def is_minimize_command(message):
    """True for the minimize request Windows sends when the taskbar button of the active window is clicked
    (and for Win+Down), so the window can play its own animation instead."""
    try:
        msg = wt.MSG.from_address(int(message))
        return msg.message == WM_SYSCOMMAND and (msg.wParam & 0xFFF0) == SC_MINIMIZE
    except Exception:
        return False
