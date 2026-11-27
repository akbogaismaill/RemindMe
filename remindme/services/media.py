import asyncio
import sys
import threading
import time

try:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as _Manager
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions
    _OK = True
except Exception:
    _OK = False

PLAYING = 4
MAX_PLAYERS = 3
NOW = {"ok": False, "players": []}
_state = {"loop": None, "thread": None, "sessions": {}, "thumbs": {}, "last_playing": {}, "primary": None,
          "extra": [], "dismissed": {}}

APP_NAMES = {"308046B0AF4A39CB": "Firefox", "firefox": "Firefox", "applemusic": "Apple Music", "itunes": "iTunes",
             "spotify": "Spotify", "chrome": "Chrome", "msedge": "Edge", "brave": "Brave", "opera": "Opera", "vlc": "VLC",
             "zunemusic": "Media Player", "microsoft.media.player": "Media Player", "deezer": "Deezer", "tidal": "TIDAL",
             "amazonmusic": "Amazon Music", "musicbee": "MusicBee", "foobar": "foobar2000", "aimp": "AIMP", "winamp": "Winamp"}

MUSIC_APPS = ("applemusic", "itunes", "spotify", "zunemusic", "deezer", "tidal", "amazonmusic", "musicbee", "foobar",
              "aimp", "winamp", "music")


def available():
    return _OK


def app_name(aumid):
    a = (aumid or "").lower()
    for k, v in APP_NAMES.items():
        if k.lower() in a:
            return v
    a = (aumid or "").split("!")[0].split("_")[0].split(".")[-1]
    return a.replace(".exe", "") or "?"


def is_music_app(aumid):
    a = (aumid or "").lower()
    return any(k in a for k in MUSIC_APPS)


def order(players):
    cands = [p for p in players if p["has"]]
    by_id = {p["id"]: p for p in cands}
    dismissed = _state["dismissed"]
    for pid in list(dismissed):
        p = by_id.get(pid)
        if p is None:
            dismissed.pop(pid)
            continue
        d = dismissed[pid]
        if not p["playing"]:
            d["armed"] = True
        elif d["armed"] or p["key"] != d["key"]:
            dismissed.pop(pid)
    if not cands:
        _state["primary"], _state["extra"] = None, []
        return []
    music_any = any(p["music"] for p in cands)
    old_first = _state.get("primary")
    first = by_id.get(old_first)
    if first is None or (music_any and not first["music"]):
        pool = [p for p in cands if p["music"]] or cands
        pool.sort(key=lambda p: (not p["playing"], -p["last_played"]))
        first = pool[0]
    _state["primary"] = first["id"]
    extra = [pid for pid in _state["extra"] if pid in by_id and pid not in dismissed and pid != first["id"]]
    if old_first in by_id and old_first != first["id"] and old_first not in extra and old_first not in dismissed:
        extra.insert(0, old_first)
    new = [p for p in cands if p["playing"] and p["id"] != first["id"] and p["id"] not in extra and p["id"] not in dismissed]
    new.sort(key=lambda p: (not p["music"], -p["since"]))
    extra = (extra + [p["id"] for p in new])[:MAX_PLAYERS - 1]
    _state["extra"] = extra
    return [first] + [by_id[pid] for pid in extra]


def dismiss(pid):
    if pid == _state.get("primary"):
        return
    p = next((x for x in NOW.get("players") or [] if x["id"] == pid), None)
    _state["dismissed"][pid] = {"key": p["key"] if p else None, "armed": not (p and p["playing"])}
    if pid in _state["extra"]:
        _state["extra"].remove(pid)
    NOW["players"] = [x for x in NOW.get("players") or [] if x["id"] != pid]


async def _read_thumb(ref):
    st = await ref.open_read_async()
    buf = Buffer(st.size)
    await st.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
    r = DataReader.from_buffer(buf)
    data = bytearray(buf.length)
    r.read_bytes(data)
    return bytes(data)


async def _player(s, now):
    pid = s.source_app_user_model_id
    p = await s.try_get_media_properties_async()
    info = s.get_playback_info()
    tl = s.get_timeline_properties()
    key = (p.title, p.artist, p.album_title)
    thumbs = _state["thumbs"]
    if thumbs.get(pid, (None,))[0] != key:
        data = None
        if p.thumbnail:
            try:
                data = await _read_thumb(p.thumbnail)
            except Exception:
                data = None
        thumbs[pid] = (key, data)
    playing = info.playback_status == PLAYING
    pos, end = tl.position.total_seconds(), tl.end_time.total_seconds()

    if playing:
        upd = tl.last_updated_time.timestamp() if tl.last_updated_time else 0
        if upd and 0 < now - upd < 6 * 3600:
            pos = min(end or pos, pos + (now - upd))
    lp = _state["last_playing"]
    if playing:
        since, _last = lp.get(pid, (now, now))
        lp[pid] = (since, now)
    else:
        since, last = lp.get(pid, (0, 0))
        lp[pid] = (0, last)
    c = info.controls
    return {"id": pid, "has": bool(p.title), "title": p.title or "", "album": p.album_title or "",
            "artist": (p.artist or "").strip().strip(",").strip(), "app": app_name(pid), "music": is_music_app(pid),
            "playing": playing, "position": max(0.0, pos), "duration": max(0.0, end), "thumb": thumbs[pid][1], "key": key,
            "since": lp[pid][0], "last_played": lp[pid][1], "can_next": c.is_next_enabled, "can_prev": c.is_previous_enabled,
            "ts": now}


async def _poll():
    mgr = await _Manager.request_async()
    while True:
        try:
            now = time.time()
            sessions, players = {}, []
            for s in mgr.get_sessions():
                try:
                    pl = await _player(s, now)
                except Exception as e:
                    print("media session:", e, file=sys.stderr)
                    continue
                sessions[pl["id"]] = s
                players.append(pl)
            _state["sessions"] = sessions
            live = set(sessions)
            for d in (_state["thumbs"], _state["last_playing"]):
                for k in [k for k in d if k not in live]:
                    d.pop(k, None)
            NOW.clear()
            NOW.update(ok=True, players=order(players))
        except Exception as e:
            print("media:", e, file=sys.stderr)
            NOW.clear()
            NOW.update(ok=True, players=[])
        await asyncio.sleep(1)


def start():
    if not _OK or _state["thread"]:
        return

    def run():
        loop = asyncio.new_event_loop()
        _state["loop"] = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_poll())
        except Exception as e:
            print("media loop:", e, file=sys.stderr)
    _state["thread"] = threading.Thread(target=run, daemon=True, name="media")
    _state["thread"].start()


async def _do(pid, name):
    s = _state["sessions"].get(pid)
    if not s:
        return
    if name == "toggle":
        await s.try_toggle_play_pause_async()
    elif name == "next":
        await s.try_skip_next_async()
    elif name == "prev":
        await s.try_skip_previous_async()


def command(pid, name):
    loop = _state["loop"]
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(_do(pid, name), loop)
