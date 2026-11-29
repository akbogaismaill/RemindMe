"""Browsers: which programs are browsers, which ones are open, and reopening them with their last session.

Browsers are not taken from a fixed list. Windows registers every installed browser under
Clients\\StartMenuInternet; each one is then sorted by the files next to it: Chromium-based browsers ship
*_elf.dll / chrome.dll and can reopen their last session themselves (--restore-last-session), Firefox-based ones
ship mozglue.dll and are handled in firefox.py from the tabs RemindMe saves."""
import ctypes
import ctypes.wintypes as wt
import glob
import os
import re
import subprocess
import time
import winreg

# used only when Windows has no browser registration at all
_FALLBACK = {"chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "vivaldi.exe", "chromium.exe", "browser.exe"}
_CACHE = {"t": 0.0, "browsers": {}}


def _exe_from_command(cmd):
    cmd = (cmd or "").strip()
    if cmd.startswith('"'):
        return cmd[1:].split('"', 1)[0]
    low = cmd.lower()
    i = low.find(".exe")
    return cmd[:i + 4] if i >= 0 else cmd.split(" ")[0]


def family(exe_path):
    """"chromium", "firefox" or "other", from the files that ship with the browser."""
    d = os.path.dirname(exe_path or "")
    if not os.path.isdir(d):
        return "other"
    for pattern in ("*_elf.dll", os.path.join("*", "*_elf.dll"), os.path.join("*", "chrome.dll"),
                    os.path.join("*", "msedge.dll"), "chrome.dll"):
        if glob.glob(os.path.join(d, pattern)):
            return "chromium"
    if os.path.exists(os.path.join(d, "mozglue.dll")):
        return "firefox"
    return "other"


def installed():
    """{process name: {"path", "family"}} for every browser Windows knows about (cached for 10 minutes)."""
    if time.time() - _CACHE["t"] < 600 and _CACHE["browsers"]:
        return _CACHE["browsers"]
    found = {}
    for hive, key in ((winreg.HKEY_CURRENT_USER, r"SOFTWARE\Clients\StartMenuInternet"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Clients\StartMenuInternet"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Clients\StartMenuInternet")):
        try:
            root = winreg.OpenKey(hive, key)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                exe = _exe_from_command(winreg.QueryValue(root, sub + r"\shell\open\command"))
            except OSError:
                continue
            if os.path.isfile(exe):
                found.setdefault(os.path.basename(exe).lower(), {"path": exe, "family": family(exe)})
    _CACHE.update(t=time.time(), browsers=found)
    return found


def restorable():
    """Process names of the browsers RemindMe can reopen with their last session (the Chromium-based ones)."""
    names = {exe for exe, v in installed().items() if v["family"] == "chromium"}
    return names or set(_FALLBACK)


def is_browser(exe_name):
    return (exe_name or "").lower() in installed() or (exe_name or "").lower() in _FALLBACK

# a browser window whose title is only its empty start page ("New Tab - Google Chrome", "Yeni sekme - Microsoft Edge")
NEW_TAB = re.compile(r"^(new tab|yeni sekme|start page|başlangıç sayfası|speed dial|hızlı arama|startpage)\b", re.I)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindow.argtypes = [wt.HWND, ctypes.c_uint]
user32.GetWindow.restype = wt.HWND
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]


def _exe_path(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        kernel32.CloseHandle(h)
    return None


def open_browsers():
    """{process name: exe path} for browsers that have a visible window right now. A browser that only runs in the
    background (Edge's startup boost, Chrome's background apps) does not count as open."""
    return {exe: v["path"] for exe, v in open_windows().items()}


def open_windows():
    """{process name: {"path": exe path, "titles": [window titles]}} for browsers with a visible window."""
    found, paths, names = {}, {}, restorable()

    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindow(hwnd, 4):   # GW_OWNER: popups and tool windows belong to another window
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in paths:
            paths[pid.value] = _exe_path(pid.value)
        path = paths[pid.value]
        if path:
            name = os.path.basename(path).lower()
            if name in names:
                n = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                found.setdefault(name, {"path": path, "titles": []})["titles"].append(buf.value)
        return True
    user32.EnumWindows(EnumWindowsProc(visit), 0)
    return found


def opened_empty(titles):
    """True when the browser shows a single window that is just its empty new-tab page."""
    return len(titles) == 1 and bool(NEW_TAB.match((titles[0] or "").strip()))


def restore(path):
    """Starts a Chromium browser with the tabs and windows of its last session."""
    subprocess.Popen([path, "--restore-last-session"], creationflags=0x08000000)
