"""Jednoduchá lokalizace: zdrojové texty jsou česky, angličtina ze slovníku EN."""
import os

_lang = "cs"


def detect(pref="auto"):
    if pref in ("cs", "en"):
        return pref
    from .winutil import WIN, lang
    if WIN:
        return "cs" if lang() in ("cs", "sk") else "en"
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        v = os.environ.get(var, "")
        if v:
            return "cs" if v.lower().startswith(("cs", "sk")) else "en"
    return "en"


def set_language(code):
    global _lang
    _lang = code if code in ("cs", "en") else "cs"


def language():
    return _lang


def tr(text):
    if _lang == "en":
        return EN.get(text, text)
    return text


EN = {}
try:
    from .i18n_en import EN  # noqa: F811
except ImportError:
    pass
