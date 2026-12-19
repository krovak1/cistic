"""Správce spouštění a aplikací pro Windows (registr, složky Po spuštění, Microsoft Store). Bez Qt."""
import json
import ntpath
import os
import re
import struct
import subprocess
import time

from . import winutil
from .i18n import tr as _

try:
    import winreg
except ImportError:              # Linux – kvůli testům parserů
    winreg = None

CV = r"Software\Microsoft\Windows\CurrentVersion"
APPROVED = CV + r"\Explorer\StartupApproved"
UNINSTALL = CV + r"\Uninstall"


# ---------- spouštění ----------
def _sources():
    """(id, kořen registru, pohled, klíč Run nebo složka, podklíč StartupApproved, je systémová)"""
    env = os.environ.get
    menu = r"Microsoft\Windows\Start Menu\Programs\Startup"
    return (
        ("hkcu", winreg.HKEY_CURRENT_USER, 0, CV + r"\Run", "Run", False),
        ("hklm", winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, CV + r"\Run", "Run", True),
        ("hklm32", winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY, CV + r"\Run", "Run32", True),
        ("user", winreg.HKEY_CURRENT_USER, 0, os.path.join(env("APPDATA", ""), menu), "StartupFolder", False),
        ("common", winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, os.path.join(env("ProgramData", ""), menu),
         "StartupFolder", True),
    )


def _values(root, key, view=0):
    out = {}
    try:
        with winreg.OpenKey(root, key, 0, winreg.KEY_READ | view) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                n, v, _t = winreg.EnumValue(k, i)
                out[n] = v
    except OSError:
        pass
    return out


def approved_enabled(blob):
    """Stejný formát jako Správce úloh: sudý první bajt = povoleno, lichý = zakázáno."""
    return not (isinstance(blob, (bytes, bytearray)) and blob and blob[0] & 1)


def approved_blob(enabled):
    if enabled:
        return bytes([2]) + bytes(11)
    ft = int((time.time() + 11644473600) * 10_000_000)
    return struct.pack("<IQ", 3, ft)


def list_autostart():
    out, seen = [], set()
    for sid, root, view, where, sub, system in _sources():
        appr = _values(root, APPROVED + "\\" + sub, winreg.KEY_WOW64_64KEY if system else 0)
        if sid in ("user", "common"):
            try:
                names = {f: os.path.join(where, f) for f in os.listdir(where) if f.lower() != "desktop.ini"}
            except OSError:
                names = {}
        else:
            names = {n: str(v) for n, v in _values(root, where, view).items() if n}
        for n, cmd in names.items():
            if (system, n, cmd) in seen:            # 32bitový Windows má oba pohledy stejné
                continue
            seen.add((system, n, cmd))
            out.append(dict(file=n, name=os.path.splitext(n)[0] if sid in ("user", "common") else n, comment="",
                            exec=cmd, enabled=approved_enabled(appr.get(n)), path=cmd, system=system, source=sid))
    return sorted(out, key=lambda e: e["name"].lower())


def _write_approved(source, name, enabled):
    for sid, root, _view, _where, sub, system in _sources():
        if sid == source:
            with winreg.CreateKeyEx(root, APPROVED + "\\" + sub, 0,
                                    winreg.KEY_SET_VALUE | (winreg.KEY_WOW64_64KEY if system else 0)) as k:
                winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, approved_blob(enabled))
            return
    raise ValueError(source)


def set_autostart(entry, enabled):
    """Jen zapne/vypne položku tak jako Správce úloh; samotný záznam se nemaže."""
    if entry["system"] and not winutil.is_admin():
        try:
            code = winutil.run_elevated(["--elevated-startup", entry["source"], entry["file"],
                                         "on" if enabled else "off"], 60)
        except winutil.ElevationCancelled:
            raise OSError(_("Ověření správce zrušeno nebo selhalo."))
        if code != 0:
            raise OSError(_("Změnu se nepodařilo uložit (kód {c}).").format(c=code))
        return
    _write_approved(entry["source"], entry["file"], enabled)


def elevated_startup(source, name, state):
    """Běží v procesu správce; mění jen existující systémové položky."""
    for e in list_autostart():
        if e["system"] and e["source"] == source and e["file"] == name:
            try:
                _write_approved(source, name, state == "on")
                return 0
            except OSError as ex:
                return getattr(ex, "winerror", 1) or 1
    return 2


# ---------- aplikace ----------
def backends():
    return ["windows", "store"]


def is_visible_app(v):
    """Co ukazuje i systémové okno Aplikace: ne součásti, aktualizace ani podřízené záznamy."""
    return not (v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ParentDisplayName")
                or str(v.get("ReleaseType", "")).lower() in ("update", "hotfix", "security update", "service pack"))


def parse_uninstall(key, v):
    """Hodnoty klíče Uninstall → aplikace, nebo None."""
    name = str(v.get("DisplayName") or "").strip()
    cmd = str(v.get("UninstallString") or "").strip()
    if not name or not cmd:
        return None
    try:
        size = int(v.get("EstimatedSize") or 0) * 1024
    except (TypeError, ValueError):
        size = 0
    return dict(name=name, title=name, version=str(v.get("DisplayVersion") or ""), size=size,
                summary=str(v.get("Publisher") or ""), backend="windows", cmd=cmd, key=key)


def _uninstall_roots():
    return ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
            (winreg.HKEY_CURRENT_USER, 0))


def list_win32(all_items=False):
    out, seen = [], set()
    for n, (root, view) in enumerate(_uninstall_roots()):
        try:
            with winreg.OpenKey(root, UNINSTALL, 0, winreg.KEY_READ | view) as k:
                subs = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        except OSError:
            continue
        for sub in subs:
            v = _values(root, UNINSTALL + "\\" + sub, view)
            if not all_items and not is_visible_app(v):
                continue
            p = parse_uninstall((n, sub), v)
            if p and (p["name"], p["version"], p["cmd"]) not in seen:
                seen.add((p["name"], p["version"], p["cmd"]))
                out.append(p)
    return out


def _powershell(script, timeout=90):
    exe = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
    return subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                           "$ProgressPreference='SilentlyContinue';"
                           "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script],
                          capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                          timeout=timeout, creationflags=winutil.NO_WINDOW)


PS_STORE = ("$n=@{};Get-StartApps|%{$n[($_.AppID -split '!')[0]]=$_.Name};"
            "@(Get-AppxPackage|?{$_.SignatureKind -eq 'Store' -and -not $_.IsFramework -and -not $_.NonRemovable"
            " -and -not $_.IsResourcePackage}|%{[pscustomobject]@{full=$_.PackageFullName;name=$_.Name;"
            "title=$n[$_.PackageFamilyName];version=[string]$_.Version}})|ConvertTo-Json -Compress")
FULL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]*$")


def parse_store(text, all_items=False):
    """Bez all_items jen aplikace, které jsou v nabídce Start."""
    try:
        data = json.loads(text.lstrip("\ufeff").strip() or "[]")
    except ValueError:
        return []
    out = []
    for d in data if isinstance(data, list) else [data]:
        if not FULL_RE.match(str(d.get("full") or "")) or not (d.get("title") or all_items):
            continue
        out.append(dict(name=d["name"], title=d.get("title") or d["name"], version=d.get("version") or "", size=0,
                        summary="", backend="store", full=d["full"]))
    return out


def list_packages(all_manual=False):
    res = list_win32(all_manual)
    try:
        res += parse_store(_powershell(PS_STORE).stdout, all_manual)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return sorted(res, key=lambda x: (-x["size"], x["title"].lower()))


def simulate_remove(_pkg):
    return []


def split_command(cmd, exists=os.path.isfile):
    """UninstallString → (program, parametry). Řeší i cesty s mezerami bez uvozovek."""
    cmd = cmd.strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        if end > 0:
            return cmd[1:end], cmd[end + 1:].strip()
    for m in re.finditer(r"\.(exe|com|bat|cmd)(?=\s|$)", cmd, re.I):
        if exists(cmd[:m.end()]):
            return cmd[:m.end()], cmd[m.end():].strip()
    m = re.match(r"(.+?\.(?:exe|com|bat|cmd))(?:\s+(.*))?$", cmd, re.I)
    if m:
        return m.group(1), (m.group(2) or "").strip()
    head, _s, tail = cmd.partition(" ")
    return head, tail.strip()


def uninstall_command(cmd, exists=os.path.isfile):
    exe, params = split_command(os.path.expandvars(cmd), exists)
    if ntpath.basename(exe).lower() in ("msiexec", "msiexec.exe"):
        # řada instalátorů tu má /I (oprava/změna) – pro odinstalaci je potřeba /X
        params = re.sub(r"(?i)(^|\s)/i(?=\s*\{)", r"\1/X", params)
        exe = "msiexec.exe"
    return exe, params


def _installed(pkg):
    n, sub = pkg["key"]
    root, view = _uninstall_roots()[n]
    try:
        winreg.CloseKey(winreg.OpenKey(root, UNINSTALL + "\\" + sub, 0, winreg.KEY_READ | view))
        return True
    except OSError:
        return False


def _uninstaller_running():
    """NSIS a Inno Setup se zkopírují do dočasné složky a původní proces hned skončí."""
    return any(re.match(r"(au_|un|un_[a-z]|_iu14d2n|_unins.*)\.(exe|tmp)$", p) for p in winutil.processes())


def uninstall(pkg):
    """Vrací (ok, výstup). Klasické aplikace spustí vlastní odinstalátor a počká na něj."""
    if pkg["backend"] == "store":
        if not FULL_RE.match(pkg["full"]):
            return False, _("Neplatný název balíčku.")
        r = _powershell("$ErrorActionPreference='Stop';Remove-AppxPackage -Package '%s'" % pkg["full"], 600)
        return r.returncode == 0, (r.stdout + r.stderr)[-1500:]
    exe, params = uninstall_command(pkg["cmd"])
    try:
        code = winutil.shell_run(exe, params, timeout=3600)
    except winutil.ElevationCancelled:
        return False, _("Ověření správce zrušeno nebo selhalo.")
    except (OSError, TimeoutError) as e:
        return False, f"{exe}: {e}"
    end = time.time() + 3600
    quiet = 0
    while _installed(pkg) and time.time() < end and quiet < 10:
        quiet = 0 if _uninstaller_running() else quiet + 1
        time.sleep(0.5)
    if _installed(pkg) and code != 3010:            # 3010 = dokončí se po restartu
        return False, _("Aplikace je stále nainstalovaná – odinstalátor byl zrušen nebo ještě běží.")
    return True, ""
