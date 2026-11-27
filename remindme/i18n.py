import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCALES = os.path.join(ROOT, "locales")
_cache = {}


def load(lang):
    if lang not in _cache:
        try:
            with open(os.path.join(LOCALES, f"{lang}.json"), encoding="utf-8") as f:
                _cache[lang] = json.load(f)
        except (OSError, ValueError):
            _cache[lang] = {}
    return _cache[lang]


def section(lang, name):
    return load(lang).get(name, {}) if lang != "en" else {}


def text(lang, name, key, **values):
    s = section(lang, name).get(key, key)
    return s.format(**values) if values else s
