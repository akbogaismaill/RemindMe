from remindme import core, i18n

_state = {"lang": None}


def lang():
    if _state["lang"] is None:
        _state["lang"] = core.lang()
    return _state["lang"]


def set_lang(code):
    code = "tr" if code == "tr" else "en"
    core.set_setting("lang", code)
    _state["lang"] = code


def locale_name():
    return "tr_TR" if lang() == "tr" else "en_US"


def t(key, **values):
    s = i18n.section(lang(), "ui").get(key, key)
    for k, v in values.items():
        s = s.replace("{" + k + "}", str(v))
    return s


def tn(n, one, many, **values):
    key = one if lang() == "en" and n == 1 else many
    return t(key, n=n, **values)


def unit(u):
    return t(u or "")


def pct(v):
    v = round(v or 0)
    return f"%{v}" if lang() == "tr" else f"{v}%"


def num(x):
    x = float(x or 0)
    return str(int(x)) if x.is_integer() else f"{x:.1f}"


def duration(sec):
    sec = int(sec or 0)
    h, m = sec // 3600, (sec % 3600) // 60
    if h:
        return t("{h} h {m} min", h=h, m=m)
    if m:
        return t("{m} min", m=m)
    return t("{n} s", n=sec)
