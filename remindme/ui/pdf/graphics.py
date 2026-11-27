import math
import re
from datetime import date, datetime, timedelta

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from remindme.ui import theme
from remindme.ui.i18n import locale_name, t


SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
CRITICAL = "#dc3c3d"
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
KINDS = ("chart", "gantt", "table", "flow", "timeline")
FONT = "Segoe UI"


def font(px, bold=False):
    f = QFont(FONT)
    f.setPixelSize(int(px))
    f.setBold(bold)
    return f


def num(s):
    s = s.strip().replace(" ", "")
    if not s:
        raise ValueError
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    elif "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    return float(s)


def fmt_num(v, short=True):
    tr = locale_name() == "tr_TR"

    def dec(x):
        txt = f"{x:.1f}".rstrip("0").rstrip(".")
        return txt.replace(".", ",") if tr else txt
    if short and abs(v) >= 1e6:
        return dec(v / 1e6) + (" Mn" if tr else "M")
    if short and abs(v) >= 1e5:
        return dec(v / 1e3) + (" B" if tr else "k")
    if v == int(v):
        return f"{int(v):,}".replace(",", ".") if tr else f"{int(v):,}"
    txt = f"{v:.2f}".rstrip("0").rstrip(".")
    return txt.replace(".", ",") if tr else txt


def split_row(line):
    for sep in ("\t", ";", "|", ","):
        if sep in line:
            return [c.strip() for c in line.strip().strip("|").split(sep)]
    return [line.strip()]


def header_lines(code, keys):
    opts, rest = {}, []
    for n, raw in enumerate(code.splitlines(), 1):
        line = raw.split("#", 1)[0].strip() if not raw.strip().startswith("#") else ""
        if not line:
            continue
        m = re.match(r"^(\w+)\s*[:=]\s*(.*)$", line)
        if m and m.group(1).lower() in keys and not rest:
            opts[m.group(1).lower()] = m.group(2).strip()
        else:
            rest.append((n, line))
    return opts, rest


CHART_TYPES = {"bar": "bar", "column": "bar", "sütun": "bar", "hbar": "hbar", "yatay": "hbar", "line": "line", "çizgi": "line",
               "area": "area", "alan": "area", "pie": "pie", "pasta": "pie", "donut": "donut", "halka": "donut",
               "stacked": "stacked", "yığın": "stacked"}


def parse_chart(code):
    opts, rows = header_lines(code, {"title", "başlık", "type", "tür", "unit", "birim"})
    kind = CHART_TYPES.get((opts.get("type") or opts.get("tür") or "bar").lower())
    if not kind:
        raise ValueError(t("Unknown chart type. Use: bar, hbar, line, area, pie, donut, stacked"))
    if not rows:
        raise ValueError(t("Add data rows, e.g. January, 120"))
    cells = [(n, split_row(line)) for n, line in rows]
    names = None
    first_n, first = cells[0]
    try:
        [num(c) for c in first[1:]]
        if len(first) < 2:
            raise ValueError
    except ValueError:
        names, cells = first[1:], cells[1:]
    labels, cols = [], []
    for n, row in cells:
        if len(row) < 2:
            raise ValueError(t("Line {n}: write a label and at least one number", n=n))
        try:
            vals = [num(c) for c in row[1:]]
        except ValueError:
            raise ValueError(t("Line {n}: not a number", n=n))
        labels.append(row[0])
        cols.append(vals)
    width = max(len(v) for v in cols)
    series = []
    for k in range(width):
        nm = names[k] if names and k < len(names) else (t("Series {n}", n=k + 1) if width > 1 else "")
        series.append((nm, [v[k] if k < len(v) else 0.0 for v in cols]))
    if len(series) > 8:
        raise ValueError(t("At most 8 series"))
    if kind in ("pie", "donut") and any(v < 0 for v in series[0][1]):
        raise ValueError(t("Pie charts cannot show negative values"))
    return {"type": kind, "title": opts.get("title") or opts.get("başlık") or "", "unit": opts.get("unit") or opts.get("birim") or "",
            "labels": labels, "series": series}


def nice_ticks(lo, hi, n=5):
    if hi == lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = math.floor(lo / step) * step
    ticks, v = [], start
    while v <= hi + step * 0.001:
        ticks.append(round(v, 10))
        v += step
    if ticks[-1] < hi:
        ticks.append(ticks[-1] + step)
    return ticks


def rounded_bar(p, r, radius, horizontal=False):
    path = QPainterPath()
    rad = min(radius, r.width() / 2, r.height() / 2)
    path.addRoundedRect(r, rad, rad)
    sq = QPainterPath()
    if horizontal:
        sq.addRect(QRectF(r.left(), r.top(), min(rad, r.width()), r.height()))
    else:
        sq.addRect(QRectF(r.left(), r.bottom() - min(rad, r.height()), r.width(), min(rad, r.height())))
    p.drawPath(path.united(sq))


def draw_title_legend(p, spec, w, show_legend):
    y = 16
    if spec["title"]:
        p.setFont(font(17, True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(20, y, w - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, spec["title"])
        y += 30
    if show_legend:
        p.setFont(font(12))
        fm = QFontMetricsF(p.font())
        x = 20
        for k, (nm, _v) in enumerate(spec["series"]):
            tw = fm.horizontalAdvance(nm)
            if x + 18 + tw > w - 20:
                x = 20
                y += 20
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(SERIES[k]))
            p.drawRoundedRect(QRectF(x, y + 5, 10, 10), 2, 2)
            p.setPen(QColor(INK2))
            p.drawText(QRectF(x + 15, y, tw + 4, 20), Qt.AlignVCenter, nm)
            x += 15 + tw + 18
        y += 26
    return y + 4


def draw_chart(p, spec, w, h):
    kind, series, labels = spec["type"], spec["series"], spec["labels"]
    multi = len(series) > 1 and kind not in ("pie", "donut")
    top = draw_title_legend(p, spec, w, multi)
    if kind in ("pie", "donut"):
        return draw_pie(p, spec, w, h, top)
    p.setFont(font(12))
    fm = QFontMetricsF(p.font())
    vals = [v for _n, vs in series for v in vs]
    if kind == "stacked":
        pos = [sum(max(0, s[1][i]) for s in series) for i in range(len(labels))]
        neg = [sum(min(0, s[1][i]) for s in series) for i in range(len(labels))]
        lo, hi = min([0] + neg), max([0] + pos)
    else:
        lo, hi = min([0] + vals), max([0] + vals)
    ticks = nice_ticks(lo, hi)
    lo, hi = ticks[0], ticks[-1]
    unit = (" " + spec["unit"]) if spec["unit"] else ""
    tick_w = max(fm.horizontalAdvance(fmt_num(v) + unit) for v in ticks) + 10
    if kind == "hbar":
        lab_w = min(w * 0.35, max(fm.horizontalAdvance(lb) for lb in labels) + 14)
        plot = QRectF(20 + lab_w, top + 4, w - 40 - lab_w, h - top - 34)
        span = hi - lo or 1
        X = lambda v: plot.left() + (v - lo) / span * plot.width()
        p.setPen(QPen(QColor(GRID), 1))
        for v in ticks:
            p.drawLine(QPointF(X(v), plot.top()), QPointF(X(v), plot.bottom()))
            p.setPen(QColor(INK2))
            p.drawText(QRectF(X(v) - 40, plot.bottom() + 6, 80, 18), Qt.AlignHCenter, fmt_num(v) + unit)
            p.setPen(QPen(QColor(GRID), 1))
        band = plot.height() / len(labels)
        bh = min(28, band * 0.7 / len(series))
        for i, lb in enumerate(labels):
            cy = plot.top() + band * i + band / 2
            p.setPen(QColor(INK))
            p.drawText(QRectF(16, cy - 10, lab_w - 8, 20), Qt.AlignRight | Qt.AlignVCenter, fm.elidedText(lb, Qt.ElideRight, lab_w - 8))
            y0 = cy - bh * len(series) / 2
            for k, (_n, vs) in enumerate(series):
                x0, x1 = sorted((X(0), X(vs[i])))
                r = QRectF(x0, y0 + k * bh + 1, max(1.5, x1 - x0), bh - 2)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(SERIES[k]))
                rounded_bar(p, r, 4, horizontal=True)
                if len(labels) * len(series) <= 16:
                    p.setPen(QColor(INK2))
                    p.drawText(QRectF(r.right() + 6, r.top() - 4, 90, r.height() + 8), Qt.AlignVCenter, fmt_num(vs[i]))
        return
    plot = QRectF(20 + tick_w, top + 8, w - 40 - tick_w, h - top - 46)
    span = hi - lo or 1
    Y = lambda v: plot.bottom() - (v - lo) / span * plot.height()
    for v in ticks:
        p.setPen(QPen(QColor(INK2 if v == 0 else GRID), 1))
        p.drawLine(QPointF(plot.left(), Y(v)), QPointF(plot.right(), Y(v)))
        p.setPen(QColor(INK2))
        p.drawText(QRectF(10, Y(v) - 9, tick_w, 18), Qt.AlignRight | Qt.AlignVCenter, fmt_num(v) + unit)
    n = len(labels)
    band = plot.width() / n
    every = max(1, math.ceil(max(fm.horizontalAdvance(lb) for lb in labels) / max(1, band - 6)))
    p.setPen(QColor(INK2))
    for i, lb in enumerate(labels):
        if i % every == 0:
            cx = plot.left() + band * i + band / 2
            p.drawText(QRectF(cx - band * every / 2, plot.bottom() + 6, band * every, 18), Qt.AlignHCenter,
                       fm.elidedText(lb, Qt.ElideRight, band * every - 4))
    if kind in ("bar", "stacked"):
        groups = 1 if kind == "stacked" else len(series)
        bw = min(48, band * 0.72 / groups)
        for i in range(n):
            cx = plot.left() + band * i + band / 2
            if kind == "stacked":
                up, down = 0.0, 0.0
                for k, (_nm, vs) in enumerate(series):
                    v = vs[i]
                    base = up if v >= 0 else down
                    y0, y1 = sorted((Y(base), Y(base + v)))
                    r = QRectF(cx - bw / 2, y0, bw, max(0.0, y1 - y0 - 2))
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(SERIES[k]))
                    last = k == len(series) - 1
                    if last:
                        rounded_bar(p, r, 4)
                    else:
                        p.drawRect(r)
                    if v >= 0:
                        up += v
                    else:
                        down += v
                continue
            x = cx - bw * groups / 2
            for k, (_nm, vs) in enumerate(series):
                v = vs[i]
                y0, y1 = sorted((Y(0), Y(v)))
                r = QRectF(x + k * bw + 1, y0, bw - 2, max(1.5, y1 - y0))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(SERIES[k]))
                if v >= 0:
                    rounded_bar(p, r, 4)
                else:
                    p.drawRoundedRect(r, 2, 2)
                if n * groups <= 14:
                    p.setPen(QColor(INK2))
                    p.setFont(font(11))
                    ty = r.top() - 16 if v >= 0 else r.bottom() + 2
                    p.drawText(QRectF(r.center().x() - 40, ty, 80, 14), Qt.AlignHCenter, fmt_num(v))
                    p.setFont(font(12))
        return
    for k, (_nm, vs) in enumerate(series):
        pts = [QPointF(plot.left() + band * i + band / 2, Y(v)) for i, v in enumerate(vs)]
        col = QColor(SERIES[k])
        if kind == "area":
            path = QPainterPath(QPointF(pts[0].x(), Y(max(lo, 0))))
            for q in pts:
                path.lineTo(q)
            path.lineTo(QPointF(pts[-1].x(), Y(max(lo, 0))))
            path.closeSubpath()
            fill = QColor(col)
            fill.setAlpha(46 if len(series) > 1 else 60)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawPath(path)
        p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for a, b in zip(pts, pts[1:]):
            p.drawLine(a, b)
        if n <= 24:
            for q in pts:
                p.setPen(QPen(QColor(SURFACE), 2))
                p.setBrush(col)
                p.drawEllipse(q, 4.5, 4.5)
        p.setPen(QColor(INK2))
        p.setFont(font(11, True))
        p.drawText(QRectF(pts[-1].x() - 60, pts[-1].y() - 22, 120, 14), Qt.AlignHCenter, fmt_num(vs[-1]))
        p.setFont(font(12))


def draw_pie(p, spec, w, h, top):
    labels, vals = spec["labels"], spec["series"][0][1]
    total = sum(vals) or 1
    order = sorted(range(len(vals)), key=lambda i: -vals[i])
    if len(order) > 8:
        rest = sum(vals[i] for i in order[7:])
        order = order[:7]
        labels = [labels[i] for i in order] + [t("Other")]
        vals = [vals[i] for i in order] + [rest]
        order = list(range(8))
    size = min(h - top - 20, w * 0.48)
    pie = QRectF(28, top + (h - top - size) / 2, size, size)
    ang = 90 * 16
    for k, i in enumerate(order):
        span = -vals[i] / total * 360 * 16
        p.setPen(QPen(QColor(SURFACE), 2))
        p.setBrush(QColor(SERIES[k] if k < 7 or labels[i] != t("Other") else "#9c9c9c"))
        p.drawPie(pie, int(ang), int(span))
        ang += span
    if spec["type"] == "donut":
        hole = pie.adjusted(size * 0.23, size * 0.23, -size * 0.23, -size * 0.23)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SURFACE))
        p.drawEllipse(hole)
        p.setPen(QColor(INK))
        p.setFont(font(20, True))
        p.drawText(hole, Qt.AlignCenter, fmt_num(total, short=False))
    x = pie.right() + 36
    row = min(30, (h - top - 20) / max(1, len(order)))
    y = top + (h - top - row * len(order)) / 2
    for k, i in enumerate(order):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SERIES[k] if k < 7 or labels[i] != t("Other") else "#9c9c9c"))
        p.drawRoundedRect(QRectF(x, y + row / 2 - 6, 12, 12), 3, 3)
        p.setPen(QColor(INK))
        p.setFont(font(13))
        fm = QFontMetricsF(p.font())
        p.drawText(QRectF(x + 20, y, w - x - 130, row), Qt.AlignVCenter, fm.elidedText(labels[i], Qt.ElideRight, w - x - 130))
        p.setPen(QColor(INK2))
        p.drawText(QRectF(w - 160, y, 140, row), Qt.AlignVCenter | Qt.AlignRight,
                   f"{fmt_num(vals[i], short=False)} · %{round(100 * vals[i] / total)}")
        y += row


def chart_size(spec):
    if spec["type"] == "hbar":
        return 760, max(260, 90 + len(spec["labels"]) * max(26, 16 * len(spec["series"])) + (30 if spec["title"] else 0))
    return 760, 440


DUR = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(d|g|gün|day|days|w|h|hafta|week|weeks)$", re.I)


def date_parser(fmt):
    py = (fmt or "YYYY-MM-DD").replace("YYYY", "%Y").replace("YY", "%y").replace("MM", "%m").replace("DD", "%d")

    def parse(s):
        s = s.strip()
        for f in (py, "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, f).date()
            except ValueError:
                pass
        raise ValueError
    return parse


def add_days(d, n, weekends_off):
    if not weekends_off:
        return d + timedelta(days=n)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    left = n
    while left > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def parse_gantt(code):
    title, fmt, weekends_off, section = "", "YYYY-MM-DD", False, ""
    tasks, ids, sections = [], {}, []
    parse = date_parser(fmt)
    for n, raw in enumerate(code.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.startswith("#") or line.lower() == "gantt":
            continue
        low = line.lower()
        if low.startswith(("title ", "başlık ")):
            title = line.split(" ", 1)[1].strip()
            continue
        if low.startswith("dateformat "):
            fmt = line.split(" ", 1)[1].strip()
            parse = date_parser(fmt)
            continue
        if low.startswith(("axisformat ", "todaymarker ", "tickinterval ", "weekday ")):
            continue
        if low.startswith("excludes "):
            weekends_off = "weekend" in low or "hafta sonu" in low
            continue
        if low.startswith(("section ", "bölüm ")):
            section = line.split(" ", 1)[1].strip()
            sections.append(section)
            continue
        if ":" not in line:
            raise ValueError(t("Line {n}: write 'Task name : start, duration'", n=n))
        name, meta = line.split(":", 1)
        parts = [m.strip() for m in meta.split(",") if m.strip()]
        tags = set()
        while parts and parts[0].lower() in ("done", "active", "crit", "milestone", "bitti", "aktif", "kritik", "kilometre"):
            tags.add({"bitti": "done", "aktif": "active", "kritik": "crit", "kilometre": "milestone"}.get(parts[0].lower(), parts[0].lower()))
            parts.pop(0)
        tid = None
        if len(parts) == 3 or (len(parts) == 2 and re.fullmatch(r"[^\d\W][\w-]*", parts[0])
                               and not parts[0].lower().startswith(("after", "sonra"))):
            tid = parts.pop(0)
        if not parts:
            raise ValueError(t("Line {n}: add a start and a duration (e.g. 2026-01-05, 5d)", n=n))
        if len(parts) == 1:
            start_s, end_s = None, parts[0]
        else:
            start_s, end_s = parts[0], parts[1]
        if start_s is None:
            if not tasks:
                raise ValueError(t("Line {n}: the first task needs a start date", n=n))
            start = tasks[-1]["end"]
        elif start_s.lower().startswith(("after ", "sonra ")):
            refs = start_s.split()[1:]
            missing = [r for r in refs if r not in ids]
            if missing:
                raise ValueError(t("Line {n}: unknown task id '{id}'", n=n, id=missing[0]))
            start = max(ids[r]["end"] for r in refs)
        else:
            try:
                start = parse(start_s)
            except ValueError:
                raise ValueError(t("Line {n}: cannot read the date '{d}' (format {f})", n=n, d=start_s, f=fmt))
        m = DUR.match(end_s)
        if m:
            k = float(m.group(1).replace(",", "."))
            unit = m.group(2).lower()
            days = k * 7 if unit in ("w", "h", "hafta", "week", "weeks") else k
            end = add_days(start, int(round(days)), weekends_off) if days else start
            shown_days = int(round(days))
        else:
            try:
                end = parse(end_s)
            except ValueError:
                raise ValueError(t("Line {n}: '{d}' is not a date or a duration like 5d / 2w", n=n, d=end_s))
            if end < start:
                raise ValueError(t("Line {n}: ends before it starts", n=n))
        task = {"name": name.strip(), "section": section, "start": start, "end": end, "tags": tags,
                "days": shown_days if m else (end - start).days}
        if "milestone" in tags:
            task["end"] = start
        tasks.append(task)
        if tid:
            ids[tid] = task
    if not tasks:
        raise ValueError(t("Add at least one task"))
    if not sections:
        sections = [""]
    return {"title": title, "tasks": tasks, "sections": [s for s in dict.fromkeys(tk["section"] for tk in tasks)]}


def _is_date(s, parse):
    try:
        parse(s)
        return True
    except ValueError:
        return False


GANTT_ROW = 30


def gantt_size(spec):
    rows = len(spec["tasks"])
    return 980, 16 + (34 if spec["title"] else 0) + 34 + rows * GANTT_ROW + 28


def draw_gantt(p, spec, w, h):
    tasks = spec["tasks"]
    y = 16
    if spec["title"]:
        p.setFont(font(17, True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(20, y, w - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, spec["title"])
        y += 34
    d0 = min(tk["start"] for tk in tasks)
    d1 = max(tk["end"] for tk in tasks)
    span = max(1, (d1 - d0).days)
    pad = max(1, round(span * 0.03))
    d0 -= timedelta(days=pad)
    d1 += timedelta(days=pad)
    span = (d1 - d0).days or 1
    p.setFont(font(12))
    fm = QFontMetricsF(p.font())
    name_w = min(w * 0.32, max(fm.horizontalAdvance(tk["name"]) for tk in tasks) + 40)
    plot = QRectF(20 + name_w, y + 34, w - 40 - name_w - 64, len(tasks) * GANTT_ROW)
    X = lambda d: plot.left() + (d - d0).days / span * plot.width()
    loc = QLocale(locale_name())

    if span <= 24:
        ticks = [d0 + timedelta(days=k) for k in range(span + 1)]
        lab = lambda d: loc.toString(d, "d MMM")
        ticks = ticks[::max(1, math.ceil(len(ticks) / 12))]
    elif span <= 150:
        first = d0 + timedelta(days=(7 - d0.weekday()) % 7)
        ticks = [first + timedelta(weeks=k) for k in range((d1 - first).days // 7 + 1)]
        ticks = ticks[::max(1, math.ceil(len(ticks) / 12))]
        lab = lambda d: loc.toString(d, "d MMM")
    else:
        ticks, d = [], date(d0.year, d0.month, 1)
        while d <= d1:
            if d >= d0:
                ticks.append(d)
            d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        ticks = ticks[::max(1, math.ceil(len(ticks) / 12))]
        lab = lambda d: loc.toString(d, "MMM yyyy")

    sec_color = {s: SERIES[k % len(SERIES)] for k, s in enumerate(spec["sections"])}
    for k, tk in enumerate(tasks):
        if k == 0 or tk["section"] != tasks[k - 1]["section"]:
            end = k
            while end < len(tasks) and tasks[end]["section"] == tk["section"]:
                end += 1
            band = QRectF(16, plot.top() + k * GANTT_ROW, w - 32, (end - k) * GANTT_ROW)
            if spec["sections"].index(tk["section"]) % 2 == 0:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#f6f6f8"))
                p.drawRoundedRect(band, 6, 6)
            if tk["section"]:
                p.setPen(QColor(INK2))
                p.setFont(font(10, True))
                p.drawText(QRectF(24, band.top() + 1, name_w, 13), Qt.AlignLeft | Qt.AlignVCenter, tk["section"].upper())
    for d in ticks:
        x = X(d)
        if x > plot.right() + 20:
            continue
        p.setPen(QPen(QColor(GRID), 1))
        p.drawLine(QPointF(x, plot.top() - 6), QPointF(x, plot.bottom()))
        p.setPen(QColor(INK2))
        p.setFont(font(11))
        p.drawText(QRectF(x - 45, plot.top() - 28, 90, 18), Qt.AlignHCenter | Qt.AlignVCenter, lab(d))
    today = date.today()
    if d0 <= today <= d1:
        x = X(today)
        p.setPen(QPen(QColor(CRITICAL), 1.5, Qt.DashLine))
        p.drawLine(QPointF(x, plot.top() - 8), QPointF(x, plot.bottom() + 4))
        p.setFont(font(10, True))
        p.setPen(QColor(CRITICAL))
        p.drawText(QRectF(x - 40, plot.bottom() + 4, 80, 14), Qt.AlignHCenter, t("Today"))
    for k, tk in enumerate(tasks):
        cy = plot.top() + k * GANTT_ROW + GANTT_ROW / 2 + (4 if tk["section"] else 0)
        p.setFont(font(12, "crit" in tk["tags"]))
        p.setPen(QColor(INK))
        fm = QFontMetricsF(p.font())
        p.drawText(QRectF(30, cy - 10, name_w - 20, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(tk["name"], Qt.ElideRight, name_w - 20))
        col = QColor(CRITICAL if "crit" in tk["tags"] else sec_color[tk["section"]])
        if "milestone" in tk["tags"]:
            x = X(tk["start"])
            path = QPainterPath()
            path.moveTo(x, cy - 8)
            path.lineTo(x + 8, cy)
            path.lineTo(x, cy + 8)
            path.lineTo(x - 8, cy)
            path.closeSubpath()
            p.setPen(QPen(QColor(SURFACE), 2))
            p.setBrush(col)
            p.drawPath(path)
            p.setPen(QColor(INK2))
            p.setFont(font(11))
            p.drawText(QRectF(x + 12, cy - 9, 120, 18), Qt.AlignVCenter, QLocale(locale_name()).toString(tk["start"], "d MMM"))
            continue
        x0, x1 = X(tk["start"]), max(X(tk["end"]), X(tk["start"]) + 4)
        r = QRectF(x0, cy - 8, x1 - x0, 16)
        fill = QColor(col)
        if "done" in tk["tags"]:
            fill.setAlpha(110)
        p.setPen(QPen(col.darker(125), 1.6) if "active" in tk["tags"] else Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(r, 4, 4)
        txt = t("{n} d", n=tk["days"]) + (" ✓" if "done" in tk["tags"] else "")
        p.setFont(font(10, True))
        fm = QFontMetricsF(p.font())
        if fm.horizontalAdvance(txt) + 10 < r.width():
            p.setPen(QColor("white"))
            p.drawText(r, Qt.AlignCenter, txt)
        else:
            p.setPen(QColor(INK2))
            p.drawText(QRectF(r.right() + 5, r.top() - 2, 90, r.height() + 4), Qt.AlignVCenter, txt)


def parse_table(code):
    opts, rows = header_lines(code, {"title", "başlık"})
    cells = [split_row(line) for _n, line in rows]
    if not cells:
        raise ValueError(t("Write the header row, then one row per line (separate cells with , ; or |)"))
    cells = [r for r in cells if not all(set(c) <= set("-: ") for c in r)]
    width = max(len(r) for r in cells)
    cells = [r + [""] * (width - len(r)) for r in cells]
    numeric = []
    for k in range(width):
        col = [r[k] for r in cells[1:] if r[k]]
        try:
            [num(c) for c in col]
            numeric.append(bool(col))
        except ValueError:
            numeric.append(False)
    return {"title": opts.get("title") or opts.get("başlık") or "", "rows": cells, "numeric": numeric}


def table_widths(spec):
    fm, fb = QFontMetricsF(font(12)), QFontMetricsF(font(12, True))
    width = len(spec["rows"][0])
    ws = []
    for k in range(width):
        m = fb.horizontalAdvance(spec["rows"][0][k])
        for r in spec["rows"][1:]:
            m = max(m, fm.horizontalAdvance(r[k]))
        ws.append(min(320, m + 24))
    return ws


def table_size(spec):
    return int(sum(table_widths(spec)) + 40), int(20 + (32 if spec["title"] else 0) + len(spec["rows"]) * 30 + 20)


def draw_table(p, spec, w, h):
    y = 20
    if spec["title"]:
        p.setFont(font(16, True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(20, y - 4, w - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, spec["title"])
        y += 32
    ws = table_widths(spec)
    total = sum(ws)
    scale = (w - 40) / total if total else 1
    ws = [x * scale for x in ws]
    for ri, row in enumerate(spec["rows"]):
        r = QRectF(20, y, w - 40, 30)
        if ri == 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f2f2f4"))
            p.drawRoundedRect(r, 6, 6)
        elif ri % 2 == 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#fafafb"))
            p.drawRect(r)
        x = 20
        for k, cell in enumerate(row):
            p.setFont(font(12, ri == 0))
            p.setPen(QColor(INK if ri == 0 or k == 0 else "#333333"))
            al = Qt.AlignRight if spec["numeric"][k] and ri > 0 else Qt.AlignLeft
            fm = QFontMetricsF(p.font())
            p.drawText(QRectF(x + 12, y, ws[k] - 24, 30), al | Qt.AlignVCenter, fm.elidedText(cell, Qt.ElideRight, ws[k] - 24))
            x += ws[k]
        if ri > 0:
            p.setPen(QPen(QColor("#ececef"), 1))
            p.drawLine(QPointF(20, y + 30), QPointF(w - 20, y + 30))
        y += 30


def parse_flow(code):
    title, nodes, edges = "", [], []

    def node(name):
        name = name.strip()
        if not name:
            raise ValueError
        if name not in nodes:
            nodes.append(name)
        return name
    for n, raw in enumerate(code.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        low = line.lower()
        if low.startswith(("title:", "başlık:", "title ")):
            title = line.split(":", 1)[1].strip() if ":" in line else line.split(" ", 1)[1].strip()
            continue
        if "->" not in line:
            try:
                node(line)
            except ValueError:
                pass
            continue
        label = ""
        if " : " in line:
            line, label = line.rsplit(" : ", 1)
        parts = [x for x in line.split("->")]
        try:
            names = [node(x) for x in parts]
        except ValueError:
            raise ValueError(t("Line {n}: every arrow needs a box on both sides (A -> B)", n=n))
        for a, b in zip(names, names[1:]):
            edges.append((a, b, label.strip() if b == names[-1] else ""))
    if not nodes:
        raise ValueError(t("Write boxes joined by arrows, e.g. Start -> Study -> Exam"))
    if len(nodes) > 40:
        raise ValueError(t("At most 40 boxes"))

    order = {nm: k for k, nm in enumerate(nodes)}
    fwd = [(a, b, lb) for a, b, lb in edges if order[b] > order[a]]
    level = {nm: 0 for nm in nodes}
    for _ in range(len(nodes)):
        changed = False
        for a, b, _lb in fwd:
            if level[b] < level[a] + 1:
                level[b] = level[a] + 1
                changed = True
        if not changed:
            break
    layers = {}
    for nm in nodes:
        layers.setdefault(level[nm], []).append(nm)
    return {"title": title, "nodes": nodes, "edges": edges, "level": level, "layers": layers}


FLOW_W, FLOW_H, FLOW_GAP_X, FLOW_GAP_Y = 170, 46, 36, 46


def flow_size(spec):
    widest = max(len(v) for v in spec["layers"].values())
    w = max(520, widest * (FLOW_W + FLOW_GAP_X) + 120)
    h = 20 + (34 if spec["title"] else 0) + len(spec["layers"]) * (FLOW_H + FLOW_GAP_Y) + 10
    return w, h


def flow_shape(name, is_end):
    if name.endswith("?"):
        return "decision"
    return "pill" if is_end else "box"


def draw_flow(p, spec, w, h):
    y = 16
    if spec["title"]:
        p.setFont(font(17, True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(20, y, w - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, spec["title"])
        y += 34
    pos = {}
    nlayers = len(spec["layers"])
    for lv in range(nlayers):
        row = spec["layers"].get(lv, [])
        total = len(row) * FLOW_W + (len(row) - 1) * FLOW_GAP_X
        x = (w - total) / 2
        cy = y + 10 + lv * (FLOW_H + FLOW_GAP_Y) + FLOW_H / 2
        for nm in row:
            pos[nm] = QPointF(x + FLOW_W / 2, cy)
            x += FLOW_W + FLOW_GAP_X
    outs = {nm for nm, _b, _l in spec["edges"]}
    ins = {b for _a, b, _l in spec["edges"]}
    order = {nm: k for k, nm in enumerate(spec["nodes"])}

    def box_rect(nm):
        c = pos[nm]
        return QRectF(c.x() - FLOW_W / 2, c.y() - FLOW_H / 2, FLOW_W, FLOW_H)

    def arrow(a, b, col):
        import math as _m
        ang = _m.atan2(b.y() - a.y(), b.x() - a.x())
        p.setPen(QPen(col, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(a, b)
        tip = QPainterPath(b)
        tip.lineTo(b.x() - 9 * _m.cos(ang - 0.42), b.y() - 9 * _m.sin(ang - 0.42))
        tip.lineTo(b.x() - 9 * _m.cos(ang + 0.42), b.y() - 9 * _m.sin(ang + 0.42))
        tip.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(tip)

    edge_col = QColor("#8a8a8e")
    for a, b, lb in spec["edges"]:
        ra, rb = box_rect(a), box_rect(b)
        if order[b] > order[a] and spec["level"][b] > spec["level"][a]:
            start = QPointF(ra.center().x(), ra.bottom())
            end = QPointF(rb.center().x(), rb.top())
            if abs(start.x() - end.x()) < 1:
                arrow(start, end, edge_col)
            else:
                midy = (start.y() + end.y()) / 2
                p.setPen(QPen(edge_col, 1.6))
                p.setBrush(Qt.NoBrush)
                path = QPainterPath(start)
                path.lineTo(start.x(), midy)
                path.lineTo(end.x(), midy)
                p.drawPath(path)
                arrow(QPointF(end.x(), midy), end, edge_col)
            lpos = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        else:

            side = max(ra.right(), rb.right()) + 22 + 8 * (order[a] % 3)
            p.setPen(QPen(edge_col, 1.4, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(ra.right(), ra.center().y()))
            path.lineTo(side, ra.center().y())
            path.lineTo(side, rb.center().y())
            p.drawPath(path)
            arrow(QPointF(side, rb.center().y()), QPointF(rb.right(), rb.center().y()), edge_col)
            lpos = QPointF(side, (ra.center().y() + rb.center().y()) / 2)
        if lb:
            p.setFont(font(11, True))
            fm = QFontMetricsF(p.font())
            tw = fm.horizontalAdvance(lb) + 12
            r = QRectF(lpos.x() - tw / 2, lpos.y() - 10, tw, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(SURFACE))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(INK2))
            p.drawText(r, Qt.AlignCenter, lb)
    for k, nm in enumerate(spec["nodes"]):
        r = box_rect(nm)
        shape = flow_shape(nm, nm not in ins or nm not in outs)
        col = QColor(SERIES[0])
        p.setPen(QPen(col, 1.6))
        fill = QColor(col)
        fill.setAlpha(26)
        if shape == "decision":
            col = QColor(SERIES[1])
            fill = QColor(col)
            fill.setAlpha(30)
            p.setPen(QPen(col, 1.6))
            path = QPainterPath(QPointF(r.center().x(), r.top() - 6))
            path.lineTo(r.right(), r.center().y())
            path.lineTo(r.center().x(), r.bottom() + 6)
            path.lineTo(r.left(), r.center().y())
            path.closeSubpath()
            p.setBrush(fill)
            p.drawPath(path)
        elif shape == "pill":
            col = QColor(SERIES[2])
            fill = QColor(col)
            fill.setAlpha(34)
            p.setPen(QPen(col, 1.6))
            p.setBrush(fill)
            p.drawRoundedRect(r, FLOW_H / 2, FLOW_H / 2)
        else:
            p.setBrush(fill)
            p.drawRoundedRect(r, 10, 10)
        p.setPen(QColor(INK))
        p.setFont(font(12.5, shape != "box"))
        inner = r.adjusted(14 if shape != "decision" else 28, 2, -(14 if shape != "decision" else 28), -2)
        p.drawText(inner, Qt.AlignCenter | Qt.TextWordWrap, nm)


def parse_timeline(code):
    opts, rows = header_lines(code, {"title", "başlık"})
    events = []
    parse = date_parser("YYYY-MM-DD")
    for n, line in rows:
        if ":" not in line:
            raise ValueError(t("Line {n}: write 'date : event', e.g. 2026-11-17 : Midterm", n=n))
        d, txt = line.split(":", 1)
        try:
            day = parse(d)
        except ValueError:
            raise ValueError(t("Line {n}: cannot read the date '{d}' (format {f})", n=n, d=d.strip(), f="YYYY-MM-DD"))
        events.append((day, txt.strip()))
    if not events:
        raise ValueError(t("Write one event per line: 2026-11-17 : Midterm"))
    events.sort()
    return {"title": opts.get("title") or opts.get("başlık") or "", "events": events}


def timeline_size(spec):
    return max(760, 150 * len(spec["events"]) + 80), 300 + (30 if spec["title"] else 0)


def draw_timeline(p, spec, w, h):
    y = 16
    if spec["title"]:
        p.setFont(font(17, True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(20, y, w - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, spec["title"])
        y += 30
    ev = spec["events"]
    line_y = y + (h - y) / 2
    x0, x1 = 60, w - 60
    d0, d1 = ev[0][0], ev[-1][0]
    span = max(1, (d1 - d0).days)
    xs = [x0 + (d - d0).days / span * (x1 - x0) if len(ev) > 1 else (x0 + x1) / 2 for d, _t in ev]

    minimum = (x1 - x0) / max(1, len(ev) - 1) * 0.55 if len(ev) > 1 else 0
    for k in range(1, len(xs)):
        xs[k] = max(xs[k], xs[k - 1] + minimum)
    if len(xs) > 1 and xs[-1] > x1:
        sc = (x1 - x0) / (xs[-1] - x0)
        xs = [x0 + (x - x0) * sc for x in xs]
    p.setPen(QPen(QColor(GRID), 3, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(x0 - 20, line_y), QPointF(x1 + 20, line_y))
    today = date.today()
    if d0 <= today <= d1 and len(ev) > 1:
        tx = x0 + (today - d0).days / span * (x1 - x0)
        p.setPen(QPen(QColor(CRITICAL), 1.5, Qt.DashLine))
        p.drawLine(QPointF(tx, line_y - 70), QPointF(tx, line_y + 70))
        p.setFont(font(10, True))
        p.setPen(QColor(CRITICAL))
        p.drawText(QRectF(tx - 40, line_y + 72, 80, 14), Qt.AlignHCenter, t("Today"))
    loc = QLocale(locale_name())
    slot = min(170, (x1 - x0) / max(1, len(ev) - 1) * 1.8 if len(ev) > 1 else 220)
    for k, ((d, txt), x) in enumerate(zip(ev, xs)):
        up = k % 2 == 0
        col = QColor(SERIES[k % len(SERIES)])
        past = d < today
        stem_end = line_y - 34 if up else line_y + 34
        p.setPen(QPen(QColor("#c7c7cc"), 1.2))
        p.drawLine(QPointF(x, line_y - 9 if up else line_y + 9), QPointF(x, stem_end))
        p.setPen(QPen(QColor(SURFACE), 2.5))
        fill = QColor(col).lighter(135) if past else QColor(col)
        p.setBrush(fill)
        p.drawEllipse(QPointF(x, line_y), 7.5, 7.5)
        box = QRectF(x - slot / 2, stem_end - 52 if up else stem_end + 4, slot, 48)
        p.setFont(font(11, True))
        p.setPen(QColor(col.darker(115)))
        p.drawText(QRectF(box.left(), box.top() if up else box.top(), box.width(), 16),
                   Qt.AlignHCenter | Qt.AlignVCenter, loc.toString(d, "d MMM yyyy"))
        p.setFont(font(12.5, False))
        p.setPen(QColor(INK2 if past else INK))
        p.drawText(QRectF(box.left(), box.top() + 16, box.width(), 34), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, txt)


def build(kind, code):
    if kind == "chart":
        spec = parse_chart(code)
        return spec, chart_size(spec), draw_chart
    if kind == "gantt":
        spec = parse_gantt(code)
        return spec, gantt_size(spec), draw_gantt
    if kind == "flow":
        spec = parse_flow(code)
        return spec, flow_size(spec), draw_flow
    if kind == "timeline":
        spec = parse_timeline(code)
        return spec, timeline_size(spec), draw_timeline
    spec = parse_table(code)
    return spec, table_size(spec), draw_table


def render(kind, code, scale=3.0):
    spec, (w, h), fn = build(kind, code)
    img = QImage(int(w * scale), int(h * scale), QImage.Format_ARGB32)
    img.fill(QColor(SURFACE))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.scale(scale, scale)
    fn(p, spec, w, h)
    p.end()
    return img, (w, h)


TEMPLATES = {
    "chart": [
        ("Column chart", "title: Aylık çalışma saati\ntype: bar\nunit: sa\nAy, Matematik, Fizik\nEylül, 12, 8\nEkim, 18, 11\nKasım, 22, 15\nAralık, 16, 19"),
        ("Horizontal bars", "title: En çok kullanılan uygulamalar\ntype: hbar\nunit: dk\nFirefox, 190\nVS Code, 120\nWord, 45\nDiscord, 30"),
        ("Line chart", "title: Sınav puanları\ntype: line\nSınav, Ben, Sınıf ortalaması\nVize 1, 62, 58\nQuiz 1, 70, 61\nVize 2, 78, 60\nQuiz 2, 85, 64\nFinal, 88, 63"),
        ("Area chart", "title: Haftalık okunan sayfa\ntype: area\nPzt, 20\nSal, 35\nÇar, 28\nPer, 42\nCum, 30\nCmt, 55\nPaz, 48"),
        ("Pie chart", "title: Zaman dağılımı\ntype: pie\nDers, 40\nUyku, 32\nSpor, 8\nSosyal, 12\nDiğer, 8"),
        ("Donut chart", "title: Bütçe\ntype: donut\nKira, 9000\nMutfak, 4500\nUlaşım, 1500\nEğlence, 1200"),
        ("Stacked columns", "title: Çeyreklik gelir\ntype: stacked\nÇeyrek, Ürün A, Ürün B, Ürün C\nQ1, 30, 20, 10\nQ2, 35, 22, 14\nQ3, 40, 25, 15\nQ4, 46, 28, 20"),
    ],
    "gantt": [
        ("Project plan", "gantt\ntitle Bitirme projesi\ndateFormat YYYY-MM-DD\nsection Araştırma\nKaynak taraması :done, a1, 2026-12-01, 7d\nKonu seçimi :done, a2, after a1, 3d\nsection Geliştirme\nTasarım :active, b1, after a2, 6d\nKodlama :crit, b2, after b1, 14d\nTestler :b3, after b2, 5d\nsection Teslim\nRapor yazımı :c1, after b2, 10d\nSunum :milestone, m1, after c1, 0d"),
        ("Exam study plan", "gantt\ntitle Final hazırlığı\ndateFormat YYYY-MM-DD\nexcludes weekends\nsection Matematik\nKonu tekrarı :m1, 2026-12-07, 5d\nSoru çözümü :crit, m2, after m1, 4d\nsection Fizik\nFormül özeti :f1, 2026-12-09, 3d\nÇıkmış sorular :f2, after f1, 5d\nsection Sınavlar\nMatematik finali :milestone, after m2, 0d\nFizik finali :milestone, after f2, 0d"),
    ],
    "table": [
        ("Simple table", "title: Ders programı\nGün | Ders | Saat | Derslik\nPazartesi | Matematik | 09:00 | A-101\nSalı | Fizik | 11:00 | B-204\nÇarşamba | Kimya | 13:30 | Lab 2\nPerşembe | İngilizce | 10:00 | C-12"),
        ("Grade table", "title: Not durumu\nDers; Vize; Final; Ortalama\nMatematik; 62; 80; 72,8\nFizik; 70; 75; 73\nKimya; 55; 68; 62,8"),
    ],
    "flow": [
        ("Decision flow", "title: Ödev teslim süreci\nBaşla -> Konuyu oku -> Taslak yaz -> Hocaya gönder -> Onaylandı mı?\n"
                          "Onaylandı mı? -> Teslim et : Evet\nOnaylandı mı? -> Taslak yaz : Hayır\nTeslim et -> Bitti"),
        ("Simple steps", "title: Sabah rutini\nUyan -> Kahvaltı -> Tekrar (30 dk) -> Derse git"),
    ],
    "timeline": [
        ("Semester timeline", "title: Güz dönemi\n2026-09-28 : Dersler başlıyor\n2026-10-29 : Resmî tatil\n"
                              "2026-11-16 : Vize haftası\n2026-12-25 : Son ders günü\n2027-01-04 : Final haftası"),
        ("Project milestones", "title: Proje kilometre taşları\n2026-12-01 : Başlangıç\n2026-12-15 : Ara rapor\n"
                               "2027-01-10 : Prototip\n2027-02-01 : Teslim"),
    ],
}

HELP = {
    "chart": "title: Başlık\ntype: bar | hbar | line | area | pie | donut | stacked\nunit: birim (isteğe bağlı)\n"
             "İlk satır başlık olabilir: Etiket, Seri 1, Seri 2\nSonra her satır: Etiket, sayı, sayı …\n"
             "Ayırıcı: virgül , noktalı virgül ; veya |",
    "gantt": "title Başlık · dateFormat YYYY-MM-DD · excludes weekends\nsection Bölüm adı\n"
             "Görev adı : [done|active|crit|milestone,] [id,] başlangıç, süre\n"
             "başlangıç: 2026-12-01 veya after id · süre: 5d (gün), 2w (hafta) veya bitiş tarihi\n"
             "Başlangıç yazılmazsa önceki görev bitince başlar.",
    "table": "title: Başlık (isteğe bağlı)\nİlk satır sütun başlıkları, sonra her satır bir kayıt.\n"
             "Hücreleri | ; , veya Tab ile ayır. Sayı sütunları sağa yaslanır.",
}
HELP["flow"] = ("title: Başlık\nKutuları okla bağla:  Başla -> Çalış -> Sınav\nOka etiket:  Karar? -> Evet kutusu : Evet\n"
                "Sonu ? ile biten kutu karar (eşkenar dörtgen) olur. Başlangıç ve bitiş kutuları yuvarlak çizilir.")
HELP["timeline"] = ("title: Başlık\nHer satıra bir olay:  2026-11-16 : Vize haftası\n"
                    "Tarihler kendiliğinden sıralanır; geçmiş olaylar soluk, bugün kırmızı çizgiyle gösterilir.")
TITLES = {"chart": "Chart", "gantt": "Gantt chart", "table": "Table", "flow": "Flowchart", "timeline": "Timeline"}


class GraphicDialog(QDialog):

    def __init__(self, parent, kind, code=None, template=0):
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle(t(TITLES[kind]))
        self.resize(1180, 680)
        self.result_code = None
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        head = QHBoxLayout()
        ttl = QLabel(t(TITLES[kind]))
        ttl.setStyleSheet("font-size:20px;font-weight:700")
        head.addWidget(ttl)
        head.addStretch(1)
        head.addWidget(QLabel(t("Template")))
        self.tpl = QComboBox()
        for name, _c in TEMPLATES[kind]:
            self.tpl.addItem(t(name))
        self.tpl.setCurrentIndex(template if code is None else -1)
        self.tpl.activated.connect(self.use_template)
        head.addWidget(self.tpl)
        v.addLayout(head)
        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        self.editor = QPlainTextEdit()
        mono = QFont("Cascadia Mono")
        mono.setStyleHint(QFont.Monospace)
        mono.setPixelSize(14)
        self.editor.setFont(mono)
        self.editor.setTabStopDistance(28)
        self.editor.setStyleSheet('QPlainTextEdit{font-family:"Cascadia Mono","Consolas",monospace;font-size:14px;padding:12px}')
        self.editor.setPlainText(code if code is not None else TEMPLATES[kind][template][1])
        self.editor.textChanged.connect(lambda: self.timer.start())
        left.addWidget(self.editor, 1)
        hl = QLabel(HELP[kind])
        hl.setWordWrap(True)
        hl.setStyleSheet(f"color:{theme.solid_colors()['muted']};font-size:12px;background:{theme.solid_colors()['fill']};border-radius:10px;padding:10px 12px")
        left.addWidget(hl)
        lw = QWidget()
        lw.setLayout(left)
        lw.setMinimumWidth(400)
        body.addWidget(lw, 4)
        right = QVBoxLayout()
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(520, 380)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview.setStyleSheet(f"background:{theme.solid_colors()['fill']};border-radius:14px")
        right.addWidget(self.preview, 1)
        self.err = QLabel("")
        self.err.setWordWrap(True)
        self.err.setStyleSheet("color:#d70015;font-size:12.5px")
        right.addWidget(self.err)
        rw = QWidget()
        rw.setLayout(right)
        body.addWidget(rw, 6)
        v.addLayout(body, 1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton(t("Cancel"))
        cancel.setObjectName("plain")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton(t("Insert") if code is None else t("Update"))
        self.ok.setObjectName("primary")
        self.ok.clicked.connect(self.accept_code)
        btns.addWidget(cancel)
        btns.addWidget(self.ok)
        v.addLayout(btns)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.update_preview)
        self.img = None
        QTimer.singleShot(0, self.update_preview)

    def use_template(self, i):
        self.editor.setPlainText(TEMPLATES[self.kind][i][1])

    def update_preview(self):
        try:
            img, _size = render(self.kind, self.editor.toPlainText(), scale=2)
        except ValueError as e:
            self.err.setText(str(e) or t("Check the code"))
            self.ok.setEnabled(False)
            return
        except Exception as e:
            self.err.setText(t("Check the code") + f" ({e})")
            self.ok.setEnabled(False)
            return
        self.err.setText("")
        self.ok.setEnabled(True)
        self.img = img
        self.show_img()

    def show_img(self):
        if self.img is None:
            return
        box = self.preview.size()
        pm = QPixmap.fromImage(self.img)
        dpr = self.devicePixelRatioF()
        pm = pm.scaled(int((box.width() - 24) * dpr), int((box.height() - 24) * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        self.preview.setPixmap(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.show_img()

    def accept_code(self):
        self.result_code = self.editor.toPlainText()
        self.accept()
