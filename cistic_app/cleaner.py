"""Čistič: dočasné soubory, cache prohlížečů a aplikací, koš, logy. Bez závislosti na Qt.
Položky pro Linux jsou tady, položky pro Windows v cleaner_win.py."""
import glob
import os
import re
import shutil
import stat
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import store, winutil
from .cleaner_base import (DAY, G_APP, G_CUSTOM, G_DEV, G_GAMES, G_ROOT, G_SYS, G_WEB, GROUPS,  # noqa: F401
                           Analysis, Item, group_title)
from .i18n import tr as _
from .winutil import WIN

HOME = os.path.expanduser("~")
CACHE = os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache")
CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share")
UID = os.getuid() if not WIN else 0
def _items():
    L = []
    a = L.append
    a(Item("trash", G_SYS, _("Koš"), _("Smaže soubory v koši."),
           [(os.path.join(DATA, "Trash/files"), "contents"), (os.path.join(DATA, "Trash/info"), "contents"),
            (os.path.join(DATA, "Trash/expunged"), "contents")]))
    a(Item("tmp", G_SYS, _("Dočasné soubory (/tmp, /var/tmp)"),
           _("Jen vaše soubory starší než {d} dnů.").format(d=tmp_days()), [("/tmp", "tmp"), ("/var/tmp", "tmp")]))
    a(Item("thumbs", G_SYS, _("Miniatury obrázků"), _("Vytvoří se znovu při prohlížení složek."),
           [(os.path.join(CACHE, "thumbnails"), "contents"), (os.path.join(HOME, ".thumbnails"), "contents")]))
    a(Item("recent", G_SYS, _("Nedávné dokumenty"), _("Seznam naposledy otevřených souborů."),
           [(os.path.join(DATA, "recently-used.xbel"), "self")], default=False))
    a(Item("xlogs", G_SYS, _("Logy relace a pády aplikací"),
           _("~/.xsession-errors, staré logy Xorg, hlášení o pádech."),
           [(os.path.join(HOME, ".xsession-errors*"), "self"), (os.path.join(DATA, "xorg/*.log.old"), "self"),
            (os.path.join(DATA, "sddm/*.log"), "self"), (os.path.join(DATA, "kwin/*.log"), "self"),
            (os.path.join(DATA, "drkonqi/crashes"), "contents")]))
    a(Item("usercache", G_SYS, _("Celá uživatelská cache (~/.cache)"),
           _("Agresivní: smaže cache všech aplikací najednou. Aplikace ji obnoví, první start může být pomalejší."),
           [(CACHE, "contents")], default=False))

    for bid, name, cdir, cfg, procs in (
            ("chrome", "Google Chrome", "google-chrome", "google-chrome", ("chrome", "google-chrome")),
            ("chromium", "Chromium", "chromium", "chromium", ("chromium", "chromium-browser")),
            ("brave", "Brave", "BraveSoftware/Brave-Browser", "BraveSoftware/Brave-Browser", ("brave", "brave-browser")),
            ("edge", "Microsoft Edge", "microsoft-edge", "microsoft-edge", ("msedge", "microsoft-edge")),
            ("vivaldi", "Vivaldi", "vivaldi", "vivaldi", ("vivaldi-bin", "vivaldi")),
            ("opera", "Opera", "opera", "opera", ("opera",))):
        c, g = os.path.join(CACHE, cdir), os.path.join(CONFIG, cfg)
        tg = []
        for sub in ("Cache", "Code Cache", "GPUCache", "Service Worker/CacheStorage", "DawnCache"):
            tg.append((os.path.join(c, "*", sub), "contents"))
            tg.append((os.path.join(g, "*", sub), "contents"))
        tg += [(os.path.join(g, "ShaderCache"), "contents"), (os.path.join(g, "GrShaderCache"), "contents")]
        a(Item(bid + "_cache", G_WEB, _("{name} – cache").format(name=name),
               _("Dočasné stránky, obrázky a skripty."), tg, apps=procs))
        a(Item(bid + "_cookies", G_WEB, _("{name} – cookies").format(name=name), _("Odhlásí vás z webů."),
               [(os.path.join(g, "*", p), "self") for p in
                ("Cookies", "Cookies-journal", "Network/Cookies", "Network/Cookies-journal")],
               default=False, apps=procs))
        a(Item(bid + "_hist", G_WEB, _("{name} – historie").format(name=name), _("Navštívené stránky."),
               [(os.path.join(g, "*", p), "self") for p in ("History", "History-journal", "Top Sites", "Visited Links")],
               default=False, apps=procs))
    ff = ("firefox", "firefox-bin", "firefox-esr")
    a(Item("ff_cache", G_WEB, _("{name} – cache").format(name="Firefox"), _("Dočasné stránky a obrázky."),
           [(os.path.join(CACHE, "mozilla/firefox/*/cache2"), "contents"),
            (os.path.join(HOME, ".var/app/org.mozilla.firefox/cache/mozilla/firefox/*/cache2"), "contents"),
            (os.path.join(HOME, "snap/firefox/common/.cache/mozilla/firefox/*/cache2"), "contents"),
            (os.path.join(CACHE, "mozilla/firefox/*/startupCache"), "contents")], apps=ff))
    a(Item("ff_cookies", G_WEB, _("{name} – cookies").format(name="Firefox"), _("Odhlásí vás z webů."),
           [(os.path.join(HOME, ".mozilla/firefox/*/" + p), "self") for p in
            ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm")] +
           [(os.path.join(HOME, ".var/app/org.mozilla.firefox/.mozilla/firefox/*/cookies.sqlite*"), "self"),
            (os.path.join(HOME, "snap/firefox/common/.mozilla/firefox/*/cookies.sqlite*"), "self")],
           default=False, apps=ff))

    a(Item("pip", G_APP, _("pip cache"), _("Stažené Python balíčky."), [(os.path.join(CACHE, "pip"), "contents")]))
    a(Item("npm", G_APP, _("npm / yarn cache"), _("Stažené balíčky Node.js."),
           [(os.path.join(HOME, ".npm/_cacache"), "contents"), (os.path.join(CACHE, "yarn"), "contents")]))
    a(Item("mesa", G_APP, _("Shader cache (Mesa, NVIDIA, DXVK)"), _("Překompilují se při příštím spuštění her."),
           [(os.path.join(CACHE, "mesa_shader_cache"), "contents"), (os.path.join(CACHE, "nvidia"), "contents"),
            (os.path.join(CACHE, "radv_builtin_shaders*"), "self"), (os.path.join(CACHE, "dxvk*"), "contents")],
           default=False))
    a(Item("vscode", G_APP, _("Visual Studio Code – cache"), _("Cache editoru a rozšíření."),
           [(os.path.join(CONFIG, "Code/" + p), "contents") for p in
            ("Cache", "CachedData", "CachedExtensionVSIXs", "Code Cache", "GPUCache", "logs")], apps=("code",)))
    a(Item("discord", G_APP, _("Discord / Spotify / Slack – cache"), _("Cache chatu a přehrávače."),
           [(os.path.join(CONFIG, d + "/" + p), "contents") for d in ("discord", "Slack") for p in
            ("Cache", "Code Cache", "GPUCache")] + [(os.path.join(CACHE, "spotify"), "contents"),
                                                    (os.path.join(HOME, ".var/app/com.spotify.Client/cache"), "contents")],
           apps=("discord", "slack", "spotify")))
    a(Item("flatpak", G_APP, _("Flatpak – cache aplikací"), "~/.var/app/*/cache",
           [(os.path.join(HOME, ".var/app/*/cache"), "contents")], default=False))
    a(Item("pycache", G_APP, _("Python __pycache__ v domovské složce"),
           _("Přeložené .pyc soubory; vytvoří se znovu."),
           [(os.path.join(HOME, "**/__pycache__"), "self")], default=False, slow=True))

    # --- další systémové a prohlížečové položky
    a(Item("fontcache", G_SYS, _("Cache písem (fontconfig)"), _("Obnoví se při dalším spuštění aplikací."),
           [(os.path.join(CACHE, "fontconfig"), "contents")], default=False))
    a(Item("softcache", G_SYS, _("Cache správců softwaru"), _("GNOME Software, Discover a další."),
           [(os.path.join(CACHE, "gnome-software"), "contents"), (os.path.join(CACHE, "discover"), "contents"),
            (os.path.join(CACHE, "appstream"), "contents")]))
    a(Item("qtcache", G_SYS, _("Qt / QML cache"), _("Zkompilované shadery a QML; vytvoří se znovu."),
           [(os.path.join(CACHE, "qtshadercache*"), "contents"), (os.path.join(CACHE, "qmlcache"), "contents"),
            (os.path.join(CACHE, "QtProject"), "contents")]))
    crash = [(os.path.join(HOME, ".mozilla/firefox/Crash Reports"), "contents"),
             (os.path.join(HOME, ".mozilla/firefox/*/minidumps"), "contents"),
             (os.path.join(HOME, ".mozilla/firefox/*/saved-telemetry-pings"), "contents")]
    for cfgdir in ("google-chrome", "chromium", "BraveSoftware/Brave-Browser", "microsoft-edge", "vivaldi", "opera"):
        crash.append((os.path.join(CONFIG, cfgdir, "Crash Reports"), "contents"))
    a(Item("webcrash", G_WEB, _("Prohlížeče – hlášení o pádech a telemetrie"),
           _("Minidumpy a odeslané zprávy o pádech."), crash))

    # --- další aplikace
    a(Item("thunderbird", G_APP, _("Thunderbird – cache"), _("Dočasné soubory pošty; zprávy zůstanou."),
           [(os.path.join(CACHE, "thunderbird"), "contents"), (os.path.join(HOME, ".thunderbird/*/cache2"), "contents")],
           apps=("thunderbird", "thunderbird-bin")))
    a(Item("media", G_APP, _("Přehrávače – cache (VLC, mpv, Kodi)"), _("Dočasné soubory přehrávačů."),
           [(os.path.join(CACHE, "vlc"), "contents"), (os.path.join(CACHE, "mpv"), "contents"),
            (os.path.join(HOME, ".kodi/temp"), "contents")], apps=("vlc", "mpv", "kodi")))
    a(Item("zoom", G_APP, _("Zoom / Teams – logy a cache"), _("Dočasná data konferenčních aplikací."),
           [(os.path.join(HOME, ".zoom/logs"), "contents")] +
           [(os.path.join(CONFIG, "Microsoft/Microsoft Teams", x), "contents") for x in ("Cache", "Code Cache", "GPUCache")],
           apps=("zoom", "teams", "teams-for-linux")))
    a(Item("lobackup", G_APP, _("LibreOffice – záložní soubory"),
           _("Automatické zálohy rozpracovaných dokumentů. Smažte jen když máte vše uložené."),
           [(os.path.join(CONFIG, "libreoffice/*/user/backup"), "contents")], default=False,
           apps=("soffice.bin", "soffice")))

    # --- vývoj
    a(Item("pytools", G_DEV, _("Python nástroje – cache (poetry, uv, pre-commit)"), _("Stažené balíčky a prostředí hooků."),
           [(os.path.join(CACHE, "pypoetry"), "contents"), (os.path.join(CACHE, "uv"), "contents"),
            (os.path.join(CACHE, "pre-commit"), "contents"), (os.path.join(CACHE, "node-gyp"), "contents")]))
    a(Item("gobuild", G_DEV, _("Go – build cache"), _("Překlad se při příštím buildu zopakuje."),
           [(os.path.join(CACHE, "go-build"), "contents")]))
    a(Item("gomod", G_DEV, _("Go – stažené moduly"), _("Budou se stahovat znovu."),
           [(os.path.join(HOME, "go/pkg/mod/cache"), "contents")], default=False))
    a(Item("cargo", G_DEV, _("Rust (cargo) – registry cache"), _("Stažené crates; stáhnou se znovu."),
           [(os.path.join(HOME, ".cargo/registry/cache"), "contents"), (os.path.join(HOME, ".cargo/registry/src"), "contents")],
           default=False))
    a(Item("gradle", G_DEV, _("Gradle – cache"), _("Závislosti projektů; první build bude pomalejší."),
           [(os.path.join(HOME, ".gradle/caches"), "contents")], default=False))
    a(Item("maven", G_DEV, _("Maven – lokální repozitář"), _("Stažené knihovny; první build bude pomalejší."),
           [(os.path.join(HOME, ".m2/repository"), "contents")], default=False))
    a(Item("jetbrains", G_DEV, _("JetBrains IDE – cache a indexy"), _("IDE bude po startu znovu indexovat projekty."),
           [(os.path.join(CACHE, "JetBrains"), "contents")], default=False,
           apps=("idea", "pycharm", "clion", "webstorm", "goland", "rider", "phpstorm", "studio")))
    a(Item("conda", G_DEV, _("Conda – stažené balíčky"), _("Cache balíčků conda."),
           [(os.path.join(HOME, ".conda/pkgs"), "contents"), (os.path.join(HOME, "miniconda3/pkgs"), "contents"),
            (os.path.join(HOME, "anaconda3/pkgs"), "contents"), (os.path.join(HOME, "miniforge3/pkgs"), "contents")],
           default=False))

    # --- hry a multimédia
    a(Item("steamlogs", G_GAMES, _("Steam – logy a webová cache"), _("Nepoškodí hry ani uložené pozice."),
           [(os.path.join(HOME, ".steam/steam/logs"), "contents"), (os.path.join(HOME, ".local/share/Steam/logs"), "contents"),
            (os.path.join(HOME, ".local/share/Steam/config/htmlcache"), "contents")], apps=("steam",)))
    a(Item("steamshader", G_GAMES, _("Steam – shader cache her"), _("Hry ji znovu vytvoří, první spuštění bude pomalejší."),
           [(os.path.join(HOME, ".steam/steam/steamapps/shadercache"), "contents"),
            (os.path.join(HOME, ".local/share/Steam/steamapps/shadercache"), "contents")], default=False,
           apps=("steam",)))
    a(Item("wine", G_GAMES, _("Wine – stažené instalátory"), _("Cache wine a winetricks."),
           [(os.path.join(CACHE, "wine"), "contents"), (os.path.join(CACHE, "winetricks"), "contents")], default=False))
    a(Item("lutris", G_GAMES, _("Lutris – cache"), _("Stažené instalační soubory a obrázky."),
           [(os.path.join(CACHE, "lutris"), "contents")], default=False, apps=("lutris",)))

    # vlastní pravidla uživatele
    for n, rule in enumerate(store.get("custom_rules") or []):
        path = os.path.abspath(os.path.expanduser(str(rule.get("path", ""))))
        days = int(rule.get("days", 0) or 0)
        if not path.startswith(HOME + os.sep):
            continue
        desc = _("Obsah složky {p}").format(p=path)
        if days:
            desc += " " + _("(jen starší než {d} dnů)").format(d=days)
        a(Item(f"custom{n}", G_CUSTOM, _("Vlastní: {p}").format(p=path), desc,
               [(path, "contents")], default=False, min_age_days=days))

    R = G_ROOT
    a(Item("apt", R, _("APT – stažené balíčky"), "/var/cache/apt/archives",
           root_cmd="apt-get clean", root_globs=["/var/cache/apt/archives/*.deb", "/var/cache/apt/archives/partial/*"]))
    a(Item("dnf", R, _("DNF – cache balíčků"), "/var/cache/dnf",
           root_cmd="dnf clean all", root_globs=["/var/cache/dnf", "/var/cache/libdnf5"]))
    a(Item("pacman", R, _("Pacman – cache balíčků"), "/var/cache/pacman/pkg",
           root_cmd="pacman -Scc --noconfirm", root_globs=["/var/cache/pacman/pkg"], default=False))
    a(Item("journal", R, _("Systémový žurnál (ponechat 7 dní)"), "journalctl --vacuum-time=7d",
           root_cmd="journalctl --vacuum-time=7d", root_globs=["/var/log/journal"]))
    a(Item("oldlogs", R, _("Rotované logy (*.gz, *.1, *.old)"), "/var/log",
           root_cmd="find /var/log -type f ( -name '*.gz' -o -name '*.xz' -o -name '*.[0-9]' -o -name '*.old' ) -delete",
           root_globs=["/var/log/*.gz", "/var/log/*.xz", "/var/log/*.[0-9]", "/var/log/*.old",
                       "/var/log/*/*.gz", "/var/log/*/*.[0-9]", "/var/log/*/*.old"]))
    a(Item("crash", R, _("Hlášení o pádech"), "/var/crash",
           root_cmd="find /var/crash -mindepth 1 -delete", root_globs=["/var/crash/*"]))
    a(Item("coredump", R, _("Výpisy pádů (coredump)"), "/var/lib/systemd/coredump",
           root_cmd="find /var/lib/systemd/coredump -mindepth 1 -delete", root_globs=["/var/lib/systemd/coredump/*"]))
    a(Item("packagekit", R, _("PackageKit – cache"), "/var/cache/PackageKit",
           root_cmd="find /var/cache/PackageKit -mindepth 1 -delete", root_globs=["/var/cache/PackageKit"]))
    a(Item("zypper", R, _("Zypper – cache balíčků"), "/var/cache/zypp/packages",
           root_cmd="zypper clean --all", root_globs=["/var/cache/zypp/packages"]))
    return L


def items():
    if WIN:
        from . import cleaner_win
        return cleaner_win.items(tmp_days())
    return _items()


def safe_items(all_items=None):
    """Položky pro jednoduchý režim a plánované čištění: výchozí, bez hesla a bez vlastních pravidel."""
    return [i for i in (all_items or items()) if i.default and not i.root_cmd and i.group != G_CUSTOM]


def running_processes():
    if WIN:
        return winutil.processes()
    names = set()
    for p in glob.glob("/proc/[0-9]*/comm"):
        try:
            with open(p) as f:
                names.add(f.read().strip())
        except OSError:
            pass
    return names


def size_of(path):
    """(velikost, počet souborů); nesleduje symlinky."""
    try:
        st = os.lstat(path)
    except OSError:
        return 0, 0
    if not os.path.isdir(path) or winutil.is_link(path):
        return st.st_size, 1
    total = cnt = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if WIN and e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                            cnt += 1
                    except OSError:
                        pass
        except OSError:
            pass
    return total, cnt


def _allowed(path, admin=False):
    """Pojistka: maže se jen uvnitř povolených složek (po rozbalení odkazů), nikdy samotná složka."""
    if WIN:
        from . import cleaner_win
        p = winutil.norm(os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)))
        for r in cleaner_win.real_roots(admin):
            if p.startswith(r + os.sep) or (admin and p == r and p.endswith(".dmp")):
                return True
        return False
    p = os.path.realpath(os.path.dirname(path)) if os.path.islink(path) else os.path.realpath(path)
    return any(p == r or p.startswith(r + os.sep) for r in (os.path.realpath(HOME), "/tmp", "/var/tmp"))


def tmp_days():
    try:
        return max(1, int(store.get("tmp_days") or 2))
    except (TypeError, ValueError):
        return 2


def _tmp_children(base):
    cutoff = time.time() - tmp_days() * DAY
    out = []
    try:
        with os.scandir(base) as it:
            for e in it:
                if e.name.startswith("."):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                    if st.st_uid == UID and st.st_mtime < cutoff and (
                            e.is_dir(follow_symlinks=False) or e.is_file(follow_symlinks=False)):
                        out.append(e.path)
                except OSError:
                    pass
    except OSError:
        pass
    return out


def resolve(item, admin=False, days=None):
    out = []
    cutoff = time.time() - item.min_age_days * DAY if item.min_age_days else None
    for pat, mode in item.targets:
        if mode == "tmp" and WIN:
            from . import cleaner_win
            out += [(p, "tmp") for p in cleaner_win.tmp_children(pat, days or tmp_days())]
            continue
        if mode == "tmp":
            out += [(p, "self") for p in _tmp_children(pat)]
            continue
        for m in glob.glob(pat, recursive="**" in pat):
            if WIN and "**" in pat and any(x in winutil.norm(m)[len(HOME):].split(os.sep) for x in
                                           ("appdata", "node_modules", ".git", "venv", ".venv")):
                continue
            if "**" in pat and ("/." in m[len(HOME):] or "/node_modules/" in m or "/.git/" in m or "/venv" in m):
                continue
            if mode == "contents":
                if os.path.isdir(m) and not winutil.is_link(m):
                    try:
                        for n in os.listdir(m):
                            cp = os.path.join(m, n)
                            if cutoff is not None:
                                try:
                                    if os.lstat(cp).st_mtime >= cutoff:
                                        continue
                                except OSError:
                                    continue
                            out.append((cp, "self"))
                    except OSError:
                        pass
            else:
                out.append((m, "self"))
    excl = [os.path.normcase(os.path.realpath(os.path.expanduser(x))) for x in (store.get("exclude_paths") or [])]
    if excl:
        def blocked(p):
            rp = os.path.normcase(os.path.realpath(p))
            return any(rp == e or rp.startswith(e + os.sep) or e.startswith(rp + os.sep) for e in excl)
        out = [(p, m) for p, m in out if not blocked(p)]
    return [(p, m) for p, m in out if _allowed(p, admin)]


def analyze_item(item, running=None):
    an = Analysis()
    if item.special == "recyclebin":
        an.size, an.files = winutil.recycle_bin_info()
        return an
    if WIN and item.root_cmd:
        from . import cleaner_win
        for p, _m in resolve(item, admin=True):
            s, c = size_of(p)
            an.size += s
            an.files += c
        an.unknown = not an.size and cleaner_win.unreadable(item)
        return an
    if item.root_cmd:
        for pat in item.root_globs:
            for m in glob.glob(pat):
                s, c = size_of(m)
                an.size += s
                an.files += c
        if item.id == "journal" and not an.size:
            try:
                r = subprocess.run(["journalctl", "--disk-usage"], capture_output=True, text=True, timeout=10)
                mt = re.search(r"([\d.,]+)\s*([KMGT])", r.stdout)
                if mt:
                    an.size = int(float(mt.group(1).replace(",", ".")) * 1024 ** ("KMGT".index(mt.group(2)) + 1))
            except Exception:
                pass
        return an
    running = running if running is not None else running_processes()
    busy = [x for x in item.apps if x in running]
    if busy:
        an.blocked = busy[0]
    an.roots = resolve(item)
    for p, _m in an.roots:
        s, c = size_of(p)
        an.size += s
        an.files += c
    return an


def analyze(selected, progress=None, cancelled=lambda: False, include_slow=(), workers=6):
    """Analyzuje položky paralelně. Pomalé položky (slow) jen pokud jsou v include_slow."""
    running = running_processes()
    todo = [it for it in selected if not it.slow or it.id in include_slow]
    res = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(analyze_item, it, running): it for it in todo}
        for n, f in enumerate(as_completed(futs), 1):
            it = futs[f]
            try:
                res[it.id] = f.result()
            except Exception:
                res[it.id] = Analysis()
            if progress:
                progress(it.title, n, len(todo))
            if cancelled():
                for x in futs:
                    x.cancel()
                break
    return res


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


class Errors(list):
    """Chyby při čištění; skipped = soubory přeskočené proto, že je používá jiný program."""
    skipped = 0


def remove_tree(path, errs=None):
    """Windows: smaže soubor nebo složku po jednom souboru, používané soubory přeskočí, odkazy nenásleduje.
    Vrací (uvolněno_B, smazáno)."""
    errs = Errors() if errs is None else errs
    freed = removed = 0

    def fail(p, e):
        if getattr(e, "winerror", None) in winutil.LOCKED + (5, 145):
            errs.skipped += getattr(e, "winerror", None) != 145       # 145 = složka není prázdná
        else:
            errs.append(f"{p}: {e.strerror or e}")

    def rm(p, fn):
        try:
            fn(p)
        except PermissionError as e:
            if getattr(e, "winerror", None) != 5:
                raise
            os.chmod(p, stat.S_IWRITE)                                # soubor jen pro čtení
            fn(p)

    try:
        st = os.lstat(path)
        if not os.path.isdir(path) or winutil.is_link(path):
            rm(path, os.remove)
            return (0 if winutil.is_link(path) else st.st_size), 1
        with os.scandir(path) as it:
            children = [e.path for e in it]
        for c in children:
            f, n = remove_tree(c, errs)
            freed += f
            removed += n
        rm(path, os.rmdir)
    except FileNotFoundError:
        pass
    except OSError as e:
        fail(path, e)
    return freed, removed


def remove_tmp(path, errs):
    """Windows: smaže položku z dočasné složky jen tehdy, když v ní žádný program nemá otevřený soubor
    (takovou složku nejde přejmenovat) – aby běžící instalátor nepřišel o část svých souborů."""
    if not os.path.lexists(path):
        return 0, 0
    mine = path + ".cistic-tmp"
    try:
        os.rename(path, mine)
    except OSError:
        errs.skipped += 1
        return 0, 0
    return remove_tree(mine, errs)


def _clean_win(selected, analyses, progress=None):
    from . import cleaner_win
    freed = removed = 0
    errs, admin = Errors(), []
    for i, it in enumerate(selected):
        if progress:
            progress(it.title, i, len(selected))
        an = analyses.get(it.id)
        if it.root_cmd:
            admin.append(it)
        elif not an or an.blocked:
            continue
        elif it.special == "recyclebin":
            if an.files:
                try:
                    size, cnt = winutil.recycle_bin_info()
                    winutil.empty_recycle_bin()
                    freed += size
                    removed += cnt
                except OSError as e:
                    errs.append(f"{it.title}: {e.strerror or e}")
        else:
            for p, mode in an.roots:
                if not _allowed(p):
                    continue
                f, n = (remove_tmp if mode == "tmp" else remove_tree)(p, errs)
                freed += f
                removed += n
    if admin:
        if progress:
            progress(_("Čekám na potvrzení správce…"), 0, 0)
        try:
            freed += cleaner_win.clean_admin(admin, tmp_days())
        except winutil.ElevationCancelled:
            errs.append(_("Ověření správce zrušeno nebo selhalo."))
        except OSError as e:
            errs.append(str(e))
    return freed, removed, errs


def has_pkexec():
    return shutil.which("pkexec") is not None


def clean(selected, analyses, progress=None):
    """Vrací (uvolněno_B, počet_smazaných, chyby)."""
    if WIN:
        return _clean_win(selected, analyses, progress)
    freed = removed = 0
    errs = []
    root_items = []
    for i, it in enumerate(selected):
        if progress:
            progress(it.title, i, len(selected))
        if it.root_cmd:
            root_items.append(it)
            continue
        an = analyses.get(it.id)
        if not an or an.blocked:
            continue
        for p, _m in an.roots:
            if not _allowed(p):
                continue
            s, c = size_of(p)
            try:
                _remove(p)
                freed += s
                removed += c
            except FileNotFoundError:
                pass
            except OSError as e:
                errs.append(f"{p}: {e.strerror or e}")
    if root_items:
        if not has_pkexec():
            errs.append(_("Chybí pkexec (polkit)."))
            return freed, removed, errs
        before = sum(analyses[i.id].size for i in root_items if i.id in analyses)
        script = "; ".join(i.root_cmd for i in root_items)
        try:
            r = subprocess.run(["pkexec", "sh", "-c", script], capture_output=True, text=True, timeout=600)
            if r.returncode in (126, 127):
                errs.append(_("Ověření správce zrušeno nebo selhalo."))
            else:
                freed += before
                removed += sum(analyses[i.id].files for i in root_items if i.id in analyses)
        except Exception as e:
            errs.append(f"pkexec: {e}")
    return freed, removed, errs
