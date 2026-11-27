import json
import os
import re
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TERMS_PATH = os.path.join(ROOT, "data", "calendar_terms.json")
with open(TERMS_PATH, encoding="utf-8") as _f:
    TERMS = json.load(_f)

MONTHS = TERMS["months"]
MON = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
DASH = r"\s*[-–—]\s*"
Y = r"(\d{4}|\d{2})"
WEEKDAYS = re.compile(r"\b(" + "|".join(TERMS["weekdays"]) + r")\b")
ROOM = re.compile(r"\(?\b[A-ZÇĞİÖŞÜ]{1,3}-?\d{2,3}\b\)?")
TIMES = re.compile(r"((?:saat|at)\s*\d{1,2}[:.]\d{2}|\b\d{1,2}:\d{2})(\s*[-–]\s*\d{1,2}[:.]\d{2})?")

PATTERNS = [
    ("num_range", re.compile(rf"(\d{{1,2}})[./](\d{{1,2}})[./]{Y}{DASH}(\d{{1,2}})[./](\d{{1,2}})[./]{Y}")),
    ("num_range_short", re.compile(rf"(\d{{1,2}})[./](\d{{1,2}}){DASH}(\d{{1,2}})[./](\d{{1,2}})[./](\d{{4}})")),
    ("num_day_range", re.compile(rf"(\d{{1,2}}){DASH}(\d{{1,2}})[./](\d{{1,2}})[./](\d{{4}})")),
    ("text_range", re.compile(rf"(\d{{1,2}})\s+{MON}(?:\s+(\d{{4}}))?{DASH}(\d{{1,2}})\s+{MON}(?:\s+(\d{{4}}))?")),
    ("text_day_range", re.compile(rf"(\d{{1,2}}){DASH}(\d{{1,2}})\s+{MON}(?:\s+(\d{{4}}))?")),
    ("num", re.compile(rf"(?<![\d.])(\d{{1,2}})[./](\d{{1,2}})[./]{Y}(?![\d])")),
    ("text", re.compile(rf"(\d{{1,2}})\s+{MON}(?:\s+(\d{{4}}))?")),
]

KINDS = [(kind, re.compile("|".join(words))) for kind, words in TERMS["kinds"].items()]

SEASONS = {k: tuple(v) for k, v in TERMS["seasons"].items()}
DEFAULT_TITLE = TERMS["default_title"]
TIME_WORDS = r"(?i)\b(" + "|".join(TERMS["time_words"]) + r")\b"
DAY_WORDS = r"(?i)\b(" + "|".join(TERMS["day_words"]) + r")\b"
LETTERS = r"[^A-Za-zÇĞİÖŞÜçğıöşü]"

DASHES = str.maketrans({"­": "-", "‐": "-", "‑": "-", "‒": "-", "−": "-",
                        "﹣": "-", "－": "-", " ": " "})


def norm_text(s):
    return (s or "").translate(DASHES)


def tr_lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def kind_of(title):
    t = tr_lower(title)
    for k, rx in KINDS:
        if rx.search(t):
            return k
    return "other"


def _year(y, month, ctx):
    if y:
        y = int(y)
        return y + 2000 if y < 100 else y
    if ctx:
        return ctx[0] if month >= 8 else ctx[1]
    today = date.today()
    first = today.year if today.month >= 8 else today.year - 1
    return first if month >= 8 else first + 1


def _mk(d, m, y):
    try:
        return date(y, m, int(d))
    except ValueError:
        return None


def find_dates(low, ctx):
    out, taken = [], []
    for name, rx in PATTERNS:
        for m in rx.finditer(low):
            a, b = m.span()
            if any(a < tb and b > ta for ta, tb in taken):
                continue
            g = m.groups()
            s = e = None
            if name == "num_range":
                s = _mk(g[0], int(g[1]), _year(g[2], int(g[1]), ctx))
                e = _mk(g[3], int(g[4]), _year(g[5], int(g[4]), ctx))
            elif name == "num_range_short":
                y = int(g[4])
                e = _mk(g[2], int(g[3]), y)
                s = _mk(g[0], int(g[1]), y - (1 if int(g[1]) > int(g[3]) else 0))
            elif name == "num_day_range":
                y = int(g[4])
                s, e = _mk(g[0], int(g[3]), y), _mk(g[1], int(g[3]), y)
            elif name == "text_range":
                m1, m2 = MONTHS[g[1]], MONTHS[g[4]]
                y2 = _year(g[5] or g[2], m2, ctx)
                y1 = int(g[2]) if g[2] else (y2 - 1 if m1 > m2 else y2)
                s, e = _mk(g[0], m1, y1), _mk(g[3], m2, y2)
            elif name == "text_day_range":
                mo = MONTHS[g[2]]
                y = _year(g[3], mo, ctx)
                s, e = _mk(g[0], mo, y), _mk(g[1], mo, y)
            elif name == "num":
                if int(g[1]) > 12:
                    continue
                s = _mk(g[0], int(g[1]), _year(g[2], int(g[1]), ctx))
            elif name == "text":
                mo = MONTHS[g[1]]
                s = _mk(g[0], mo, _year(g[2], mo, ctx))
            if not s or (e is not None and e < s):
                continue
            if e == s:
                e = None
            out.append((s, e, (a, b)))
            taken.append((a, b))
    out.sort(key=lambda x: x[2][0])
    return out


def clean_title(txt):
    t = TIMES.sub(" ", txt)
    t = re.sub(TIME_WORDS, " ", t)
    t = re.sub(r"[|•·]+|\.{3,}|…+", " ", t)
    t = re.sub(r"\(\s*\)", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—:;,.")
    t = re.sub(r"\s*\($", "", t)
    if t.count("(") > t.count(")"):
        t += ")"
    return t.strip()


def strip_noise(s):
    low = tr_lower(s)
    if len(low) != len(s):
        low = s.lower()
    for rx in (WEEKDAYS, TIMES):
        low = rx.sub(lambda m: " " * len(m.group(0)), low)
    return low


def season(d, lang):
    fall, spring, summer = SEASONS.get(lang, SEASONS["en"])
    return fall if d.month >= 9 or d.month == 1 else spring if d.month <= 6 else summer


def parse_rows(rows, ctx, lang="en"):
    events, pending, section = [], [], ""
    last_y, last_ev = None, None
    for text, y in rows:
        text = norm_text(text).strip()
        if not text:
            continue
        low = strip_noise(text)
        if len(low) != len(text):
            continue
        ds = find_dates(low, ctx)
        if not ds:
            letters = re.sub(LETTERS, "", text)
            if letters and letters.upper() == letters and len(text) < 70:
                section, pending = clean_title(text), []
            elif last_ev and y is not None and last_y is not None and 0 < y - last_y < 14 and not pending:
                last_ev["title"] = clean_title(last_ev["title"] + " " + text)
                last_y = y
            else:
                pending.append(text)
                pending = pending[-2:]
            continue
        rest, prev = [], 0
        for s, e, (a, b) in ds:
            rest.append(text[prev:a])
            prev = b
        rest.append(text[prev:])
        raw = " ".join(rest)
        times = [re.sub(r"\s+", "", re.sub(TIME_WORDS, "", m.group(0))).replace("-", "–") for m in TIMES.finditer(raw)]
        raw = TIMES.sub(" ", raw)
        rooms = ROOM.findall(raw)
        raw = ROOM.sub(" ", raw)
        note = " · ".join(x for x in (", ".join(times), ", ".join(rooms)) if x)
        title = clean_title(raw)
        title = clean_title(re.sub(DAY_WORDS, " ", title))
        if len(re.sub(LETTERS, "", title)) < 3:
            title = clean_title(" ".join(pending))
        if not title:
            title = section or DEFAULT_TITLE.get(lang, "Event")
        multi = len(ds) > 1
        for s, e, _ in ds:
            t = f"{title} ({season(s, lang)})" if multi else title
            ev = {"title": t, "start": s.isoformat(), "end": e.isoformat() if e else None,
                  "kind": kind_of(t + " " + section), "section": section, "note": note}
            events.append(ev)
            last_ev = ev
        pending, last_y = [], y
    seen, out = set(), []
    for ev in events:
        k = (tr_lower(ev["title"]), ev["start"], ev["end"])
        if k not in seen:
            seen.add(k)
            out.append(ev)
    out.sort(key=lambda e: e["start"])
    return out


def academic_years(text):
    text = norm_text(text)
    m = re.search(r"(20\d{2})\s*[-–/]\s*(20\d{2})", text)
    if m and int(m.group(2)) - int(m.group(1)) == 1:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(20\d{2})\s*[-–/]\s*(\d{2})\b", text)
    if m and (int(m.group(1)) + 1) % 100 == int(m.group(2)):
        return int(m.group(1)), int(m.group(1)) + 1
    return None


def _page_rows(page):
    words = page.get_text("words")
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows, cur, cy = [], [], None
    for w in words:
        yc = (w[1] + w[3]) / 2
        if cy is not None and abs(yc - cy) > 3.5:
            rows.append((cur, cy))
            cur = []
        cur.append(w)
        cy = yc if cy is None or not cur[:-1] else (cy + yc) / 2
    if cur:
        rows.append((cur, cy))
    out = []
    for ws, y in rows:
        ws.sort(key=lambda w: w[0])
        parts, prev = [], None
        for w in ws:
            if prev is not None and w[0] - prev > 18:
                parts.append(" | ")
            elif parts:
                parts.append(" ")
            parts.append(w[4])
            prev = w[2]
        out.append(("".join(parts), y))
    return out


def _table_rows(page):
    rows = []
    try:
        tabs = page.find_tables()
    except Exception:
        return rows
    for tb in tabs.tables:
        for r in tb.extract():
            cells = [re.sub(r"\s+", " ", c or "").strip() for c in r]
            cells = [c for c in cells if c]
            if cells:
                rows.append((" | ".join(cells), None))
    return rows


def parse_pdf(data, lang="en"):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    doc = pymupdf.open(stream=data, filetype="pdf")
    full = "\n".join(p.get_text() for p in doc)
    ctx = academic_years(full)
    table_rows, line_rows = [], []
    for page in doc:
        table_rows += _table_rows(page)
        line_rows += _page_rows(page)
    ev_t = parse_rows(table_rows, ctx, lang) if table_rows else []
    ev_l = parse_rows(line_rows, ctx, lang)
    events = ev_t if len(ev_t) >= max(3, len(ev_l) * 0.6) else ev_l
    return {"events": events, "pages": len(doc), "chars": len(full.strip()),
            "years": list(ctx) if ctx else None, "method": "table" if events is ev_t and ev_t else "lines"}


def parse_text(text, lang="en"):
    ctx = academic_years(text)
    return {"events": parse_rows([(line, None) for line in text.splitlines()], ctx, lang), "pages": 0,
            "chars": len(text.strip()), "years": list(ctx) if ctx else None, "method": "text"}
