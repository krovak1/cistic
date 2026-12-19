"""Nastavení a historie (JSON v ~/.config/cistic a ~/.local/share/cistic,
na Windows %APPDATA%\\Cistic a %LOCALAPPDATA%\\Cistic). Bez Qt."""
import json
import os
import time

from .winutil import WIN

DEFAULTS = {
    "lang": "auto", "theme": "dark", "bfu": True, "tray": False, "close_to_tray": False,
    "folders": [], "protected": [], "custom_rules": [],
    "schedule": {"enabled": False, "interval": "weekly"},
    "confirm": True, "tmp_days": 2, "units": "si", "start_hidden": False, "exclude_paths": [],
    "hide_empty": False, "geometry": None,
}


def conf_dir():
    if WIN:
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "Cistic")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "cistic")


def data_dir():
    if WIN:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "Cistic")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "cistic")


def migrate():
    """Přenese nastavení a historii ze starého názvu (cistic) do nového (cistic)."""
    if WIN:
        return
    import shutil
    for new in (conf_dir(), data_dir()):
        old = os.path.join(os.path.dirname(new), "dvojnik")
        if not os.path.exists(new) and os.path.isdir(old):
            try:
                shutil.copytree(old, new)
            except OSError:
                pass


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(os.path.join(conf_dir(), "config.json"), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    os.makedirs(conf_dir(), exist_ok=True)
    tmp = os.path.join(conf_dir(), "config.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, os.path.join(conf_dir(), "config.json"))


def get(key):
    return load().get(key, DEFAULTS.get(key))


def put(key, value):
    cfg = load()
    cfg[key] = value
    save(cfg)


def _hist_path():
    return os.path.join(data_dir(), "history.jsonl")


def add_history(kind, freed, files, details="", source="gui"):
    os.makedirs(data_dir(), exist_ok=True)
    rec = {"ts": int(time.time()), "kind": kind, "freed": int(freed), "files": int(files),
           "details": details, "source": source}
    with open(_hist_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_history(limit=1000):
    out = []
    try:
        with open(_hist_path(), encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out[-limit:][::-1]


def clear_history():
    try:
        os.remove(_hist_path())
    except OSError:
        pass
