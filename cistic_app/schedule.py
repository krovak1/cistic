"""Plánované čištění přes uživatelský systemd timer."""
import os
import subprocess
import sys

UNIT = "cistic-clean"
INTERVALS = {"daily": "daily", "weekly": "weekly", "monthly": "monthly"}


def unit_dir():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "systemd/user")


def launch_cmd():
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cistic.py")
    if main.startswith("/usr/share/cistic"):
        return "/usr/bin/cistic"
    return f"{sys.executable} {main}"


def exec_line():
    return launch_cmd() + " --scheduled"


def autostart_path():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart", "cistic.desktop")


def set_autostart(on):
    p = autostart_path()
    if on:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Čistič\nExec=%s --minimized\nIcon=cistic\n"
                    "X-GNOME-Autostart-enabled=true\n" % launch_cmd())
    else:
        try:
            os.remove(p)
        except OSError:
            pass


def autostart_enabled():
    return os.path.exists(autostart_path())


def render(interval):
    cal = INTERVALS.get(interval, "weekly")
    service = (f"[Unit]\nDescription=Čistič – plánované čištění\n\n[Service]\nType=oneshot\n"
               f"ExecStart={exec_line()}\nNice=19\nIOSchedulingClass=idle\n")
    timer = (f"[Unit]\nDescription=Čistič – plánované čištění ({cal})\n\n[Timer]\nOnCalendar={cal}\n"
             f"Persistent=true\nRandomizedDelaySec=15m\n\n[Install]\nWantedBy=timers.target\n")
    return service, timer


def _ctl(*args):
    try:
        r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except Exception as e:
        return False, str(e)


def _remove_legacy():
    _ctl("disable", "--now", "dvojnik-clean.timer")
    for ext in (".service", ".timer"):
        try:
            os.remove(os.path.join(unit_dir(), "dvojnik-clean" + ext))
        except OSError:
            pass


def enable(interval):
    _remove_legacy()
    d = unit_dir()
    os.makedirs(d, exist_ok=True)
    service, timer = render(interval)
    with open(os.path.join(d, UNIT + ".service"), "w", encoding="utf-8") as f:
        f.write(service)
    with open(os.path.join(d, UNIT + ".timer"), "w", encoding="utf-8") as f:
        f.write(timer)
    _ctl("daemon-reload")
    return _ctl("enable", "--now", UNIT + ".timer")


def disable():
    ok = _ctl("disable", "--now", UNIT + ".timer")
    for ext in (".service", ".timer"):
        try:
            os.remove(os.path.join(unit_dir(), UNIT + ext))
        except OSError:
            pass
    _ctl("daemon-reload")
    return ok


def is_enabled():
    ok, out = _ctl("is-enabled", UNIT + ".timer")
    return ok and out.startswith("enabled")


if os.name == "nt":
    from .schedule_win import (autostart_enabled, disable, enable, is_enabled, set_autostart)  # noqa: E402,F401,F811
