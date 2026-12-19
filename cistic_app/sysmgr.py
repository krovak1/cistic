"""Správce spouštění a aplikací. Bez Qt."""
import configparser
import glob
import os
import re
import shutil
import subprocess

from .i18n import tr as _, language

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._:@-]*$")
USER_AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
MARK = "X-Cistic-Override=true"


def system_autostart_dirs():
    dirs = os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":")
    return [os.path.join(d, "autostart") for d in dirs if d]


def _parse(path):
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            cp.read_file(f)
    except (OSError, configparser.Error):
        return {}
    return dict(cp["Desktop Entry"]) if cp.has_section("Desktop Entry") else {}


def _enabled(d):
    return not (d.get("Hidden", "").lower() == "true" or d.get("X-GNOME-Autostart-enabled", "").lower() == "false")


def _name(d, fallback):
    lang = language()
    return d.get(f"Name[{lang}]") or d.get("Name") or fallback


def list_autostart(user_dir=None, system_dirs=None):
    user_dir = user_dir or USER_AUTOSTART
    entries = {}
    for sd in (system_dirs if system_dirs is not None else system_autostart_dirs()):
        for f in sorted(glob.glob(os.path.join(sd, "*.desktop"))):
            d = _parse(f)
            entries.setdefault(os.path.basename(f), dict(
                file=os.path.basename(f), name=_name(d, os.path.basename(f)), comment=d.get("Comment", ""),
                exec=d.get("Exec", ""), enabled=_enabled(d), path=f, system=True))
    for f in sorted(glob.glob(os.path.join(user_dir, "*.desktop"))):
        d = _parse(f)
        fn = os.path.basename(f)
        if fn in entries:
            e = entries[fn]
            e["enabled"] = _enabled(d)
            e["path"] = f
            if d.get("Name"):
                e["name"] = _name(d, e["name"])
        else:
            entries[fn] = dict(file=fn, name=_name(d, fn), comment=d.get("Comment", ""), exec=d.get("Exec", ""),
                               enabled=_enabled(d), path=f, system=False)
    return sorted(entries.values(), key=lambda e: e["name"].lower())


def _rewrite(path, enabled):
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    out, in_entry, done = [], False, False
    for ln in lines:
        s = ln.strip()
        if s.startswith("["):
            in_entry = s == "[Desktop Entry]"
            out.append(ln)
            if in_entry and not done:
                out.append("X-GNOME-Autostart-enabled=" + ("true" if enabled else "false"))
                if not enabled:
                    out.append("Hidden=true")
                done = True
            continue
        if in_entry and (s.startswith("Hidden=") or s.startswith("X-GNOME-Autostart-enabled=")):
            continue
        out.append(ln)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def set_autostart(entry, enabled, user_dir=None):
    user_dir = user_dir or USER_AUTOSTART
    os.makedirs(user_dir, exist_ok=True)
    up = os.path.join(user_dir, entry["file"])
    if os.path.exists(up):
        with open(up, encoding="utf-8", errors="replace") as f:
            ours = MARK in f.read()
        if enabled and ours:
            os.remove(up)            # byl to jen náš přepis systémové položky
        else:
            _rewrite(up, enabled)
        return
    if enabled:
        return
    with open(up, "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\nName=%s\nExec=%s\nHidden=true\n%s\n"
                % (entry["name"], entry["exec"] or "true", MARK))


# ---------- aplikace ----------
APP_DIRS = ["/usr/share/applications", "/usr/local/share/applications"]
_ENV = dict(os.environ, LC_ALL="C", LANG="C")


def _run(cmd, timeout=30, any_rc=False):
    """Spustí příkaz bez čekání na vstup a s časovým limitem; při chybě vrací prázdný řetězec."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_ENV,
                           stdin=subprocess.DEVNULL, errors="replace")
        return r.stdout if (r.returncode == 0 or any_rc) else ""
    except Exception:
        return ""


def _int(x, default=0):
    try:
        return int(str(x).strip())
    except (ValueError, TypeError):
        return default


def _chunks(seq, n=150):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def backends():
    out = []
    if shutil.which("dpkg-query") and shutil.which("apt-get"):
        out.append("apt")
    if shutil.which("dnf") and shutil.which("rpm"):
        out.append("dnf")
    if shutil.which("pacman"):
        out.append("pacman")
    if shutil.which("flatpak"):
        out.append("flatpak")
    return out


def _unit(txt):
    m = re.match(r"([\d.,]+)\s*([KMGT]?i?B)", txt.strip())
    if not m:
        return 0
    mult = {"B": 1, "KB": 1e3, "KiB": 1024, "MB": 1e6, "MiB": 1024 ** 2, "GB": 1e9, "GiB": 1024 ** 3}
    return int(float(m.group(1).replace(",", ".")) * mult.get(m.group(2), 1))


def desktop_apps():
    """[(cesta .desktop, název aplikace)] – jen viditelné aplikace."""
    out = []
    for d in APP_DIRS:
        for f in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            e = _parse(f)
            if not e or e.get("NoDisplay", "").lower() == "true" or e.get("Type", "Application") != "Application":
                continue
            out.append((f, _name(e, os.path.basename(f)[:-8])))
    return out


# --- čisté parsery (testovatelné)
def parse_dpkg_s(text):
    """'vlc: /usr/share/applications/vlc.desktop' -> {cesta: balíček}"""
    out = {}
    for ln in text.splitlines():
        if ": /" not in ln:
            continue
        pkg, path = ln.split(": /", 1)
        out["/" + path.strip()] = pkg.split(",")[0].split(":")[0].strip()
    return out


def parse_pacman_qo(text):
    out = {}
    for ln in text.splitlines():
        m = re.match(r"(/.+?) is owned by (\S+) ", ln)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def parse_rpm_qf(files, text):
    """Jeden řádek na soubor: 'NAME\tVER\tSIZE\tSUMMARY' nebo 'file ... is not owned by any package'."""
    out = {}
    lines = text.splitlines()
    for f, ln in zip(files, lines):
        p = ln.split("\t")
        if len(p) >= 3 and not ln.startswith("file "):
            out[f] = dict(name=p[0], version=p[1], size=_int(p[2]), summary=p[3] if len(p) > 3 else "")
    return out


def parse_pacman_qi(text):
    out, cur = [], {}
    for ln in text.splitlines() + [""]:
        if not ln.strip():
            if cur.get("Name"):
                out.append(dict(name=cur["Name"], version=cur.get("Version", ""),
                                size=_unit(cur.get("Installed Size", "")), summary=cur.get("Description", ""),
                                backend="pacman"))
            cur = {}
        elif ":" in ln:
            k, v = ln.split(":", 1)
            cur[k.strip()] = v.strip()
    return out


def _dedupe(pkgs):
    seen, out = set(), []
    for p in pkgs:
        key = (p["backend"], p["name"])
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


# --- aplikace podle .desktop souborů (rychlé, bez stahování metadat)
def apps_apt():
    apps = desktop_apps()
    owner = {}
    for ch in _chunks([f for f, _n in apps]):
        owner.update(parse_dpkg_s(_run(["dpkg", "-S", *ch], 30, any_rc=True)))
    titles = {}
    for f, n in apps:
        if f in owner:
            titles.setdefault(owner[f], n)
    info = {}
    for ch in _chunks(list(titles)):
        for ln in _run(["dpkg-query", "-W", "-f", "${Package}\t${Version}\t${Installed-Size}\t${binary:Summary}\n", *ch],
                       30, any_rc=True).splitlines():
            p = ln.split("\t")
            if len(p) >= 3:
                info[p[0]] = p
    out = []
    for name, title in titles.items():
        p = info.get(name, [name, "", "0", ""])
        out.append(dict(name=name, title=title, version=p[1], size=_int(p[2]) * 1024,
                        summary=p[3] if len(p) > 3 else "", backend="apt"))
    return out


def apps_dnf():
    apps = desktop_apps()
    files = [f for f, _n in apps]
    info = {}
    for ch in _chunks(files):
        info.update(parse_rpm_qf(ch, _run(
            ["rpm", "-qf", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{SIZE}\t%{SUMMARY}\n", *ch], 30, any_rc=True)))
    out = []
    for f, title in apps:
        if f in info:
            out.append(dict(info[f], title=title, backend="dnf"))
    return _dedupe(out)


def apps_pacman():
    apps = desktop_apps()
    owner = {}
    for ch in _chunks([f for f, _n in apps]):
        owner.update(parse_pacman_qo(_run(["pacman", "-Qo", *ch], 30, any_rc=True)))
    titles = {}
    for f, n in apps:
        if f in owner:
            titles.setdefault(owner[f], n)
    out = []
    for ch in _chunks(list(titles)):
        out += parse_pacman_qi(_run(["pacman", "-Qi", *ch], 30, any_rc=True))
    for p in out:
        p["title"] = titles.get(p["name"], p["name"])
    return out


# --- všechny ručně nainstalované balíčky
def list_apt():
    manual = set(_run(["apt-mark", "showmanual"]).split())
    out = []
    for ln in _run(["dpkg-query", "-W", "-f", "${Package}\t${Version}\t${Installed-Size}\t${binary:Summary}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) >= 3 and p[0] in manual:
            out.append(dict(name=p[0], version=p[1], size=_int(p[2]) * 1024,
                            summary=p[3] if len(p) > 3 else "", backend="apt"))
    return out


def list_dnf():
    user = set(_run(["dnf", "-C", "repoquery", "--userinstalled", "--qf", "%{name}\n"], 40).split())
    out = []
    for ln in _run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{SIZE}\t%{SUMMARY}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) >= 3 and user and p[0] in user and not p[0].startswith("gpg-pubkey"):
            out.append(dict(name=p[0], version=p[1], size=_int(p[2]), summary=p[3] if len(p) > 3 else "",
                            backend="dnf"))
    return out


def list_pacman():
    return parse_pacman_qi(_run(["pacman", "-Qei"]))


def list_flatpak():
    out = []
    for ln in _run(["flatpak", "list", "--app", "--columns=application,name,version,size"]).splitlines():
        p = ln.split("\t")
        if len(p) >= 2:
            out.append(dict(name=p[0], title=p[1], version=p[2] if len(p) > 2 else "",
                            size=_unit(p[3]) if len(p) > 3 else 0, summary="", backend="flatpak"))
    return out


def list_packages(all_manual=False):
    res = []
    fn = ({"apt": list_apt, "dnf": list_dnf, "pacman": list_pacman} if all_manual
          else {"apt": apps_apt, "dnf": apps_dnf, "pacman": apps_pacman})
    for b in backends():
        res += list_flatpak() if b == "flatpak" else fn[b]()
    return sorted(res, key=lambda x: -x["size"])


def uninstall_cmd(pkg):
    n = pkg["name"]
    if not NAME_RE.match(n):
        raise ValueError(_("Neplatný název balíčku."))
    return {"apt": ["pkexec", "apt-get", "remove", "-y", n],
            "dnf": ["pkexec", "dnf", "remove", "-y", n],
            "pacman": ["pkexec", "pacman", "-Rns", "--noconfirm", n],
            "flatpak": ["flatpak", "uninstall", "-y", "--noninteractive", n]}[pkg["backend"]]


def simulate_remove(pkg):
    """Seznam dalších balíčků, které se odstraní spolu s vybraným (jen apt)."""
    if pkg["backend"] != "apt" or not NAME_RE.match(pkg["name"]):
        return []
    out = _run(["apt-get", "-s", "remove", pkg["name"]], 60, any_rc=True)
    names = [ln.split()[1] for ln in out.splitlines() if ln.startswith("Remv ")]
    return [n for n in names if n != pkg["name"]]


def uninstall(pkg):
    """Vrací (ok, výstup)."""
    try:
        r = subprocess.run(uninstall_cmd(pkg), capture_output=True, text=True, timeout=900)
        return r.returncode == 0, (r.stdout + r.stderr)[-1500:]
    except Exception as e:
        return False, str(e)


if os.name == "nt":
    from .sysmgr_win import (backends, list_autostart, list_packages, set_autostart, simulate_remove, uninstall)  # noqa: E402,F401,F811
