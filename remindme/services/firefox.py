import configparser
import json
import os
import subprocess
import time

APPDATA = os.environ.get("APPDATA", "")
FF_ROOT = os.path.join(APPDATA, "Mozilla", "Firefox")
FF_EXE_CANDIDATES = [r"C:\Program Files\Mozilla Firefox\firefox.exe",
                     r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
                     os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Mozilla Firefox\firefox.exe")]
SKIP = ("about:", "moz-extension:", "chrome:", "resource:", "view-source:about")


def lz4_block(src, size):
    dst = bytearray()
    i, n = 0, len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            for k in range(ml):
                dst.append(dst[start + k])
    return bytes(dst[:size])


def read_mozlz4(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"mozLz40\0":
        raise ValueError("not a mozlz4 file")
    size = int.from_bytes(data[8:12], "little")
    return json.loads(lz4_block(data[12:], size).decode("utf-8"))


def profile_dir():
    ini = configparser.ConfigParser()
    ini.read(os.path.join(FF_ROOT, "profiles.ini"), encoding="utf-8")
    rel = None
    for sec in ini.sections():
        if sec.startswith("Install") and ini[sec].get("Default"):
            rel = ini[sec]["Default"]
            break
    if not rel:
        for sec in ini.sections():
            if ini[sec].get("Default") == "1" and ini[sec].get("Path"):
                rel = ini[sec]["Path"]
                break
    if not rel:
        return None
    p = os.path.join(FF_ROOT, rel) if not os.path.isabs(rel) else rel
    return os.path.normpath(p)


def session_file():
    p = profile_dir()
    if not p:
        return None
    for name in ("sessionstore-backups/recovery.jsonlz4", "sessionstore.jsonlz4"):
        f = os.path.join(p, name)
        if os.path.exists(f):
            return f
    return None


def current_tabs(path=None):
    path = path or session_file()
    if not path:
        return []
    s = read_mozlz4(path)
    out = []
    for w in s.get("windows", []):
        tabs = []
        for t in w.get("tabs", []):
            ents = t.get("entries") or []
            if not ents:
                continue
            k = max(0, min(len(ents), int(t.get("index") or len(ents))) - 1)
            e = ents[k]
            url = e.get("url", "")
            if not url or url.startswith(SKIP):
                continue
            tabs.append({"url": url, "title": e.get("title") or url, "pinned": bool(t.get("pinned"))})
        if tabs:
            out.append({"tabs": tabs, "selected": int(w.get("selected") or 1) - 1})
    return out


def firefox_exe():
    for p in FF_EXE_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def firefox_running():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq firefox.exe", "/NH"], capture_output=True,
                           text=True, timeout=10, creationflags=0x08000000)
        return "firefox.exe" in r.stdout.lower()
    except Exception:
        return False


def open_windows(windows):
    exe = firefox_exe()
    if not exe:
        raise RuntimeError("Firefox not found")
    n = 0
    for w in windows:
        urls = [t["url"] for t in w["tabs"]]
        if not urls:
            continue
        subprocess.Popen([exe, "-new-window", urls[0]], creationflags=0x08000000)
        for chunk in range(1, len(urls), 20):
            time.sleep(4 if chunk == 1 else 0.8)
            args = [exe]
            for u in urls[chunk:chunk + 20]:
                args += ["-new-tab", u]
            subprocess.Popen(args, creationflags=0x08000000)
        n += len(urls)
    return n
