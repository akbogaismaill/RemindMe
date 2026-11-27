import ctypes
import ctypes.wintypes as wt
import hashlib
import hmac
import os
import secrets
import threading
import time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
ITER = 200_000


def make_hash(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, ITER)
    return f"{salt.hex()}:{h.hex()}"


def check(pw, stored):
    try:
        salt, h = stored.split(":")
        got = hashlib.pbkdf2_hmac("sha256", (pw or "").encode("utf-8"), bytes.fromhex(salt), ITER).hex()
        return hmac.compare_digest(got, h)
    except (ValueError, AttributeError):
        return False


def hotkey_loop(callback, vk=ord("L")):
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x0312
    if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
        return False
    msg = wt.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY:
            try:
                callback()
            except Exception:
                pass
    return True


LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)


class KBD(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
kernel32.GetModuleHandleW.restype = wt.HMODULE
user32.GetForegroundWindow.restype = wt.HWND
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.c_void_p]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetClassNameW.argtypes = [wt.HWND, ctypes.c_wchar_p, ctypes.c_int]


def block_keys():
    VK_TAB, VK_ESC, VK_SPACE, VK_F4, VK_LWIN, VK_RWIN, VK_CONTROL = 0x09, 0x1B, 0x20, 0x73, 0x5B, 0x5C, 0x11

    def proc(n, w, l):
        if n == 0:
            k = ctypes.cast(l, ctypes.POINTER(KBD)).contents
            vk, alt = k.vkCode, bool(k.flags & 0x20)
            ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
            if vk in (VK_LWIN, VK_RWIN):
                return 1
            if alt and vk in (VK_TAB, VK_ESC, VK_F4, VK_SPACE):
                return 1
            if ctrl and vk == VK_ESC:
                return 1
        return user32.CallNextHookEx(None, n, w, l)

    cb = HOOKPROC(proc)

    def loop():
        hook = user32.SetWindowsHookExW(13, cb, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            pass
    t = threading.Thread(target=loop, daemon=True)
    t.cb = cb
    t.start()
    return t


def force_front(hwnd, rect, refocus=None, first=False):
    HWND_TOPMOST, SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_FRAMECHANGED = wt.HWND(-1), 0x10, 0x40, 0x20
    x, y, w, h = rect
    user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW | (SWP_FRAMECHANGED if first else 0))
    fg = user32.GetForegroundWindow()
    if fg and fg != hwnd:
        cur = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(fg, None)
        user32.AttachThreadInput(cur, other, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(cur, other, False)
        if refocus:
            refocus()


def keep_front(hwnd, activate=True):
    HWND_TOPMOST, SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = wt.HWND(-1), 0x2, 0x1, 0x10, 0x40
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
    fg = user32.GetForegroundWindow()
    if activate and fg and fg != hwnd and user32.GetWindowThreadProcessId(fg, None) != user32.GetWindowThreadProcessId(hwnd, None):
        cur = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(fg, None)
        user32.AttachThreadInput(cur, other, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(cur, other, False)
        return True
    return False
