import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import base64
import glob
import math
import webbrowser
import winreg
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from remindme.services import browsers, calendar_import, firefox, lock_screen
from remindme import i18n

FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("RM_DB") or os.path.join(BASE, "data.db")
ASSETS = os.path.join(BASE, "assets")
LOCALES = os.path.join(BASE, "locales")
ICON_PATH = os.path.join(ASSETS, "logo.ico")
MINI_SIZES = {"player": (360, 600), "list": (300, 340)}
MINI_MIN = (200, 80)
POLL = 3
IDLE_LIMIT = 300
APP_TITLE = "RemindMe"
APP_VERSION = "1.0"
APP_AUTHOR = "0x69736D61696C"
APP_YEAR = "2026"
MEDIA_HINT = re.compile(r"youtube|udemy|coursera|khan|btk|vlc|mpv|potplayer|netflix|media player|filmler", re.I)
STUDY_EXT = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv", ".mp3",
             ".pdf", ".pptx", ".ppt", ".docx", ".doc", ".epub", ".odt", ".odp", ".djvu"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
SKIP_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
DEFAULT_COURSES = os.path.join(os.path.expanduser("~"), "Desktop", "Courses")
THUMBS = os.path.join(BASE, "cache", "thumbs")
COVERS = os.path.join(BASE, "cache", "covers")
YT_THUMBS = os.path.join(BASE, "cache", "yt")
MAX_FILES = 3000
APP_ID = "RemindMe.App"
BACKUP_KEEP = 14
DEFAULT_LOCK_PASSWORD = "remindme"
REMIND_DAYS = (7, 3, 1, 0)
STARTUP_BAT = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup\RemindMe.bat")
PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
APP_ENTRY = os.path.join(BASE, "app.py")
if FROZEN or not os.path.exists(PYTHONW):
    PYTHONW = sys.executable
LAUNCH = [sys.executable] if FROZEN else [PYTHONW, APP_ENTRY]

lock = threading.RLock()
conn = None


def norm(s):
    if s is None:
        return ""
    s = str(s).replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    return re.sub(r"\s+", " ", s).strip()


def q(sql, args=()):
    with lock:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def run(sql, args=()):
    with lock:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid


def init_db():
    global conn
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.create_function("contains", 2, lambda hay, needle: 1 if norm(needle) in norm(hay) else 0)
    with lock:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS items(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT DEFAULT 'lesson', unit TEXT DEFAULT 'page',
            total REAL DEFAULT 0, done REAL DEFAULT 0, target REAL, deadline TEXT, deadline_label TEXT,
            priority INTEGER DEFAULT 2, keywords TEXT DEFAULT '', where_left TEXT DEFAULT '',
            source TEXT DEFAULT 'manual', source_url TEXT DEFAULT '', sync TEXT DEFAULT '',
            archived INTEGER DEFAULT 0, created REAL, updated REAL);
        CREATE TABLE IF NOT EXISTS parts(
            id INTEGER PRIMARY KEY, item_id INTEGER, idx INTEGER, title TEXT, ext_id TEXT, url TEXT,
            duration REAL, watched REAL DEFAULT 0, status INTEGER DEFAULT 0, last_seen REAL, done_at REAL);
        CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY, item_id INTEGER, ts REAL, text TEXT, done REAL, seconds INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS activity(
            id INTEGER PRIMARY KEY, start REAL, end REAL, process TEXT, title TEXT, item_id INTEGER, part_id INTEGER);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        CREATE INDEX IF NOT EXISTS ix_act_end ON activity(end);
        CREATE INDEX IF NOT EXISTS ix_act_item ON activity(item_id, end);
        CREATE INDEX IF NOT EXISTS ix_parts_item ON parts(item_id, idx);
        """)
        conn.commit()
    cols = [r["name"] for r in q("PRAGMA table_info(parts)")]
    if "study" not in cols:
        run("ALTER TABLE parts ADD COLUMN study INTEGER DEFAULT 1")
    if "folder" not in cols:
        run("ALTER TABLE parts ADD COLUMN folder TEXT DEFAULT ''")
    if "hidden" not in cols:
        run("ALTER TABLE parts ADD COLUMN hidden INTEGER DEFAULT 0")
    if "mtime" not in cols:
        run("ALTER TABLE parts ADD COLUMN mtime REAL")
    run("""CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT NOT NULL, start TEXT NOT NULL,
           end TEXT, kind TEXT DEFAULT 'other', source TEXT DEFAULT '', created REAL)""")
    if "note" not in [r["name"] for r in q("PRAGMA table_info(events)")]:
        run("ALTER TABLE events ADD COLUMN note TEXT DEFAULT ''")
    run("""CREATE TABLE IF NOT EXISTS fx_sessions(id INTEGER PRIMARY KEY, ts REAL, tabs INTEGER, windows TEXT)""")
    run("""CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, item_id INTEGER, title TEXT DEFAULT '',
           body TEXT DEFAULT '', created REAL, updated REAL)""")
    run("""CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY, at REAL NOT NULL, note TEXT DEFAULT '',
           done INTEGER DEFAULT 0, created REAL)""")
    run("UPDATE items SET sync='' WHERE sync='loading'")
    if not get_setting("lock_hash", ""):
        set_setting("lock_hash", lock_screen.make_hash(DEFAULT_LOCK_PASSWORD))
        set_setting("lock_default", "1")


def get_setting(k, default=""):
    r = q1("SELECT v FROM settings WHERE k=?", (k,))
    return r["v"] if r else default


def set_setting(k, v):
    run("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


LOADING = "Loading…"


def lang():
    if conn is None:
        return "en"
    return "tr" if get_setting("lang", "en") == "tr" else "en"


def T(key, **values):
    return i18n.text(lang(), "server", key, **values)


def unit_name(u):
    return i18n.text(lang(), "units", u)


def translate_error(msg):
    if lang() != "tr" or not isinstance(msg, str):
        return msg
    for en, tr in i18n.section("tr", "errors").items():
        if msg == en or (en.endswith(": ") and msg.startswith(en)):
            return tr + msg[len(en):]
    return msg


BROWSER_SUFFIX = re.compile(
    r"\s+[-—–]\s+(Google Chrome|Mozilla Firefox|Microsoft\u200b? ?Edge|Brave|Opera|Vivaldi|Yandex|Arc)\s*$", re.I)
PROFILE_SUFFIX = re.compile(r"\s+[-—–]\s+(Kişisel|Personal|Profil \d+|Profile \d+|Work|İş)\s*$", re.I)
YT_SUFFIX = re.compile(r"\s+[-—–]\s+YouTube\s*$", re.I)


def strip_browser(t):
    t = t or ""
    for _ in range(2):
        t = BROWSER_SUFFIX.sub("", t)
        t = PROFILE_SUFFIX.sub("", t)
    return re.sub(r"^\(\d+\)\s*", "", t).strip()


def clean_title(t):
    return YT_SUFFIX.sub("  · YouTube", strip_browser(t))


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_seconds():
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(li)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def foreground_window():
    h = user32.GetForegroundWindow()
    if not h:
        return None
    n = user32.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(h, buf, n + 1)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value == os.getpid():
        return "RemindMe.exe", APP_TITLE
    proc = ""
    hp = kernel32.OpenProcess(0x1000, False, pid.value)
    if hp:
        size = wt.DWORD(1024)
        pbuf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(hp, 0, pbuf, ctypes.byref(size)):
            proc = os.path.basename(pbuf.value)
        kernel32.CloseHandle(hp)
    return proc, buf.value


_cache = {"t": 0, "kw": [], "yt": {}, "files": []}


def invalidate_cache():
    _cache["t"] = 0


def load_cache():
    if time.time() - _cache["t"] < 15:
        return _cache
    kw = []
    for it in q("SELECT id,title,keywords FROM items WHERE archived=0"):
        ks = [k.strip() for k in (it["keywords"] or "").split(",") if k.strip()]
        if len(it["title"].strip()) >= 4:
            ks.append(it["title"].strip())
        kw += [(norm(k), it["id"]) for k in ks]
    kw.sort(key=lambda x: -len(x[0]))
    yt, files = {}, []
    for p in q("""SELECT parts.id, parts.item_id, parts.title, parts.ext_id, parts.study, items.source FROM parts
                  JOIN items ON items.id=parts.item_id WHERE items.archived=0 AND parts.hidden=0 ORDER BY parts.item_id, parts.idx"""):
        if p["source"] == "youtube":
            yt.setdefault(norm(p["title"]), p)
        elif p["study"]:
            stem = norm(os.path.splitext(os.path.basename(p["ext_id"]))[0])
            if len(stem) >= 3:
                files.append((stem, p))
    files.sort(key=lambda x: -len(x[0]))
    _cache.update(t=time.time(), kw=kw, yt=yt, files=files)
    return _cache


def match(title):
    c = load_cache()
    base = norm(strip_browser(title))
    yt_title = norm(YT_SUFFIX.sub("", strip_browser(title)))
    if yt_title in c["yt"]:
        p = c["yt"][yt_title]
        return p["item_id"], p
    for stem, p in c["files"]:
        if stem in base:
            return p["item_id"], p
    for k, iid in c["kw"]:
        if k and k in base:
            return iid, None
    return None, None


PLAY = {"item": None, "part": None, "idx": None, "list": None, "seen": 0.0}
PLAY_TIMEOUT = 3 * 3600


def _list_id(url):
    try:
        return (parse_qs(urlparse(url).query).get("list") or [None])[0]
    except ValueError:
        return None


def play_start(p):
    PLAY.update(item=p["item_id"], part=p["id"], idx=p["idx"], list=_list_id(p.get("url") or p.get("source_url") or ""),
                seen=time.time())


def play_seen(p, now=None):
    now = now or time.time()
    if not p or PLAY["item"] != p["item_id"] or now - PLAY["seen"] > PLAY_TIMEOUT:
        return
    PLAY["seen"] = now
    if p["id"] == PLAY["part"]:
        return
    nxt = q1("SELECT MIN(idx) i FROM parts WHERE item_id=? AND hidden=0 AND idx>?", (p["item_id"], PLAY["idx"]))["i"]
    if p["idx"] == nxt:
        run("UPDATE parts SET status=2, done_at=COALESCE(done_at, ?) WHERE id=?", (now, PLAY["part"]))
        refresh_done(p["item_id"])
        invalidate_cache()
    PLAY.update(part=p["id"], idx=p["idx"])


def play_from_tabs(wins):
    if not PLAY["item"] or not PLAY["list"] or time.time() - PLAY["seen"] > PLAY_TIMEOUT:
        return
    for w in wins or []:
        for tab in w.get("tabs", []):
            u = tab.get("url", "")
            if "youtube.com/watch" not in u or _list_id(u) != PLAY["list"]:
                continue
            vid = (parse_qs(urlparse(u).query).get("v") or [None])[0]
            p = q1("SELECT * FROM parts WHERE item_id=? AND ext_id=?", (PLAY["item"], vid)) if vid else None
            if p and p["id"] != PLAY["part"]:
                play_seen(p)
                return


def credit_part(pid, secs, now, moved_on):
    p = q1("SELECT parts.*, items.source FROM parts JOIN items ON items.id=parts.item_id WHERE parts.id=?", (pid,))
    if not p:
        return
    watched = (p["watched"] or 0) + secs
    status = p["status"]
    if p["source"] == "youtube":
        play_seen(p, now)
        status = max(status, 1)
        last = q1("SELECT MAX(idx) m FROM parts WHERE item_id=? AND hidden=0", (p["item_id"],))["m"]
        if (status < 2 and p["idx"] == last and p["duration"] and watched >= 0.9 * p["duration"]
                and PLAY["item"] == p["item_id"]):
            status = 2
        run("UPDATE parts SET watched=?, status=?, last_seen=?, done_at=COALESCE(done_at, CASE WHEN ?=2 THEN ? END) WHERE id=?",
            (watched, status, now, status, now, pid))
        refresh_done(p["item_id"])
        return
    if status < 2:
        thr = 0.45 * p["duration"] if p["duration"] else 600
        status = 2 if watched >= thr else 1
    run("UPDATE parts SET watched=?, status=?, last_seen=?, done_at=COALESCE(done_at, CASE WHEN ?=2 THEN ? END) WHERE id=?",
        (watched, status, now, status, now, pid))
    if moved_on:
        run("""UPDATE parts SET status=2, done_at=? WHERE item_id=? AND idx<? AND status=1 AND watched>=60
               AND (duration IS NULL OR watched >= 0.3*duration)""", (now, p["item_id"], p["idx"]))
    refresh_done(p["item_id"])


def refresh_done(iid):
    r = q1("""SELECT COUNT(*) n, COALESCE(SUM(study=1),0) s, COALESCE(SUM(status=2),0) d,
                     COALESCE(SUM(status=2 AND study=1),0) ds FROM parts WHERE item_id=? AND hidden=0""", (iid,))
    total, done = (r["s"], r["ds"]) if r["s"] else (r["n"], r["d"])
    run("UPDATE items SET done=?, total=?, updated=? WHERE id=? AND source IN ('youtube','folder')",
        (done, total, time.time(), iid))


def tracker():
    last = {"id": None, "key": None, "end": 0.0, "part": None}
    while True:
        try:
            ensure_snap()
            if get_setting("tracking", "0") == "1" and not LOCK["locked"]:
                w = foreground_window()
                now = time.time()
                if w and w[1].strip():
                    proc, title = w
                    skip = (title == APP_TITLE or title in ("Program Manager", "Task Switching", "Görev Değiştirme")
                            or is_excluded(proc, title))
                    if not skip:
                        iid, part = match(title)
                        watching = bool(iid) or bool(MEDIA_HINT.search(title + " " + proc))
                        if idle_seconds() < IDLE_LIMIT or watching:
                            key = (proc, title)
                            gap = now - last["end"]
                            if key == last["key"] and gap < POLL * 4:
                                run("UPDATE activity SET end=? WHERE id=?", (now, last["id"]))
                                secs = gap
                            else:
                                last["id"] = run(
                                    "INSERT INTO activity(start,end,process,title,item_id,part_id) VALUES(?,?,?,?,?,?)",
                                    (now, now, proc, title, iid, part["id"] if part else None))
                                last["key"] = key
                                secs = 0
                            last["end"] = now
                            if part:
                                moved = last["part"] is not None and last["part"] != part["id"]
                                credit_part(part["id"], min(secs, POLL * 2), now, moved)
                                last["part"] = part["id"]
        except Exception as e:
            print("tracker:", e, file=sys.stderr)
        time.sleep(POLL)


def fetch_youtube(url):
    import yt_dlp
    opts = {"extract_flat": "in_playlist", "quiet": True, "skip_download": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
    if info.get("entries") is not None:
        entries = [e for e in info["entries"] if e]
        lid = info.get("id")
    else:
        entries, lid = [info], None
    # any site yt-dlp can read works (YouTube, Vimeo, Dailymotion, SoundCloud…); YouTube keeps its playlist-aware links
    youtube = "youtube" in (info.get("extractor_key") or info.get("extractor") or "").lower() or is_youtube(url)
    if not youtube:
        # outside YouTube the quick listing often has no title or length; ask for each video's details (this runs in
        # the background while the course is added)
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "no_warnings": True}) as y:
            for e in entries[:300]:
                if e.get("title") or not e.get("url"):
                    continue
                try:
                    full = y.extract_info(e["url"], download=False, process=False)
                    e["title"] = full.get("title")
                    e["duration"] = e.get("duration") or full.get("duration")
                except Exception:
                    pass
                if not e.get("title"):
                    slug = urlparse(e["url"]).path.rstrip("/").rsplit("/", 1)[-1]
                    e["title"] = re.sub(r"[-_]+", " ", slug).strip().capitalize() or e.get("id")
    parts = []
    for e in entries:
        t = e.get("title") or ""
        if not e.get("id") or not t.strip() or t in ("[Private video]", "[Deleted video]", "[Unavailable video]"):
            continue
        if youtube:
            u = f"https://www.youtube.com/watch?v={e['id']}" + (f"&list={lid}" if lid else "")
        else:
            u = e.get("webpage_url") or e.get("url") or url
        parts.append({"title": t, "ext_id": e["id"], "url": u, "duration": e.get("duration"), "study": 1, "folder": "", "mtime": None})
    if not parts:
        raise ValueError("No videos found at this link")
    return info.get("title") or T("Playlist"), parts


def is_youtube(url):
    return bool(re.search(r"(^|//|\.)(youtube\.com|youtu\.be)/", url or "", re.I))


def natural_key(s):
    return [int(x) if x.isdigit() else norm(x) for x in re.split(r"(\d+)", s)]


def scan_folder(path):
    if not os.path.isdir(path):
        raise ValueError("Folder not found: " + path)
    found = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("__pycache__", "node_modules", "$recycle.bin")]
        for f in files:
            if f.lower() in SKIP_FILES or f.startswith("~$") or f.startswith("."):
                continue
            found.append(os.path.relpath(os.path.join(root, f), path))
            if len(found) >= MAX_FILES:
                break
    found.sort(key=lambda r: (1 if os.path.dirname(r) else 0, natural_key(os.path.dirname(r)), natural_key(os.path.basename(r))))
    def mt(r):
        try:
            return os.path.getmtime(os.path.join(path, r))
        except OSError:
            return None
    parts = [{"title": os.path.splitext(os.path.basename(r))[0], "ext_id": r, "url": "", "duration": None,
              "study": 1 if os.path.splitext(r)[1].lower() in STUDY_EXT else 0, "folder": os.path.dirname(r), "mtime": mt(r)}
             for r in found]
    return os.path.basename(os.path.normpath(path)), parts


def sync_item(iid, quiet=False):
    it = q1("SELECT * FROM items WHERE id=?", (iid,))
    if not it or it["source"] not in ("youtube", "folder"):
        return
    if not quiet:
        run("UPDATE items SET sync='loading' WHERE id=?", (iid,))
    try:
        name, parts = fetch_youtube(it["source_url"]) if it["source"] == "youtube" else scan_folder(it["source_url"])
        old = {p["ext_id"]: p for p in q("SELECT * FROM parts WHERE item_id=?", (iid,))}
        keep = set()
        for i, p in enumerate(parts, 1):
            if p["ext_id"] in old:
                o = old[p["ext_id"]]
                keep.add(o["id"])
                run("UPDATE parts SET idx=?, title=?, url=?, duration=COALESCE(?, duration), study=?, folder=?, mtime=? WHERE id=?",
                    (i, p["title"], p["url"], p["duration"], p["study"], p["folder"], p["mtime"], o["id"]))
            else:
                run("INSERT INTO parts(item_id,idx,title,ext_id,url,duration,study,folder,mtime) VALUES(?,?,?,?,?,?,?,?,?)",
                    (iid, i, p["title"], p["ext_id"], p["url"], p["duration"], p["study"], p["folder"], p["mtime"]))
        for o in old.values():
            if o["id"] not in keep and not o["watched"] and o["status"] == 0:
                run("DELETE FROM parts WHERE id=?", (o["id"],))
        title = it["title"] if it["title"] and it["title"] != LOADING else name
        run("UPDATE items SET title=?, sync='ok' WHERE id=?", (title, iid))
        refresh_done(iid)
        retro_match(iid)
    except Exception as e:
        msg = str(e).replace("ERROR: ", "")[:200]
        run("UPDATE items SET sync=? WHERE id=?", ("error: " + msg, iid))
    invalidate_cache()


def retro_match(iid):
    invalidate_cache()
    since = time.time() - 30 * 86400
    for r in q("SELECT id,title,start,end FROM activity WHERE (item_id IS NULL OR item_id=?) AND part_id IS NULL AND end>=?",
               (iid, since)):
        m_iid, part = match(r["title"])
        if m_iid == iid:
            run("UPDATE activity SET item_id=?, part_id=? WHERE id=?", (iid, part["id"] if part else None, r["id"]))
            if part:
                credit_part(part["id"], r["end"] - r["start"], r["end"], False)


FIELDS = ["title", "kind", "unit", "total", "done", "target", "deadline", "deadline_label",
          "priority", "keywords", "where_left", "archived", "source", "source_url"]


def today_start():
    return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def enrich(it):
    t0, iid = today_start(), it["id"]
    ls = q1("SELECT title,process,end FROM activity WHERE item_id=? ORDER BY end DESC LIMIT 1", (iid,))
    if ls:
        ls["title"] = clean_title(ls["title"])
    it["last_seen"] = ls
    it["last_log"] = q1("SELECT ts,text,done FROM logs WHERE item_id=? AND text<>'' ORDER BY ts DESC LIMIT 1", (iid,))
    a = q1("""SELECT COALESCE(SUM(end-start),0) total,
                     COALESCE(SUM(CASE WHEN end>=? THEN end-MAX(start,?) ELSE 0 END),0) today
              FROM activity WHERE item_id=?""", (t0, t0, iid))
    m = q1("""SELECT COALESCE(SUM(seconds),0) total, COALESCE(SUM(CASE WHEN ts>=? THEN seconds ELSE 0 END),0) today
              FROM logs WHERE item_id=?""", (t0, iid))
    it["tracked_total"], it["tracked_today"] = a["total"], a["today"]
    it["manual_total"], it["manual_today"] = m["total"], m["today"]
    it["last_part"] = it["next_part"] = None
    it["missing"] = it["source"] == "folder" and not os.path.isdir(it["source_url"] or "")
    it["note_count"] = q1("SELECT COUNT(*) n FROM notes WHERE item_id=?", (iid,))["n"]
    it["custom_cover"] = custom_cover(iid)
    if it["source"] in ("youtube", "folder"):
        lp = q1("""SELECT id,idx,title,ext_id,status,watched,duration,last_seen FROM parts WHERE item_id=? AND last_seen IS NOT NULL
                   ORDER BY last_seen DESC LIMIT 1""", (iid,))
        start = 0 if not lp else (lp["idx"] if lp["status"] < 2 else lp["idx"] + 1)
        nxt = (q1("SELECT id,idx,title,ext_id,duration,watched FROM parts WHERE item_id=? AND status<2 AND study=1 AND hidden=0 AND idx>=? ORDER BY idx LIMIT 1", (iid, start))
               or q1("SELECT id,idx,title,ext_id,duration,watched FROM parts WHERE item_id=? AND status<2 AND study=1 AND hidden=0 ORDER BY idx LIMIT 1", (iid,)))
        it["last_part"], it["next_part"] = lp, nxt
        if it["source"] == "youtube":
            first = q1("SELECT ext_id FROM parts WHERE item_id=? ORDER BY idx LIMIT 1", (iid,))
            # cover thumbnails come from YouTube's image server, so only YouTube lists get one
            it["cover"] = (nxt or lp or first or {}).get("ext_id") if is_youtube(it.get("source_url")) else None
        else:
            pdf = q1("""SELECT id FROM parts WHERE item_id=? AND hidden=0 AND lower(ext_id) LIKE '%.pdf'
                        ORDER BY (id=?) DESC, idx LIMIT 1""", (iid, (nxt or {}).get("id", -1)))
            it["cover_part"] = pdf["id"] if pdf else None
        it["file_count"] = q1("SELECT COUNT(*) n FROM parts WHERE item_id=? AND hidden=0", (iid,))["n"]
        it["hidden_count"] = q1("SELECT COUNT(*) n FROM parts WHERE item_id=? AND hidden=1", (iid,))["n"]
    return it


def list_items(archived=0):
    return [enrich(it) for it in q("SELECT * FROM items WHERE archived=? ORDER BY priority, deadline IS NULL, deadline", (archived,))]


def save_item(data, iid=None):
    vals = {k: data[k] for k in FIELDS if k in data}
    for k in ("total", "done", "target"):
        if k in vals:
            vals[k] = float(vals[k]) if vals[k] not in ("", None) else (None if k == "target" else 0)
    if "deadline" in vals and not vals["deadline"]:
        vals["deadline"] = None
    src = vals.get("source")
    if src == "youtube":
        vals.update(kind="video", unit="video")
    elif src == "folder":
        vals.update(kind="course", unit="file")
    if src in ("youtube", "folder"):
        vals.pop("total", None)
        vals.pop("done", None)
        if not (vals.get("title") or "").strip():
            vals["title"] = LOADING
    vals["updated"] = time.time()
    resync = False
    if iid is None:
        vals["created"] = vals["updated"]
        iid = run(f"INSERT INTO items({','.join(vals)}) VALUES({','.join('?' * len(vals))})", tuple(vals.values()))
        resync = src in ("youtube", "folder")
    else:
        old = q1("SELECT source_url FROM items WHERE id=?", (iid,))
        run(f"UPDATE items SET {','.join(f'{k}=?' for k in vals)} WHERE id=?", (*vals.values(), iid))
        resync = "source_url" in vals and old and old["source_url"] != vals["source_url"]
    invalidate_cache()
    if resync:
        run("UPDATE items SET sync='loading' WHERE id=?", (iid,))
        threading.Thread(target=sync_item, args=(iid,), daemon=True).start()
    elif "keywords" in vals or "title" in vals:
        threading.Thread(target=retro_match, args=(iid,), daemon=True).start()
    return enrich(q1("SELECT * FROM items WHERE id=?", (iid,)))


def add_log(iid, data):
    now = time.time()
    text = (data.get("text") or "").strip()
    done = data.get("done")
    done = float(done) if done not in ("", None) else None
    seconds = int(data.get("seconds") or 0)
    run("INSERT INTO logs(item_id,ts,text,done,seconds) VALUES(?,?,?,?,?)", (iid, now, text, done, seconds))
    sets, args = ["updated=?"], [now]
    it = q1("SELECT source FROM items WHERE id=?", (iid,))
    if done is not None and it and it["source"] == "manual":
        sets.append("done=?"); args.append(done)
    if text:
        sets.append("where_left=?"); args.append(text)
    run(f"UPDATE items SET {','.join(sets)} WHERE id=?", (*args, iid))
    return enrich(q1("SELECT * FROM items WHERE id=?", (iid,)))


def activity(day=None, item_id=None, limit=400):
    if item_id:
        rows = q("SELECT * FROM activity WHERE item_id=? ORDER BY end DESC LIMIT ?", (item_id, limit))
    else:
        d = datetime.strptime(day, "%Y-%m-%d") if day else datetime.now()
        t0 = d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        rows = q("SELECT * FROM activity WHERE end>=? AND start<? ORDER BY end DESC LIMIT ?", (t0, t0 + 86400, limit))
    rows = [r for r in rows if r["end"] - r["start"] >= 5]
    apps = {}
    for r in rows:
        r["clean"] = clean_title(r["title"])
        apps[r["process"]] = apps.get(r["process"], 0) + r["end"] - r["start"]
    return {"rows": rows, "apps": sorted(apps.items(), key=lambda x: -x[1])}


def week_usage(days=7):
    """Tracked time per day for the last `days` days: [(date, total seconds, seconds on courses), ...]."""
    t_end = today_start() + 86400
    t0 = t_end - days * 86400
    out = [[datetime.fromtimestamp(t0 + i * 86400).date(), 0.0, 0.0] for i in range(days)]
    for r in q("SELECT start, end, item_id FROM activity WHERE end>=? AND start<? AND end-start>=5", (t0, t_end)):
        s, e = max(r["start"], t0), min(r["end"], t_end)
        while s < e:
            i = int((s - t0) // 86400)
            cut = min(e, t0 + (i + 1) * 86400)
            out[i][1] += cut - s
            if r["item_id"]:
                out[i][2] += cut - s
            s = cut
    return [tuple(x) for x in out]


def search(s):
    s = (s or "").strip()
    if not s:
        return {"items": [], "parts": [], "logs": [], "activity": [], "notes": []}
    items = q("""SELECT id,title,kind,where_left,done,total,unit FROM items
                 WHERE contains(title,?) OR contains(where_left,?) OR contains(keywords,?) LIMIT 10""", (s, s, s))
    parts = q("""SELECT parts.id,parts.idx,parts.title,parts.status,parts.last_seen,parts.item_id,items.title item
                 FROM parts JOIN items ON items.id=parts.item_id WHERE contains(parts.title,?)
                 ORDER BY parts.last_seen IS NULL, parts.last_seen DESC LIMIT 15""", (s,))
    logs = q("""SELECT logs.id,logs.ts,logs.text,logs.item_id,items.title item FROM logs JOIN items ON items.id=logs.item_id
                WHERE contains(logs.text,?) ORDER BY ts DESC LIMIT 15""", (s,))
    notes = q("""SELECT notes.id, notes.title, notes.body, notes.item_id, notes.updated, items.title item FROM notes
                 LEFT JOIN items ON items.id=notes.item_id WHERE contains(notes.title,?) OR contains(notes.body,?)
                 ORDER BY notes.updated DESC LIMIT 15""", (s, s))
    acts = q("""SELECT title,process,item_id,MAX(end) end,SUM(end-start) dur FROM activity
                WHERE contains(title,?) GROUP BY title ORDER BY end DESC LIMIT 20""", (s,))
    for a in acts:
        a["clean"] = clean_title(a["title"])
    return {"items": items, "parts": parts, "logs": logs, "activity": acts, "notes": notes}


def thumb(pid):
    p = q1("SELECT parts.ext_id, items.source_url, items.source FROM parts JOIN items ON items.id=parts.item_id WHERE parts.id=?", (pid,))
    if not p or p["source"] != "folder":
        return None
    fp = os.path.join(p["source_url"], p["ext_id"])
    ext = os.path.splitext(fp)[1].lower()
    if not os.path.isfile(fp):
        return None
    if ext in IMG_EXT:
        if os.path.getsize(fp) > 15_000_000:
            return None
        with open(fp, "rb") as f:
            return f.read(), {".png": "image/png", ".gif": "image/gif", ".webp": "image/webp"}.get(ext, "image/jpeg")
    if ext != ".pdf":
        return None
    os.makedirs(THUMBS, exist_ok=True)
    import hashlib
    key = hashlib.md5(os.path.normcase(fp).encode("utf-8")).hexdigest()[:16]
    out = os.path.join(THUMBS, f"{key}_{int(os.path.getmtime(fp))}.png")
    if not os.path.exists(out):
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        with fitz.open(fp) as doc:
            page = doc[0]
            z = 360 / max(page.rect.width, 1)
            page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False).save(out)
    with open(out, "rb") as f:
        return f.read(), "image/png"


def bulk_parts(iid, d):
    st = int(d.get("status", 2) or 0)
    now = time.time()
    if d.get("upto") is not None:
        where, args = "item_id=? AND idx<=?", [iid, int(d["upto"])]
    else:
        ids = [int(x) for x in d.get("ids", [])][:5000]
        if not ids:
            return {"ok": True, "n": 0}
        where, args = f"item_id=? AND id IN ({','.join('?' * len(ids))})", [iid, *ids]
    if "hidden" in d:
        run(f"UPDATE parts SET hidden=? WHERE {where}", (1 if d["hidden"] else 0, *args))
    elif st == 2:
        run(f"UPDATE parts SET status=2, done_at=COALESCE(done_at, ?) WHERE {where}", (now, *args))
    else:
        run(f"UPDATE parts SET status=0, done_at=NULL, watched=0 WHERE {where}", tuple(args))
    refresh_done(iid)
    return {"ok": True}


def notes_list(item_id=None):
    sql = """SELECT notes.*, items.title item FROM notes LEFT JOIN items ON items.id=notes.item_id"""
    if item_id:
        return q(sql + " WHERE notes.item_id=? ORDER BY notes.updated DESC", (item_id,))
    return q(sql + " ORDER BY notes.updated DESC LIMIT 500")


def note_save(d, nid=None):
    now = time.time()
    if nid is None:
        nid = run("INSERT INTO notes(item_id,title,body,created,updated) VALUES(?,?,?,?,?)",
                  (d.get("item_id") or None, d.get("title", ""), d.get("body", ""), now, now))
    else:
        sets, args = [], []
        for k in ("title", "body", "item_id"):
            if k in d:
                sets.append(f"{k}=?"); args.append(d[k] or (None if k == "item_id" else ""))
        if sets:
            run(f"UPDATE notes SET {','.join(sets)}, updated=? WHERE id=?", (*args, now, nid))
    return q1("SELECT notes.*, items.title item FROM notes LEFT JOIN items ON items.id=notes.item_id WHERE notes.id=?", (nid,))


def _pkey(p):
    return os.path.normcase(os.path.normpath(p))


def import_courses():
    base = get_setting("courses_dir", DEFAULT_COURSES)
    if not base or not os.path.isdir(base):
        return []
    ignored = set(json.loads(get_setting("import_ignore", "[]")))
    have = {_pkey(r["source_url"]) for r in q("SELECT source_url FROM items WHERE source='folder'")}
    added = []
    for name in sorted(os.listdir(base), key=natural_key):
        full = os.path.join(base, name)
        if not os.path.isdir(full) or name.startswith(".") or _pkey(full) in have or _pkey(full) in ignored:
            continue
        now = time.time()
        iid = run("""INSERT INTO items(title,kind,unit,source,source_url,priority,sync,created,updated)
                     VALUES(?,?,?,?,?,?,?,?,?)""", (name, "course", "file", "folder", full, 2, "loading", now, now))
        sync_item(iid)
        added.append(name)
    return added


def importer():
    while True:
        try:
            import_courses()
            for it in q("SELECT id FROM items WHERE source='folder' AND archived=0"):
                sync_item(it["id"], quiet=True)
        except Exception as e:
            print("importer:", e, file=sys.stderr)
        time.sleep(300)


def open_part(pid):
    p = q1("SELECT parts.*, items.source, items.source_url FROM parts JOIN items ON items.id=parts.item_id WHERE parts.id=?", (pid,))
    if not p:
        raise ValueError("Not found")
    if p["source"] == "youtube":
        play_start(p)
        t = resume_at(p)
        url = p["url"]
        if t:
            url += ("&" if "?" in url else "?") + f"t={t}s"
        webbrowser.open(url)
        return {"ok": True, "t": t}
    os.startfile(os.path.join(p["source_url"], p["ext_id"]))
    return {"ok": True, "t": 0}


def resume_at(p):
    w = p["watched"] or 0
    if p["status"] >= 2 or w < 30:
        return 0
    t = int(w) - 10
    if p["duration"] and t > p["duration"] - 20:
        return 0
    return max(0, t)


SNAP = {"day": None, "done": {}}


def ensure_snap():
    day = datetime.now().strftime("%Y-%m-%d")
    if SNAP["day"] == day:
        return SNAP["done"]
    saved = json.loads(get_setting("snap", "{}") or "{}")
    if saved.get("day") == day:
        done = {int(k): v for k, v in saved.get("done", {}).items()}
    else:
        done = {r["id"]: r["done"] or 0 for r in q("SELECT id, done FROM items")}
        set_setting("snap", json.dumps({"day": day, "done": done}))
    SNAP.update(day=day, done=done)
    return done


def snap_of(iid, done):
    d = ensure_snap()
    if iid not in d:
        d[iid] = done
        set_setting("snap", json.dumps({"day": SNAP["day"], "done": d}))
    return d[iid]


def parse_dl(v):
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def today_plan():
    now, out = datetime.now(), []
    for it in q("SELECT * FROM items WHERE archived=0 AND deadline IS NOT NULL AND deadline<>''"):
        dl = parse_dl(it["deadline"])
        if not dl or dl <= now:
            continue
        done = it["done"] or 0
        target = it["target"] if it["target"] not in (None, "") else (it["total"] or 0)
        start = snap_of(it["id"], done)
        remain_start = max(0.0, target - start)
        if remain_start <= 0:
            continue
        days = (dl.date() - now.date()).days
        quota = math.ceil(remain_start / max(1, days))
        unit = "video" if it["source"] == "youtube" else "file" if it["source"] == "folder" else (it["unit"] or "page")
        out.append({"id": it["id"], "title": it["title"], "unit": unit, "quota": quota,
                    "done": round(max(0.0, done - start), 1), "days": days, "remain": max(0.0, target - done),
                    "label": it["deadline_label"] or "", "deadline": it["deadline"]})
    out.sort(key=lambda x: (x["days"], x["title"]))
    return out


def _xml(t):
    return (str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def register_app_id():
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}") as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_TITLE)
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, os.path.join(ASSETS, "logo.png"))
    except OSError as e:
        print("appid:", e, file=sys.stderr)


def ensure_desktop_shortcut():
    # Only the built RemindMe.exe makes the shortcut. Running app.py from source has its own data file, and it
    # must never point the desktop shortcut away from the installed exe.
    if not FROZEN or get_setting("desktop_shortcut", "") == "1":
        return
    icon = os.path.join(ASSETS, "app-icon.ico")
    if not os.path.isfile(icon):
        icon = ICON_PATH
    ps = ("$d=[Environment]::GetFolderPath('Desktop');"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d ($env:RM_NAME + '.lnk')));"
          "$s.TargetPath=$env:RM_EXE; $s.Arguments=$env:RM_ARGS;"
          "$s.WorkingDirectory=$env:RM_BASE; $s.IconLocation=$env:RM_ICON; $s.Description=$env:RM_NAME; $s.Save()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=30,
                           env={**os.environ, "RM_NAME": APP_TITLE, "RM_EXE": PYTHONW, "RM_ARGS": "" if FROZEN else f'"{APP_ENTRY}"',
                                "RM_BASE": BASE, "RM_ICON": icon}, creationflags=0x08000000)
        if r.returncode == 0:
            set_setting("desktop_shortcut", "1")
        else:
            print("shortcut:", r.stderr.decode("utf-8", "replace"), file=sys.stderr)
    except Exception as e:
        print("shortcut:", e, file=sys.stderr)


def notify(title, body):
    xml = (f'<toast><visual><binding template="ToastGeneric"><text>{_xml(title)}</text>'
           f'<text>{_xml(body)}</text></binding></visual></toast>')
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] > $null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml('" + xml.replace("'", "''") + "');"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('" + APP_ID + "')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
                       capture_output=True, timeout=30, creationflags=0x08000000)
    return r.returncode == 0


def fmt_n(x):
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def check_reminders():
    if get_setting("notify", "1") != "1":
        return
    now = datetime.now()
    if not 9 <= now.hour < 22:
        return
    sent = json.loads(get_setting("notified", "[]") or "[]")
    new = []
    for it in q("SELECT * FROM items WHERE archived=0 AND deadline IS NOT NULL AND deadline<>''"):
        dl = parse_dl(it["deadline"])
        if not dl or dl <= now:
            continue
        days = (dl.date() - now.date()).days
        key = f'{it["id"]}|{it["deadline"]}|{days}'
        if days not in REMIND_DAYS or key in sent:
            continue
        target = it["target"] if it["target"] not in (None, "") else (it["total"] or 0)
        remain = max(0, target - (it["done"] or 0))
        unit = unit_name("video" if it["source"] == "youtube" else "file" if it["source"] == "folder" else (it["unit"] or "page"))
        if days == 0:
            when = T("today at {time}", time=f"{dl:%H:%M}")
        elif days == 1:
            when = T("tomorrow at {time}", time=f"{dl:%H:%M}")
        else:
            when = T("in {n} days", n=days)
        label = it["deadline_label"] or T("Exam")
        if remain > 0:
            rest = T("{n} {unit} left", n=fmt_n(remain), unit=unit)
            if days > 1:
                per = math.ceil(remain / days)
                rest += T(", {n} {unit} per day", n=per, unit=unit)
        else:
            rest = T("Target reached, time to review")
        if notify(f"{label} {when}: {it['title']}", rest):
            new.append(key)
    check_event_reminders(sent, new)
    day = now.strftime("%Y-%m-%d")
    if now.hour >= 20 and get_setting("evening_sent", "") != day:
        left = [p for p in today_plan() if p["done"] < p["quota"]]
        if left:
            txt = ", ".join(f'{p["title"]} {fmt_n(p["quota"] - p["done"])} {unit_name(p["unit"])}' for p in left[:3])
            notify(T("{n} courses left in today's plan", n=len(left)), txt)
        set_setting("evening_sent", day)
    if new:
        set_setting("notified", json.dumps((sent + new)[-300:]))


EV_KINDS = {"exam", "holiday", "registration", "term", "other"}


def _ev_clean(e):
    title = (e.get("title") or "").strip()
    start = (e.get("start") or "")[:10]
    end = (e.get("end") or "")[:10] or None
    datetime.strptime(start, "%Y-%m-%d")
    if end:
        datetime.strptime(end, "%Y-%m-%d")
        if end < start:
            start, end = end, start
        if end == start:
            end = None
    if not title:
        raise ValueError("Event title is empty")
    kind = e.get("kind") if e.get("kind") in EV_KINDS else calendar_import.kind_of(title)
    return title, start, end, kind, (e.get("note") or "").strip()


def events_save(d):
    now = time.time()
    if "events" in d:
        src = (d.get("source") or "").strip()
        if d.get("replace") and src:
            run("DELETE FROM events WHERE source=?", (src,))
        n = 0
        for e in d["events"]:
            try:
                vals = _ev_clean(e)
            except ValueError:
                continue
            run("INSERT INTO events(title,start,end,kind,note,source,created) VALUES(?,?,?,?,?,?,?)",
                (*vals, src, now))
            n += 1
        return {"added": n}
    eid = run("INSERT INTO events(title,start,end,kind,note,source,created) VALUES(?,?,?,?,?,?,?)",
              (*_ev_clean(d), d.get("source", ""), now))
    return q1("SELECT * FROM events WHERE id=?", (eid,))


def events_list():
    return {"events": q("SELECT * FROM events ORDER BY start, title"),
            "sources": q("SELECT source, COUNT(*) n FROM events WHERE source<>'' GROUP BY source ORDER BY MAX(created) DESC")}


def check_event_reminders(sent, new):
    today = datetime.now().date()
    for e in q("SELECT * FROM events WHERE start>=?", (today.isoformat(),)):
        days = (datetime.strptime(e["start"], "%Y-%m-%d").date() - today).days
        when_days = REMIND_DAYS if e["kind"] in ("exam", "registration") else (1, 0)
        key = f'ev{e["id"]}|{e["start"]}|{days}'
        if days not in when_days or key in sent:
            continue
        when = T("today") if days == 0 else T("tomorrow") if days == 1 else T("in {n} days", n=days)
        rng = ""
        if e["end"]:
            de = datetime.strptime(e["end"], "%Y-%m-%d")
            rng = f"{datetime.strptime(e['start'], '%Y-%m-%d'):%d.%m} – {de:%d.%m.%Y}"
        if notify(f"{e['title']} {when}", " · ".join(x for x in (rng, e.get("note") or "") if x) or T("Academic calendar")):
            new.append(key)


FX = {"running": None, "mtime": 0, "quiet_until": 0}


def boot_time():
    k = ctypes.windll.kernel32
    k.GetTickCount64.restype = ctypes.c_uint64
    return time.time() - k.GetTickCount64() / 1000


def fx_last():
    try:
        return json.loads(get_setting("fx_last", "") or "null")
    except ValueError:
        return None


def fx_urls(windows):
    return [t["url"] for w in windows or [] for t in w["tabs"]]


def fx_archive(last):
    if not last or not last.get("windows"):
        return
    prev = q1("SELECT windows FROM fx_sessions ORDER BY ts DESC LIMIT 1")
    if prev and fx_urls(json.loads(prev["windows"])) == fx_urls(last["windows"]):
        run("UPDATE fx_sessions SET ts=? WHERE id=(SELECT id FROM fx_sessions ORDER BY ts DESC LIMIT 1)", (last["ts"],))
    else:
        run("INSERT INTO fx_sessions(ts,tabs,windows) VALUES(?,?,?)",
            (last["ts"], len(fx_urls(last["windows"])), json.dumps(last["windows"], ensure_ascii=False)))
    run("DELETE FROM fx_sessions WHERE id NOT IN (SELECT id FROM fx_sessions ORDER BY ts DESC LIMIT 10)")


def fx_open(windows, into_running=False):
    FX["quiet_until"] = time.time() + 90
    if into_running and windows:
        exe = firefox.firefox_exe()
        urls = [t["url"] for t in windows[0]["tabs"]]
        for i in range(0, len(urls), 20):
            args = [exe]
            for u in urls[i:i + 20]:
                args += ["-new-tab", u]
            subprocess.Popen(args, creationflags=0x08000000)
            time.sleep(0.6)
        return len(urls) + firefox.open_windows(windows[1:])
    return firefox.open_windows(windows)


def fx_watcher():
    time.sleep(5)
    try:
        last, boot = fx_last(), boot_time()
        if (get_setting("fx_boot", "1") == "1" and last and last.get("windows") and last["ts"] < boot
                and abs(float(get_setting("fx_restored_boot", "0") or 0) - boot) > 120):
            set_setting("fx_restored_boot", boot)
            time.sleep(max(0, 25 - (time.time() - boot)))
            if not firefox.firefox_running():
                n = fx_open(last["windows"])
                notify(T("Browser tabs restored"), T("The tabs that were open before the shutdown were reopened."))
            else:
                FX["fresh"] = boot
    except Exception as e:
        print("fx boot:", e, file=sys.stderr)
    while True:
        try:
            running = firefox.firefox_running()
            was = FX["running"]
            if running:
                if was is False:
                    FX["fresh"] = time.time() - 2
                f = firefox.session_file()
                mt = os.path.getmtime(f) if f else 0
                fresh = FX.get("fresh", 0)
                if f and mt != FX["mtime"] and (not fresh or mt > fresh):
                    FX["mtime"] = mt
                    wins = firefox.current_tabs(f)
                    try:
                        play_from_tabs(wins)
                    except Exception as e:
                        print("play:", e, file=sys.stderr)
                    n = len(fx_urls(wins))
                    last = fx_last()
                    if fresh:
                        FX["fresh"] = 0
                        if (time.time() > FX["quiet_until"] and get_setting("fx_reopen", "1") == "1" and n <= 1
                                and last and len(fx_urls(last.get("windows"))) > 1):
                            fx_open(last["windows"], into_running=True)
                            notify(T("Browser tabs restored"), T("The tabs from your last session were reopened."))
                            wins = []
                    if n and wins:
                        set_setting("fx_last", json.dumps({"ts": time.time(), "windows": wins}, ensure_ascii=False))
                if FX.get("fresh") and time.time() - FX["fresh"] > 180:
                    FX["fresh"] = 0
            elif was:
                fx_archive(fx_last())
            FX["running"] = running
        except Exception as e:
            print("fx:", e, file=sys.stderr)
        time.sleep(15)


def fx_info():
    last = fx_last()
    hist = [{"id": r["id"], "ts": r["ts"], "tabs": r["tabs"]} for r in q("SELECT id,ts,tabs FROM fx_sessions ORDER BY ts DESC")]
    return {"boot": get_setting("fx_boot", "1") == "1", "reopen": get_setting("fx_reopen", "1") == "1",
            "found": bool(firefox.session_file()), "running": bool(FX["running"]),
            "last": last, "history": hist}


LOCK = {"locked": False, "proc": None}


def lock_has():
    return bool(get_setting("lock_hash", ""))


def lock_spawn():
    p = LOCK["proc"]
    if p and p.poll() is None:
        return
    LOCK["proc"] = subprocess.Popen(LAUNCH + ["--lock"], cwd=BASE,
                                    creationflags=0x08000000)


def lock_now(accent=None):
    if not lock_has():
        raise ValueError("Set a lock password first")
    if accent in ("red", "blue", "graphite", "green"):
        set_setting("lock_accent", accent)
    LOCK["locked"] = True
    lock_spawn()
    return {"locked": True}


def lock_guard():
    while True:
        try:
            p = LOCK["proc"]
            if LOCK["locked"] and p is not None and p.poll() == 0:
                LOCK.update(locked=False, proc=None)
            elif LOCK["locked"]:
                lock_spawn()
        except Exception as e:
            print("lock:", e, file=sys.stderr)
        time.sleep(1.5)


def lock_hotkey():
    def fire():
        if LOCK["locked"]:
            return
        if lock_has():
            lock_now()
        else:
            notify(T("No lock password"),
                   T("Set one in Settings > Screen Lock."))
    if not lock_screen.hotkey_loop(fire):
        print("lock: Ctrl+Alt+L is already registered by another program", file=sys.stderr)


LOCK_BG_TYPES = {b"\xff\xd8\xff": (".jpg", "image/jpeg"), b"\x89PNG": (".png", "image/png")}


def lock_bg_file():
    for ext in (".jpg", ".png", ".webp"):
        f = os.path.join(BASE, "lock-bg" + ext)
        if os.path.exists(f):
            return f
    return None


def lock_bg_kind(data):
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    for magic, kind in LOCK_BG_TYPES.items():
        if data.startswith(magic):
            return kind
    return None


def lock_bg_save(data):
    kind = lock_bg_kind(data)
    if not kind:
        raise ValueError("Only JPG, PNG or WEBP images are supported")
    old = lock_bg_file()
    if old:
        os.remove(old)
    with open(os.path.join(BASE, "lock-bg" + kind[0]), "wb") as f:
        f.write(data)
    set_setting("lock_bg_ver", int(time.time()))
    return {"ok": True}


def backup_dir():
    return get_setting("backup_dir", "") or os.path.join(BASE, "backups")


def backup_files():
    return sorted(glob.glob(os.path.join(backup_dir(), "remindme-*.db")))


def do_backup():
    d = backup_dir()
    os.makedirs(d, exist_ok=True)
    final = os.path.join(d, f"remindme-{datetime.now():%Y-%m-%d}.db")
    tmp = final + ".tmp"
    dst = sqlite3.connect(tmp)
    try:
        with lock:
            conn.backup(dst)
    finally:
        dst.close()
    os.replace(tmp, final)
    for old in backup_files()[:-BACKUP_KEEP]:
        try:
            os.remove(old)
        except OSError:
            pass
    set_setting("last_backup", time.time())
    return final


def scheduler():
    time.sleep(15)
    while True:
        try:
            ensure_snap()
            last = float(get_setting("last_backup", "0") or 0)
            if datetime.fromtimestamp(last).date() != datetime.now().date():
                do_backup()
            check_reminders()
        except Exception as e:
            print("scheduler:", e, file=sys.stderr)
        time.sleep(600)


def settings_get():
    return {"tracking": get_setting("tracking", "0") == "1", "ignore": get_setting("ignore", ""),
            "autostart": os.path.exists(STARTUP_BAT), "db": DB_PATH,
            "courses_dir": get_setting("courses_dir", DEFAULT_COURSES),
            "notify": get_setting("notify", "1") == "1",
            "backup_dir": backup_dir(), "backup_count": len(backup_files()),
            "last_backup": float(get_setting("last_backup", "0") or 0),
            "onedrive": os.environ.get("OneDrive", ""), "lang": lang()}


def settings_set(d):
    if "tracking" in d:
        set_setting("tracking", "1" if d["tracking"] else "0")
    if "ignore" in d:
        set_setting("ignore", d["ignore"])
    if "courses_dir" in d:
        set_setting("courses_dir", (d["courses_dir"] or "").strip().strip('"'))
    if "notify" in d:
        set_setting("notify", "1" if d["notify"] else "0")
    if "lang" in d:
        set_setting("lang", "tr" if d["lang"] == "tr" else "en")
        register_app_id()
    if "fx_boot" in d:
        set_setting("fx_boot", "1" if d["fx_boot"] else "0")
    if "fx_reopen" in d:
        set_setting("fx_reopen", "1" if d["fx_reopen"] else "0")
    if "backup_dir" in d:
        set_setting("backup_dir", (d["backup_dir"] or "").strip().strip('"'))
    if "autostart" in d:
        if d["autostart"]:
            with open(STARTUP_BAT, "w", encoding="utf-8") as f:
                f.write('@echo off\r\nstart "" ' + " ".join(f'"{a}"' for a in LAUNCH) + ' --tray\r\n')
        elif os.path.exists(STARTUP_BAT):
            os.remove(STARTUP_BAT)
    return settings_get()


def is_auto(it):
    return it.get("source") in ("youtube", "folder")


def derive(it):
    total = float(it.get("total") or 0)
    done = float(it.get("done") or 0)
    target = float(it["target"]) if it.get("target") not in (None, "") else total
    pct = min(100.0, done / total * 100) if total else 0.0
    remain = max(0.0, target - done)
    days_left = per_day = None
    dl = parse_dl(it.get("deadline"))
    if dl:
        days_left = (dl - datetime.now()).total_seconds() / 86400
        if days_left > 0:
            per_day = remain / max(1, math.ceil(days_left))
    score = {1: 30, 2: 15, 3: 5}.get(it.get("priority"), 15)
    if days_left is not None and days_left > 0:
        score += 60 / max(days_left, 0.5)
        if remain > 0:
            score += min(30, per_day)
    if total and done >= total:
        score -= 60
    last_ts = max((it.get("last_seen") or {}).get("end") or 0, (it.get("last_log") or {}).get("ts") or 0,
                  (it.get("last_part") or {}).get("last_seen") or 0, it.get("updated") or 0)
    it.update(total=total, done=done, target=target, pct=pct, remain=remain, days_left=days_left, per_day=per_day,
              score=score, last_ts=last_ts, finished=bool(total and done >= total),
              time=(it.get("tracked_total") or 0) + (it.get("manual_total") or 0),
              today=(it.get("tracked_today") or 0) + (it.get("manual_today") or 0))
    return it


def items():
    return [derive(it) for it in list_items()]


def focus_item(all_items):
    open_items = [i for i in all_items if not i["finished"]]
    return max(open_items, key=lambda i: i["last_ts"]) if open_items else None


def resume(it):
    if is_auto(it) and it.get("next_part"):
        return open_part(it["next_part"]["id"])
    return {"ok": False}


def mmss(sec):
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def reminder_add(at, note):
    note = (note or "").strip()
    if not note:
        raise ValueError(T("Write what you want to be reminded of"))
    if at <= time.time() - 60:
        raise ValueError(T("Pick a time in the future"))
    return run("INSERT INTO reminders(at,note,done,created) VALUES(?,?,0,?)", (float(at), note, time.time()))


def reminders_list(limit_done=10):
    upcoming = q("SELECT * FROM reminders WHERE done=0 ORDER BY at")
    past = q("SELECT * FROM reminders WHERE done=1 ORDER BY at DESC LIMIT ?", (limit_done,))
    return upcoming, past


def reminder_delete(rid):
    run("DELETE FROM reminders WHERE id=?", (rid,))


def reminder_checker():
    """Shows a Windows notification when a reminder's time comes. Runs every 15 seconds."""
    while True:
        try:
            for r in q("SELECT * FROM reminders WHERE done=0 AND at<=?", (time.time(),)):
                run("UPDATE reminders SET done=1 WHERE id=?", (r["id"],))
                when = datetime.fromtimestamp(r["at"]).strftime("%d.%m.%Y %H:%M")
                notify(T("Reminder") + " \u00b7 " + when, r["note"])
        except Exception as e:
            print("reminders:", e, file=sys.stderr)
        time.sleep(15)


def trim_memory():
    """Frees what Python no longer uses and hands the idle part of the working set back to Windows.
    Called when the window goes to the tray or the taskbar; pages come back on demand when it is used again."""
    import gc
    gc.collect()
    try:
        # -1 is the "current process" pseudo-handle; passing it as a HANDLE avoids changing shared ctypes prototypes
        ctypes.windll.psapi.EmptyWorkingSet(wt.HANDLE(-1))
    except Exception as e:
        print("trim:", e, file=sys.stderr)


BROWSER = {"prev_alive": 0.0}


def browsers_seen():
    try:
        return json.loads(get_setting("browsers_seen", "{}") or "{}")
    except ValueError:
        return {}


def browser_watcher():
    """Remembers which browsers are open (every 15 s, together with a "RemindMe was alive" time). After the computer
    starts again, the browsers that were still open when it went down are reopened with their last session.
    Firefox is restored by fx_watcher from the tabs RemindMe saved itself."""
    time.sleep(8)
    try:
        boot, prev = boot_time(), BROWSER["prev_alive"]
        if (get_setting("fx_boot", "1") == "1" and prev and prev < boot and time.time() - boot < APPS_BOOT_WINDOW
                and abs(float(get_setting("browsers_restored_boot", "0") or 0) - boot) > 120):
            set_setting("browsers_restored_boot", boot)
            was_open = {exe: v for exe, v in browsers_seen().items() if v.get("ts", 0) >= prev - 60}
            if was_open:
                time.sleep(max(0, 25 - (time.time() - boot)))
                now_open = browsers.open_browsers()
                opened = 0
                for exe, v in was_open.items():
                    if exe in now_open or not os.path.isfile(v.get("path") or ""):
                        continue
                    try:
                        browsers.restore(v["path"])
                        opened += 1
                        time.sleep(2)
                    except Exception as e:
                        print("browser restore:", exe, e, file=sys.stderr)
                if opened:
                    notify(T("Browser tabs restored"), T("The tabs that were open before the shutdown were reopened."))
                    BROWSER["quiet_until"] = time.time() + 90
    except Exception as e:
        print("browser boot:", e, file=sys.stderr)
    was_open, fresh, tick = None, {}, 0
    while True:
        try:
            now = time.time()
            wins = browsers.open_windows()
            if tick % 3 == 0:
                set_setting("alive_ts", now)
                seen = browsers_seen()
                for exe, v in wins.items():
                    seen[exe] = {"path": v["path"], "ts": now}
                set_setting("browsers_seen", json.dumps(seen))
            # a browser that was closed and opened again with one empty new-tab window gets its last session back
            if was_open is not None:
                for exe in set(wins) - was_open:
                    fresh[exe] = now
            for exe, since in list(fresh.items()):
                if exe not in wins or now - since > 20:
                    fresh.pop(exe, None)
                    continue
                if (browsers.opened_empty(wins[exe]["titles"]) and get_setting("fx_reopen", "1") == "1"
                        and now > BROWSER.get("quiet_until", 0)):
                    fresh.pop(exe, None)
                    browsers.restore(wins[exe]["path"])
                    notify(T("Browser tabs restored"), T("The tabs from your last session were reopened."))
            was_open = set(wins)
        except Exception as e:
            print("browsers:", e, file=sys.stderr)
        tick += 1
        time.sleep(5)


def start_services():
    init_db()
    BROWSER["prev_alive"] = float(get_setting("alive_ts", "0") or 0)
    register_app_id()
    threading.Thread(target=ensure_desktop_shortcut, daemon=True).start()
    for target in (tracker, importer, scheduler, fx_watcher, browser_watcher, lock_guard, lock_hotkey, resume_apps_on_boot,
                   reminder_checker):
        threading.Thread(target=target, daemon=True).start()


def delete_item(iid):
    old = q1("SELECT source, source_url FROM items WHERE id=?", (iid,))
    if old and old["source"] == "folder":
        ign = set(json.loads(get_setting("import_ignore", "[]")))
        ign.add(_pkey(old["source_url"]))
        set_setting("import_ignore", json.dumps(sorted(ign)))
    clear_cover(iid)
    run("DELETE FROM items WHERE id=?", (iid,))
    run("DELETE FROM logs WHERE item_id=?", (iid,))
    run("DELETE FROM parts WHERE item_id=?", (iid,))
    run("UPDATE notes SET item_id=NULL WHERE item_id=?", (iid,))
    run("UPDATE activity SET item_id=NULL, part_id=NULL WHERE item_id=?", (iid,))
    invalidate_cache()


def missing_folders():
    return [r["id"] for r in q("SELECT id, source_url FROM items WHERE source='folder'") if not os.path.isdir(r["source_url"] or "")]


def custom_cover(iid):
    p = get_setting(f"cover:{iid}", "")
    return p if p and os.path.isfile(p) else None


def set_cover(iid, src):
    if not os.path.isfile(src) or os.path.splitext(src)[1].lower() not in IMG_EXT:
        raise ValueError(T("Choose a PNG, JPG, GIF or WEBP image"))
    if os.path.getsize(src) > 25_000_000:
        raise ValueError(T("The image is too large (max 25 MB)"))
    os.makedirs(COVERS, exist_ok=True)
    out = os.path.join(COVERS, f"{iid}_{time.time_ns()}{os.path.splitext(src)[1].lower()}")
    shutil.copyfile(src, out)
    clear_cover(iid)
    set_setting(f"cover:{iid}", out)
    invalidate_cache()
    return out


def clear_cover(iid):
    old = get_setting(f"cover:{iid}", "")
    if old:
        try:
            if os.path.normcase(os.path.dirname(old)) == os.path.normcase(COVERS):
                os.remove(old)
        except OSError:
            pass
        run("DELETE FROM settings WHERE k=?", (f"cover:{iid}",))
        invalidate_cache()


def rename_item(iid, title):
    title = (title or "").strip()
    if not title:
        raise ValueError(T("The name cannot be empty"))
    run("UPDATE items SET title=?, updated=? WHERE id=?", (title, time.time(), iid))
    invalidate_cache()


_YT_PENDING = set()


def yt_thumb(vid, on_ready=None):
    if not vid or not re.fullmatch(r"[\w-]{6,20}", vid):
        return None
    out = os.path.join(YT_THUMBS, vid + ".jpg")
    if os.path.isfile(out) and os.path.getsize(out) > 0:
        return out
    if vid not in _YT_PENDING:
        _YT_PENDING.add(vid)

        def fetch():
            try:
                os.makedirs(YT_THUMBS, exist_ok=True)
                req = urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read()
                if data:
                    with open(out + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(out + ".tmp", out)
                    if on_ready:
                        on_ready()
            except Exception as e:
                print("yt thumb:", vid, e, file=sys.stderr)
            finally:
                _YT_PENDING.discard(vid)
        threading.Thread(target=fetch, daemon=True).start()
    return None


def delete_missing_folders():
    ids = missing_folders()
    for iid in ids:
        delete_item(iid)
    return len(ids)


def _stem(name):
    n = norm(name)
    return n[:-4] if n.endswith(".exe") else n


def is_excluded(proc, title):
    p, low_title = _stem(proc), norm(title)
    for x in ignore_list():
        n = norm(x)
        if n.endswith(".exe"):
            if _stem(n) == p:
                return True
        elif n == p or n in low_title:
            return True
    return False


def ignore_list():
    return [x.strip() for x in get_setting("ignore", "").split(",") if x.strip()]


def ignore_add(name):
    name = (name or "").strip().strip(",")
    if not name:
        return ignore_list()
    names = ignore_list()
    if norm(name) not in [norm(x) for x in names]:
        names.append(name)
        set_setting("ignore", ", ".join(names))
    return names


def ignore_remove(name):
    names = [x for x in ignore_list() if norm(x) != norm(name)]
    set_setting("ignore", ", ".join(names))
    return names


def process_name(path):
    target = shortcut_target(path) if path.lower().endswith(".lnk") else path
    return os.path.basename(target)


def recent_processes(days=30):
    since = time.time() - days * 86400
    return q("""SELECT process, SUM(end-start) secs FROM activity WHERE end>=? AND process<>''
                GROUP BY process ORDER BY secs DESC LIMIT 60""", (since,))


_APP_MAP = {"data": None, "busy": False}


def app_map(wait=False):
    if _APP_MAP["data"] is None and not _APP_MAP["busy"]:
        _APP_MAP["busy"] = True

        def build():
            try:
                _APP_MAP["data"] = {os.path.basename(a["path"]).lower(): a for a in installed_apps()}
            except Exception as e:
                print("app map:", e, file=sys.stderr)
                _APP_MAP["data"] = {}
            finally:
                _APP_MAP["busy"] = False
        if wait:
            build()
        else:
            threading.Thread(target=build, daemon=True).start()
    return _APP_MAP["data"] or {}


def app_map_ready():
    return _APP_MAP["data"] is not None


SYSTEM_APPS = {"explorer.exe": "File Explorer", "shellhost.exe": "Windows shell", "lockapp.exe": "Lock screen",
               "werfault.exe": "Windows Error Reporting", "applicationframehost.exe": "Windows apps",
               "searchhost.exe": "Windows Search", "startmenuexperiencehost.exe": "Start menu",
               "textinputhost.exe": "Windows keyboard", "taskmgr.exe": "Task Manager", "systemsettings.exe": "Settings",
               "cmd.exe": "Command Prompt", "powershell.exe": "PowerShell", "windowsterminal.exe": "Terminal",
               "notepad.exe": "Notepad", "mspaint.exe": "Paint", "snippingtool.exe": "Snipping Tool",
               "pythonw.exe": "Python", "python.exe": "Python"}


def app_display(exe):
    low = (exe or "").lower()
    if low in SYSTEM_APPS:
        win = os.environ.get("WINDIR", r"C:\Windows")
        path = next((p for p in (os.path.join(win, exe), os.path.join(win, "System32", exe)) if os.path.isfile(p)), None)
        return SYSTEM_APPS[low], path
    info = app_map().get(low)
    if info:
        return re.sub(r"\s*\([^)]*\)\s*$", "", info["name"]).strip() or info["name"], info["path"]
    return (exe[:-4] if low.endswith(".exe") else exe), None


def tracked_apps(days=30):
    return [r for r in recent_processes(days) if not is_excluded(r["process"], "")]


def ignore_app(proc):
    names = [x.strip() for x in get_setting("ignore", "").split(",") if x.strip()]
    if norm(proc) not in [norm(x) for x in names]:
        names.append(proc)
        set_setting("ignore", ", ".join(names))
    delete_app_activity(proc)


def delete_app_activity(proc):
    run("DELETE FROM activity WHERE process=?", (proc,))


def get_item(iid):
    it = q1("SELECT * FROM items WHERE id=?", (iid,))
    return derive(enrich(it)) if it else None


def parts_of(iid):
    return q("SELECT * FROM parts WHERE item_id=? ORDER BY idx", (iid,))


def logs_of(iid):
    return q("SELECT * FROM logs WHERE item_id=? ORDER BY ts DESC LIMIT 200", (iid,))


def set_part(pid, status=None, hidden=None):
    if hidden is not None:
        run("UPDATE parts SET hidden=? WHERE id=?", (1 if hidden else 0, pid))
    if status is not None:
        st = int(status)
        run("UPDATE parts SET status=?, done_at=CASE WHEN ?=2 THEN ? END, last_seen=COALESCE(last_seen, ?) WHERE id=?",
            (st, st, time.time(), time.time() if st else None, pid))
    pp = q1("SELECT item_id FROM parts WHERE id=?", (pid,))
    if pp:
        refresh_done(pp["item_id"])


def resync(iid):
    run("UPDATE items SET sync='loading' WHERE id=?", (iid,))
    threading.Thread(target=sync_item, args=(iid,), daemon=True).start()


def event_update(eid, e):
    run("UPDATE events SET title=?, start=?, end=?, kind=?, note=? WHERE id=?", (*_ev_clean(e), eid))


def event_delete(eid):
    run("DELETE FROM events WHERE id=?", (eid,))


def events_delete_source(src):
    run("DELETE FROM events WHERE source=?", (src,))


def lock_status():
    return {"has_password": lock_has(), "locked": LOCK["locked"], "bg_custom": bool(lock_bg_file())}


def lock_set_password(old, new):
    if len(new or "") < 4:
        raise ValueError("Password must be at least 4 characters")
    if lock_has() and not lock_screen.check(old or "", get_setting("lock_hash", "")):
        raise ValueError("Current password is incorrect")
    set_setting("lock_hash", lock_screen.make_hash(new))
    set_setting("lock_default", "0")


def lock_is_default():
    return get_setting("lock_default", "0") == "1"


def lock_bg_reset():
    f = lock_bg_file()
    if f:
        os.remove(f)
    set_setting("lock_bg_ver", int(time.time()))


def firefox_open(session_id=None, window=None):
    if session_id:
        row = q1("SELECT windows FROM fx_sessions WHERE id=?", (int(session_id),))
        wins = json.loads(row["windows"]) if row else []
    else:
        wins = (fx_last() or {}).get("windows") or []
    if window is not None:
        wins = wins[int(window):int(window) + 1]
    if not wins:
        raise ValueError("No saved tabs")
    return fx_open(wins, into_running=firefox.firefox_running())


def open_backups():
    os.makedirs(backup_dir(), exist_ok=True)
    os.startfile(backup_dir())


def delete_activity(aid):
    run("DELETE FROM activity WHERE id=?", (aid,))


def delete_log(lid):
    run("DELETE FROM logs WHERE id=?", (lid,))


def delete_note(nid):
    run("DELETE FROM notes WHERE id=?", (nid,))


START_MENUS = [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
               os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
SKIP_APP_WORDS = ("uninstall", "kaldır", "readme", "help", "website", "documentation", "release notes", "license", "manual")
CHROMIUM_EXES = {"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe", "opera.exe", "launcher.exe", "chromium.exe", "yandex.exe"}
APPS_BOOT_WINDOW = 15 * 60


UNINSTALL_KEYS = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                  (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                  (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall")]
SKIP_APP_NAMES = re.compile(r"private brows|gizli gezinti|inprivate|redistributable|runtime|update for|hotfix|driver|sdk|\bsdk\b|language pack|"
                            r"documentation|uninstall|setup|installer|helper|service pack|components?$|"
                            r"webview2|\.net |visual c\+\+|windows kits|tools for|bootstrapper", re.I)
SKIP_EXE = re.compile(r"unins|uninstall|setup|install|update|helper|crash|report|elevat|clicktorun|maintenancetool", re.I)
SKIP_EXE_DIR = re.compile(r"package cache|\\installer\\|\\windows\\system32|\\windowsapps\\", re.I)


def _reg_values(k):
    out, i = {}, 0
    while True:
        try:
            name, val, _ = winreg.EnumValue(k, i)
        except OSError:
            return out
        out[name] = val
        i += 1


def _app_exe(v, name):
    icon = (v.get("DisplayIcon") or "").strip().strip('"')
    icon = re.sub(r",\s*-?\d+$", "", icon).strip('"')
    if icon.lower().endswith(".exe") and os.path.isfile(icon) and not SKIP_EXE.search(os.path.basename(icon)) \
            and not SKIP_EXE_DIR.search(icon):
        return icon
    loc = (v.get("InstallLocation") or "").strip().strip('"')
    if loc and os.path.isdir(loc):
        words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 2]
        best = None
        try:
            for f in os.listdir(loc):
                if f.lower().endswith(".exe") and not SKIP_EXE.search(f):
                    score = sum(w in f.lower() for w in words)
                    if best is None or score > best[0]:
                        best = (score, os.path.join(loc, f))
        except OSError:
            return None
        if best and best[0] > 0:
            return best[1]
    return None


def _start_menu_targets():
    ps = ("$sh=New-Object -ComObject WScript.Shell;"
          "foreach($d in $env:RM_MENUS.Split('|')){ if(Test-Path $d){ Get-ChildItem -Path $d -Recurse -Filter *.lnk -ErrorAction SilentlyContinue |"
          " ForEach-Object { $t=$sh.CreateShortcut($_.FullName).TargetPath; if($t -like '*.exe'){ Write-Output ($_.BaseName + [char]9 + $t) } } } }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=30,
                           env={**os.environ, "RM_MENUS": "|".join(START_MENUS)}, creationflags=0x08000000)
        text = r.stdout.decode("utf-8", "replace") if r.stdout else ""
        if "\ufffd" in text:
            text = r.stdout.decode("cp1254", "replace")
    except Exception:
        return []
    out = []
    for line in text.splitlines():
        if "\t" in line:
            name, target = line.split("\t", 1)
            out.append((name.strip(), target.strip()))
    return out


def installed_apps():
    seen, out = set(), []
    for hive, path in UNINSTALL_KEYS:
        try:
            root = winreg.OpenKey(hive, path)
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
                with winreg.OpenKey(root, sub) as k:
                    v = _reg_values(k)
            except OSError:
                continue
            name = (v.get("DisplayName") or "").strip()
            if not name or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or SKIP_APP_NAMES.search(name):
                continue
            exe = _app_exe(v, name)
            if not exe or exe.lower() in seen:
                continue
            seen.add(exe.lower())
            out.append({"name": name, "path": exe, "publisher": (v.get("Publisher") or "").strip()})
    names = {a["name"].lower() for a in out}
    for name, target in _start_menu_targets():
        low = name.lower()
        if (target.lower() in seen or low in names or not os.path.isfile(target) or SKIP_EXE.search(os.path.basename(target))
                or SKIP_EXE_DIR.search(target) or SKIP_APP_NAMES.search(name) or any(w in low for w in SKIP_APP_WORDS)):
            continue
        seen.add(target.lower())
        names.add(low)
        out.append({"name": name, "path": target, "publisher": ""})
    out.sort(key=lambda a: a["name"].lower())
    return out


def shortcut_target(path):
    if not path.lower().endswith(".lnk"):
        return path
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:RM_LNK);"
          "Write-Output $s.TargetPath; Write-Output $s.Arguments")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=10,
                           env={**os.environ, "RM_LNK": path}, creationflags=0x08000000)
        lines = (r.stdout or "").splitlines() + ["", ""]
        return lines[0].strip() or path
    except Exception:
        return path


def resume_apps():
    try:
        return json.loads(get_setting("resume_apps", "[]") or "[]")
    except ValueError:
        return []


def resume_apps_save(apps):
    set_setting("resume_apps", json.dumps(apps, ensure_ascii=False))


def resume_app_add(name, path):
    apps = resume_apps()
    if any(a["path"].lower() == path.lower() for a in apps):
        return apps
    target = shortcut_target(path)
    apps.append({"name": name, "path": path, "exe": os.path.basename(target).lower() if target.lower().endswith(".exe") else "",
                 "target": target})
    resume_apps_save(apps)
    return apps


def resume_app_remove(path):
    apps = [a for a in resume_apps() if a["path"].lower() != path.lower()]
    resume_apps_save(apps)
    return apps


def process_running(exe):
    if not exe:
        return False
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH", "/FO", "CSV"], capture_output=True, text=True,
                           timeout=10, creationflags=0x08000000)
        return exe.lower() in (r.stdout or "").lower()
    except Exception:
        return False


def launch_app(a):
    exe, target = a.get("exe", ""), a.get("target") or a["path"]
    if exe == "firefox.exe":
        last = fx_last()
        if last and last.get("windows") and not firefox.firefox_running():
            return fx_open(last["windows"])
        os.startfile(a["path"])
        return 0
    if exe in CHROMIUM_EXES and os.path.isfile(target):
        subprocess.Popen([target, "--restore-last-session"], creationflags=0x08000000)
        return 0
    os.startfile(a["path"])
    return 0


def resume_apps_on_boot():
    time.sleep(8)
    try:
        boot = boot_time()
        if get_setting("apps_boot", "1") != "1" or time.time() - boot > APPS_BOOT_WINDOW:
            return
        if abs(float(get_setting("apps_restored_boot", "0") or 0) - boot) <= 120:
            return
        set_setting("apps_restored_boot", boot)
        time.sleep(max(0, 20 - (time.time() - boot)))
        opened = []
        for a in resume_apps():
            if (a.get("exe") == "firefox.exe" or browsers.is_browser(a.get("exe"))) and get_setting("fx_boot", "1") == "1":
                continue
            if process_running(a.get("exe")):
                continue
            try:
                launch_app(a)
                opened.append(a["name"])
                time.sleep(2)
            except Exception as e:
                print("resume app:", a.get("name"), e, file=sys.stderr)
        if opened:
            notify(T("Apps reopened"), ", ".join(opened))
    except Exception as e:
        print("resume apps:", e, file=sys.stderr)
