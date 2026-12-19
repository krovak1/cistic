"""Položky úklidu pro Windows. Bez závislosti na Qt."""
import glob
import os
import subprocess
import time
from functools import lru_cache

from . import store, winutil
from .cleaner_base import (DAY, G_APP, G_CUSTOM, G_DEV, G_GAMES, G_ROOT, G_SYS, G_WEB, Item)
from .i18n import tr as _

env = os.environ.get
HOME = os.path.expanduser("~")
LOCAL = env("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local")
ROAMING = env("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
WINDIR = env("SystemRoot") or "C:\\Windows"
PROGDATA = env("ProgramData") or "C:\\ProgramData"
SYSDRIVE = os.path.splitdrive(WINDIR)[0] + os.sep


def temp_dir():
    """Dočasná složka uživatele; neobvyklé nastavení TEMP (např. C:\\) se ignoruje."""
    default = os.path.join(LOCAL, "Temp")
    t = os.path.realpath(env("TEMP") or env("TMP") or default)
    parts = [x.lower() for x in t.replace("/", "\\").split("\\") if x]
    if parts and (parts[-1] in ("temp", "tmp") or (parts[-1].isdigit() and len(parts) > 1 and parts[-2] == "temp")):
        if winutil.norm(t) != winutil.norm(os.path.join(WINDIR, "Temp")):
            return t
    return default


def steam_dir():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0])
    except (ImportError, OSError):
        return None
    # jen opravdová instalace Steamu
    return p if os.path.isfile(os.path.join(p, "steam.exe")) else None


def allowed_roots():
    """Jen uvnitř těchto složek smí čistič mazat bez práv správce."""
    out = [HOME, LOCAL, ROAMING, temp_dir()]
    s = steam_dir()
    if s:
        out += [os.path.join(s, "logs"), os.path.join(s, "steamapps", "shadercache")]
    return out


def _j(base, *pats):
    """Základ cesty se escapuje (jméno uživatele může obsahovat [ ]), zbytek je maska."""
    return os.path.join(glob.escape(base), *(p.replace("/", os.sep) for p in pats))


def _c(base, *pats):
    return [(_j(base, p), "contents") for p in pats]


def _s(base, *pats):
    return [(_j(base, p), "self") for p in pats]


WEB_CACHE = ("Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache",
             "Service Worker/CacheStorage", "Service Worker/ScriptCache")
APP_CACHE = ("Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache")


def browsers():
    return (
        ("chrome", "Google Chrome", os.path.join(LOCAL, "Google", "Chrome", "User Data"), ("chrome.exe",)),
        ("chromium", "Chromium", os.path.join(LOCAL, "Chromium", "User Data"), ("chrome.exe", "chromium.exe")),
        ("brave", "Brave", os.path.join(LOCAL, "BraveSoftware", "Brave-Browser", "User Data"), ("brave.exe",)),
        ("edge", "Microsoft Edge", os.path.join(LOCAL, "Microsoft", "Edge", "User Data"), ("msedge.exe",)),
        ("vivaldi", "Vivaldi", os.path.join(LOCAL, "Vivaldi", "User Data"), ("vivaldi.exe",)),
        ("opera", "Opera", os.path.join(ROAMING, "Opera Software"), ("opera.exe",)),
    )


def items(tmp_days):
    L = []
    a = L.append
    a(Item("trash", G_SYS, _("Koš"), _("Vysype koš na všech discích."), special="recyclebin"))
    a(Item("tmp", G_SYS, _("Dočasné soubory"),
           _("Složka {p}, jen soubory starší než {d} dnů.").format(p=temp_dir(), d=tmp_days), [(temp_dir(), "tmp")]))
    exp = os.path.join(LOCAL, "Microsoft", "Windows", "Explorer")
    a(Item("thumbs", G_SYS, _("Miniatury obrázků"),
           _("Vytvoří se znovu při prohlížení složek. Část může používat Průzkumník, ta se přeskočí."),
           _s(exp, "thumbcache_*.db", "iconcache_*.db")))
    a(Item("recent", G_SYS, _("Nedávné dokumenty"), _("Seznam naposledy otevřených souborů."),
           _s(os.path.join(ROAMING, "Microsoft", "Windows", "Recent"), "*.lnk"), default=False))
    a(Item("inetcache", G_SYS, _("Cache systémového internetu"), _("Dočasné stránky Internet Exploreru a systémových oken."),
           _c(os.path.join(LOCAL, "Microsoft", "Windows", "INetCache"), "IE", "Low/IE")))
    a(Item("xlogs", G_SYS, _("Hlášení o pádech aplikací"), _("Výpisy paměti a hlášení chyb vašich programů."),
           _c(LOCAL, "CrashDumps", "Microsoft/Windows/WER/ReportArchive", "Microsoft/Windows/WER/ReportQueue")))

    for bid, name, base, procs in browsers():
        # Opera má profil přímo ve složce, ostatní v podsložkách Default, Profile 1…
        subs = ("*", "*/*") if bid == "opera" else ("*",)
        tg = []
        for s in subs:
            tg += _c(base, *(f"{s}/{c}" for c in WEB_CACHE))
        if bid == "opera":
            loc = os.path.join(LOCAL, "Opera Software")
            tg += _c(loc, "*/Cache", "*/Code Cache", "*/*/Cache", "*/*/Code Cache")
        tg += _c(base, "ShaderCache", "GrShaderCache", "GraphiteDawnCache")
        a(Item(bid + "_cache", G_WEB, _("{name} – cache").format(name=name), _("Dočasné stránky, obrázky a skripty."),
               tg, apps=procs))
        a(Item(bid + "_cookies", G_WEB, _("{name} – cookies").format(name=name), _("Odhlásí vás z webů."),
               _s(base, *(f"{s}/{c}" for s in subs for c in
                          ("Cookies", "Cookies-journal", "Network/Cookies", "Network/Cookies-journal"))),
               default=False, apps=procs))
        a(Item(bid + "_hist", G_WEB, _("{name} – historie").format(name=name), _("Navštívené stránky."),
               _s(base, *(f"{s}/{c}" for s in subs for c in ("History", "History-journal", "Top Sites", "Visited Links"))),
               default=False, apps=procs))
    ffl = os.path.join(LOCAL, "Mozilla", "Firefox", "Profiles")
    ffr = os.path.join(ROAMING, "Mozilla", "Firefox")
    store_ff = "Packages/Mozilla.Firefox_*/LocalCache"
    a(Item("ff_cache", G_WEB, _("{name} – cache").format(name="Firefox"), _("Dočasné stránky a obrázky."),
           _c(ffl, "*/cache2", "*/startupCache") +
           _c(LOCAL, store_ff + "/Local/Mozilla/Firefox/Profiles/*/cache2"), apps=("firefox.exe",)))
    a(Item("ff_cookies", G_WEB, _("{name} – cookies").format(name="Firefox"), _("Odhlásí vás z webů."),
           _s(ffr, "Profiles/*/cookies.sqlite*") +
           _s(LOCAL, store_ff + "/Roaming/Mozilla/Firefox/Profiles/*/cookies.sqlite*"),
           default=False, apps=("firefox.exe",)))
    crash = _c(ffr, "Crash Reports", "Profiles/*/minidumps", "Profiles/*/saved-telemetry-pings")
    for bid, _n, base, _p in browsers():
        crash += _c(base, "Crashpad/reports" if bid != "opera" else "*/Crash Reports/reports")
    a(Item("webcrash", G_WEB, _("Prohlížeče – hlášení o pádech a telemetrie"),
           _("Minidumpy a odeslané zprávy o pádech."), crash))

    # --- aplikace
    a(Item("pip", G_APP, _("pip cache"), _("Stažené Python balíčky."), _c(LOCAL, "pip/cache")))
    a(Item("npm", G_APP, _("npm / yarn cache"), _("Stažené balíčky Node.js."),
           _c(LOCAL, "npm-cache/_cacache", "Yarn/Cache") + _c(ROAMING, "npm-cache/_cacache")))
    a(Item("mesa", G_APP, _("Shader cache (DirectX, NVIDIA, AMD)"), _("Překompilují se při příštím spuštění her."),
           _c(LOCAL, "D3DSCache", "NVIDIA/DXCache", "NVIDIA/GLCache", "AMD/DxCache", "AMD/DxcCache", "AMD/VkCache",
              "AMD/GLCache"), default=False))
    a(Item("vscode", G_APP, _("Visual Studio Code – cache"), _("Cache editoru a rozšíření."),
           _c(os.path.join(ROAMING, "Code"), *APP_CACHE, "CachedData", "CachedExtensionVSIXs", "logs"),
           apps=("code.exe",)))
    a(Item("discord", G_APP, _("Discord – cache"), _("Dočasné obrázky a data chatu."),
           _c(os.path.join(ROAMING, "discord"), *APP_CACHE), apps=("discord.exe",)))
    a(Item("slack", G_APP, _("Slack – cache"), _("Dočasné obrázky a data chatu."),
           _c(os.path.join(ROAMING, "Slack"), *APP_CACHE), apps=("slack.exe",)))
    a(Item("spotify", G_APP, _("Spotify – cache"), _("Dočasná hudba a obrázky; skladby stažené offline zůstanou."),
           _c(LOCAL, "Spotify/Data", "Spotify/Browser/Cache",
              "Packages/SpotifyAB.SpotifyMusic_*/LocalCache/Spotify/Data"), apps=("spotify.exe",)))
    a(Item("teams", G_APP, _("Microsoft Teams – cache"), _("Dočasná data; zprávy a soubory zůstanou."),
           _c(os.path.join(ROAMING, "Microsoft", "Teams"), *APP_CACHE, "tmp") +
           _c(LOCAL, *("Packages/MSTeams_8wekyb3d8bbwe/LocalCache/Microsoft/MSTeams/EBWebView/*/" + x for x in APP_CACHE)),
           apps=("ms-teams.exe", "teams.exe")))
    a(Item("zoom", G_APP, _("Zoom – logy"), _("Dočasná data konferenčních aplikací."),
           _c(os.path.join(ROAMING, "Zoom"), "logs"), apps=("zoom.exe",)))
    a(Item("thunderbird", G_APP, _("Thunderbird – cache"), _("Dočasné soubory pošty; zprávy zůstanou."),
           _c(LOCAL, "Thunderbird/Profiles/*/cache2", "Thunderbird/Profiles/*/startupCache"), apps=("thunderbird.exe",)))
    a(Item("media", G_APP, _("Přehrávače – cache (VLC, Kodi)"), _("Dočasné soubory přehrávačů."),
           _c(ROAMING, "vlc/art", "Kodi/temp", "Kodi/cache"), apps=("vlc.exe", "kodi.exe")))
    a(Item("lobackup", G_APP, _("LibreOffice – záložní soubory"),
           _("Automatické zálohy rozpracovaných dokumentů. Smažte jen když máte vše uložené."),
           _c(ROAMING, "LibreOffice/*/user/backup"), default=False, apps=("soffice.bin", "soffice.exe")))
    a(Item("pycache", G_APP, _("Python __pycache__ v domovské složce"), _("Přeložené .pyc soubory; vytvoří se znovu."),
           _s(HOME, "**/__pycache__"), default=False, slow=True))

    # --- vývoj
    a(Item("pytools", G_DEV, _("Python nástroje – cache (poetry, uv, pre-commit)"),
           _("Stažené balíčky a prostředí hooků."),
           _c(LOCAL, "pypoetry/Cache/cache", "pypoetry/Cache/artifacts", "uv/cache", "node-gyp/Cache") +
           _c(HOME, ".cache/pre-commit")))
    a(Item("gobuild", G_DEV, _("Go – build cache"), _("Překlad se při příštím buildu zopakuje."), _c(LOCAL, "go-build")))
    a(Item("gomod", G_DEV, _("Go – stažené moduly"), _("Budou se stahovat znovu."), _c(HOME, "go/pkg/mod/cache"),
           default=False))
    a(Item("cargo", G_DEV, _("Rust (cargo) – registry cache"), _("Stažené crates; stáhnou se znovu."),
           _c(HOME, ".cargo/registry/cache", ".cargo/registry/src"), default=False))
    a(Item("nuget", G_DEV, _("NuGet – stažené balíčky"), _("Budou se stahovat znovu."),
           _c(HOME, ".nuget/packages") + _c(LOCAL, "NuGet/v3-cache", "NuGet/Cache"), default=False,
           apps=("devenv.exe", "msbuild.exe")))
    a(Item("gradle", G_DEV, _("Gradle – cache"), _("Závislosti projektů; první build bude pomalejší."),
           _c(HOME, ".gradle/caches"), default=False))
    a(Item("maven", G_DEV, _("Maven – lokální repozitář"), _("Stažené knihovny; první build bude pomalejší."),
           _c(HOME, ".m2/repository"), default=False))
    a(Item("jetbrains", G_DEV, _("JetBrains IDE – cache a indexy"), _("IDE bude po startu znovu indexovat projekty."),
           _c(LOCAL, "JetBrains/*20[0-9][0-9].[0-9]/caches", "JetBrains/*20[0-9][0-9].[0-9]/index",
              "JetBrains/*20[0-9][0-9].[0-9]/log"), default=False,
           apps=("idea64.exe", "pycharm64.exe", "clion64.exe", "webstorm64.exe", "goland64.exe", "rider64.exe",
                 "phpstorm64.exe", "datagrip64.exe", "rustrover64.exe")))
    a(Item("conda", G_DEV, _("Conda – stažené balíčky"), _("Cache balíčků conda."),
           _c(HOME, ".conda/pkgs", "miniconda3/pkgs", "anaconda3/pkgs", "miniforge3/pkgs") +
           _c(LOCAL, "miniconda3/pkgs", "anaconda3/pkgs", "miniforge3/pkgs"), default=False))

    # --- hry
    steam = steam_dir()
    tg = _c(LOCAL, "Steam/htmlcache")
    a(Item("steamlogs", G_GAMES, _("Steam – logy a webová cache"), _("Nepoškodí hry ani uložené pozice."),
           tg + (_c(steam, "logs") if steam else []), apps=("steam.exe",)))
    a(Item("steamshader", G_GAMES, _("Steam – shader cache her"), _("Hry ji znovu vytvoří, první spuštění bude pomalejší."),
           _c(steam, "steamapps/shadercache") if steam else [], default=False, apps=("steam.exe",)))
    a(Item("epic", G_GAMES, _("Epic Games – logy a webová cache"), _("Nepoškodí hry ani uložené pozice."),
           _c(LOCAL, "EpicGamesLauncher/Saved/webcache*", "EpicGamesLauncher/Saved/Logs"),
           apps=("epicgameslauncher.exe",)))

    # --- vlastní pravidla
    for n, rule in enumerate(store.get("custom_rules") or []):
        path = os.path.abspath(os.path.expanduser(str(rule.get("path", ""))))
        days = int(rule.get("days", 0) or 0)
        if not winutil.norm(path).startswith(winutil.norm(HOME) + os.sep):
            continue
        desc = _("Obsah složky {p}").format(p=path)
        if days:
            desc += " " + _("(jen starší než {d} dnů)").format(d=days)
        a(Item(f"custom{n}", G_CUSTOM, _("Vlastní: {p}").format(p=path), desc, [(glob.escape(path), "contents")],
               default=False, min_age_days=days))
    return L + admin_items(tmp_days)


# ---------- položky vyžadující správce ----------
def admin_items(tmp_days):
    """Maže je samostatný proces spuštěný přes UAC. Přijímá jen ID z tohoto seznamu, nikdy cesty."""
    L = []

    def a(iid, title, desc, targets=(), default=True, tool=()):
        L.append(Item(iid, G_ROOT, title, desc, list(targets), default=default, root_cmd="uac", tool=tuple(tool)))

    a("a_wintemp", _("Dočasné soubory Windows"), os.path.join(WINDIR, "Temp"), [(os.path.join(WINDIR, "Temp"), "tmp")])
    a("a_update", _("Windows Update – stažené instalační soubory"),
      _("Už nainstalované aktualizace zůstanou. Služba se na chvíli zastaví a znovu spustí."),
      _c(WINDIR, "SoftwareDistribution/Download"))
    a("a_dumps", _("Výpisy paměti po modré obrazovce"), _("Potřebné jen při hledání příčiny pádů systému."),
      _s(WINDIR, "MEMORY.DMP") + _c(WINDIR, "Minidump") + _s(WINDIR, "LiveKernelReports/*.dmp", "LiveKernelReports/*/*.dmp"))
    a("a_wer", _("Systémová hlášení chyb"), os.path.join(PROGDATA, "Microsoft", "Windows", "WER"),
      _c(PROGDATA, "Microsoft/Windows/WER/ReportArchive", "Microsoft/Windows/WER/ReportQueue", "Microsoft/Windows/WER/Temp"))
    a("a_cbs", _("Staré logy instalace součástí (CBS)"), os.path.join(WINDIR, "Logs", "CBS"),
      _s(WINDIR, "Logs/CBS/CbsPersist_*.log", "Logs/CBS/CbsPersist_*.cab"))
    a("a_drivers", _("Rozbalené instalátory ovladačů grafiky"),
      _("Složky {p} – zbytky po instalaci ovladačů.").format(p=f"{SYSDRIVE}NVIDIA, {SYSDRIVE}AMD"),
      _c(SYSDRIVE, "NVIDIA/DisplayDriver", "AMD"), default=False)
    a("a_winsxs", _("Úložiště součástí Windows (DISM)"),
      _("Odstraní nahrazené verze systémových součástí. Může trvat i desítky minut."), default=False,
      tool=("dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"))
    return L


def admin_roots():
    return [os.path.join(WINDIR, "Temp"), os.path.join(WINDIR, "SoftwareDistribution", "Download"),
            os.path.join(WINDIR, "Minidump"), os.path.join(WINDIR, "LiveKernelReports"),
            os.path.join(WINDIR, "Logs", "CBS"), os.path.join(PROGDATA, "Microsoft", "Windows", "WER"),
            os.path.join(SYSDRIVE, "NVIDIA", "DisplayDriver"), os.path.join(SYSDRIVE, "AMD"),
            os.path.join(WINDIR, "MEMORY.DMP")]


@lru_cache(maxsize=2)
def real_roots(admin):
    return [winutil.norm(os.path.realpath(x)) for x in (admin_roots() if admin else allowed_roots())]


# Návratový kód pomocného procesu: OK + uvolněné KiB (do 32bitového čísla se vejde 256 GB).
OK = 0x10000000


def encode_result(freed):
    return OK + min(max(0, int(freed)) // 1024, OK - 1)


def decode_result(code):
    """Uvolněné bajty, nebo None když proces neskončil správně."""
    return (code - OK) * 1024 if code is not None and OK <= code < 2 * OK else None


def _sys32(name):
    return os.path.join(WINDIR, "System32", name)


def _service(action, *names):
    """Vrátí služby, na které se akce povedla."""
    done = []
    for n in names:
        try:
            r = subprocess.run([_sys32("net.exe"), action, n], capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=120, creationflags=winutil.NO_WINDOW)
            if r.returncode == 0:
                done.append(n)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return done


def elevated_clean(ids, tmp_days):
    """Běží v procesu správce. Vrací návratový kód."""
    import shutil
    from . import cleaner
    chosen = [i for i in admin_items(tmp_days) if i.id in ids]
    freed = 0
    for it in chosen:
        if it.tool:
            before = shutil.disk_usage(SYSDRIVE).free
            try:
                subprocess.run([_sys32(it.tool[0]), *it.tool[1:]], capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=3000, creationflags=winutil.NO_WINDOW)
            except (OSError, subprocess.TimeoutExpired):
                pass
            freed += max(0, shutil.disk_usage(SYSDRIVE).free - before)
            continue
        stopped = _service("stop", "wuauserv", "bits") if it.id == "a_update" else []
        try:
            for p, mode in cleaner.resolve(it, admin=True, days=tmp_days):
                freed += (cleaner.remove_tmp if mode == "tmp" else cleaner.remove_tree)(p, cleaner.Errors())[0]
        finally:
            _service("start", *stopped)
    return encode_result(freed)


def clean_admin(selected, tmp_days):
    """Volá se z běžného procesu: spustí pomocný proces přes UAC. Vrací uvolněné bajty."""
    code = winutil.run_elevated(["--elevated-clean", ",".join(i.id for i in selected), "--tmp-days", str(tmp_days)])
    freed = decode_result(code)
    if freed is None:
        raise OSError(_("Čištění s právy správce selhalo (kód {c}).").format(c=code))
    return freed


def newest(path, cutoff):
    """True, když je soubor nebo cokoli ve složce novější než cutoff.
    Bere se i čas vytvoření – rozbalené soubory mívají staré datum změny."""
    def fresh(st):
        return max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime)) >= cutoff
    try:
        if fresh(os.lstat(path)):
            return True
        if not os.path.isdir(path) or winutil.is_link(path):
            return False
        stack = [path]
        while stack:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    if fresh(e.stat(follow_symlinks=False)):
                        return True
                    if e.is_dir(follow_symlinks=False) and not winutil.entry_is_link(e):
                        stack.append(e.path)
    except OSError:
        return True            # nelze ověřit → nemazat
    return False


def tmp_children(base, days):
    cutoff = time.time() - days * DAY
    try:
        with os.scandir(base) as it:
            return [e.path for e in it if not winutil.entry_is_link(e) and not newest(e.path, cutoff)]
    except OSError:
        return []


def unreadable(item):
    """Velikost nelze bez práv správce zjistit (složka existuje, ale nejde vypsat)."""
    if item.tool:
        return True
    for pat, _m in item.targets:
        base = pat
        while glob.has_magic(base):
            base = os.path.dirname(base)
        if os.path.isdir(base):
            try:
                os.scandir(base).close()
            except PermissionError:
                return True
            except OSError:
                pass
    return False
