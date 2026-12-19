"""Pomocné funkce pro Windows (ctypes, bez dalších závislostí a bez Qt). Na Linuxu se jen neškodně naimportuje."""
import ctypes
import ntpath
import os
import sys

WIN = os.name == "nt"

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
# Soubor je jen v cloudu (OneDrive „na vyžádání“) – čtení by ho začalo stahovat.
CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000
LOCKED = (32, 33)          # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION
NO_WINDOW = 0x08000000     # CREATE_NO_WINDOW

if WIN:
    from ctypes import wintypes as W

    class _SHELLEXECUTEINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("fMask", W.ULONG), ("hwnd", W.HWND), ("lpVerb", W.LPCWSTR),
                    ("lpFile", W.LPCWSTR), ("lpParameters", W.LPCWSTR), ("lpDirectory", W.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", W.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", W.LPCWSTR), ("hkeyClass", W.HKEY), ("dwHotKey", W.DWORD),
                    ("hIconOrMonitor", W.HANDLE), ("hProcess", W.HANDLE)]

    class _PROCESSENTRY32(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                    ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", W.LONG), ("dwFlags", W.DWORD),
                    ("szExeFile", W.WCHAR * 260)]

    class _SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]

    class _SHFILEOPSTRUCT(ctypes.Structure):
        _fields_ = [("hwnd", W.HWND), ("wFunc", W.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", W.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", W.LPCWSTR)]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _sh = ctypes.WinDLL("shell32", use_last_error=True)
    _k32.CreateToolhelp32Snapshot.restype = W.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    _k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(_PROCESSENTRY32)]
    _k32.CloseHandle.argtypes = [W.HANDLE]
    _k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    _k32.WaitForSingleObject.restype = W.DWORD
    _k32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    _k32.GetDriveTypeW.argtypes = [W.LPCWSTR]
    _sh.ShellExecuteExW.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFO)]
    _sh.ShellExecuteExW.restype = W.BOOL
    _sh.SHFileOperationW.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCT)]
    _sh.SHQueryRecycleBinW.argtypes = [W.LPCWSTR, ctypes.POINTER(_SHQUERYRBINFO)]
    _sh.SHEmptyRecycleBinW.argtypes = [W.HWND, W.LPCWSTR, W.DWORD]


class ElevationCancelled(OSError):
    """Uživatel odmítl dotaz Řízení uživatelských účtů."""


# ---------- cesty ----------
def norm(path):
    """Cesta ve tvaru vhodném k porovnání (na Windows bez ohledu na velikost písmen a lomítka)."""
    return os.path.normcase(os.path.normpath(path))


def is_link(path):
    """Symlink nebo junction (spojovací bod)."""
    return os.path.islink(path) or (WIN and os.path.isjunction(path))


def entry_is_link(e):
    return e.is_symlink() or (WIN and e.is_junction())


def is_cloud_only(st):
    return bool(getattr(st, "st_file_attributes", 0) & CLOUD_ONLY)


def system_dirs():
    """Složky, ve kterých se nikdy nehledají duplicity."""
    env = os.environ.get
    out = [env("SystemRoot"), env("ProgramFiles"), env("ProgramFiles(x86)"), env("ProgramW6432"), env("ProgramData")]
    return {norm(p) for p in out if p}


SYSTEM_NAMES = {"$recycle.bin", "system volume information", "$windows.~bt", "$windows.~ws", "windows.old",
                "config.msi", "recovery"}


def lang():
    if not WIN:
        return ""
    return {0x05: "cs", 0x1B: "sk"}.get(_k32.GetUserDefaultUILanguage() & 0x3FF, "en")


# ---------- procesy ----------
def processes():
    """Názvy běžících programů malými písmeny, např. {'chrome.exe'}."""
    out = set()
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == W.HANDLE(-1).value:
        return out
    try:
        pe = _PROCESSENTRY32()
        pe.dwSize = ctypes.sizeof(pe)
        ok = _k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            out.add(pe.szExeFile.lower())
            ok = _k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        _k32.CloseHandle(snap)
    return out


def is_admin():
    try:
        return bool(_sh.IsUserAnAdmin())
    except (OSError, AttributeError):
        return False


def shell_run(file, params="", verb=None, show=1, timeout=None):
    """Spustí program přes ShellExecuteEx, počká a vrátí návratový kód (None = proces nešlo sledovat)."""
    si = _SHELLEXECUTEINFO()
    si.cbSize = ctypes.sizeof(si)
    si.fMask = 0x40 | 0x400                 # NOCLOSEPROCESS | FLAG_NO_UI
    si.lpVerb, si.lpFile, si.lpParameters, si.nShow = verb, file, params, show
    if not _sh.ShellExecuteExW(ctypes.byref(si)):
        err = ctypes.get_last_error()
        if err == 1223:                     # ERROR_CANCELLED
            raise ElevationCancelled(err, "cancelled")
        raise ctypes.WinError(err)
    if not si.hProcess:
        return None
    try:
        ms = 0xFFFFFFFF if timeout is None else int(timeout * 1000)
        if _k32.WaitForSingleObject(si.hProcess, ms) != 0:
            raise TimeoutError(file)
        code = W.DWORD()
        _k32.GetExitCodeProcess(si.hProcess, ctypes.byref(code))
        return code.value
    finally:
        _k32.CloseHandle(si.hProcess)


def self_command(console=False):
    """(program, [úvodní argumenty]) pro spuštění Čističe."""
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "Cistic.exe"), []
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cistic.py")
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return (pyw if not console and os.path.exists(pyw) else exe), [main]


def run_elevated(args, timeout=3600):
    """Spustí Čistič znovu s právy správce (UAC). Pokud už práva má, dotaz se nezobrazí."""
    import subprocess
    exe, pre = self_command()
    return shell_run(exe, subprocess.list2cmdline(pre + list(args)), "runas", 0, timeout)


# ---------- koš ----------
def recycle_bin_info():
    """(velikost, počet položek) koše na všech discích."""
    q = _SHQUERYRBINFO()
    q.cbSize = ctypes.sizeof(q)
    if _sh.SHQueryRecycleBinW(None, ctypes.byref(q)) != 0:
        return 0, 0
    return max(0, q.i64Size), max(0, q.i64NumItems)


def empty_recycle_bin():
    hr = _sh.SHEmptyRecycleBinW(None, None, 0x7)       # bez potvrzení, průběhu a zvuku
    if hr != 0 and recycle_bin_info()[1]:
        raise OSError(hr & 0xFFFFFFFF, "SHEmptyRecycleBin")


def has_recycle_bin(path):
    """Koš mají jen místní pevné disky; síťové a výměnné by soubor smazaly natrvalo."""
    drive = ntpath.splitdrive(os.path.abspath(path))[0]
    return bool(drive) and not drive.startswith("\\\\") and _k32.GetDriveTypeW(drive + "\\") == 3


def recycle(path):
    from .i18n import tr as _
    path = os.path.abspath(path)
    if not os.path.lexists(path):
        raise FileNotFoundError(2, os.strerror(2), path)
    if norm(path).startswith(norm(os.environ.get("SystemRoot") or "C:\\Windows") + os.sep):
        raise OSError(_("Soubor patří systému Windows, Čistič ho nesmaže."))
    if not has_recycle_bin(path):
        raise OSError(_("Na tomto disku není koš – soubor by se smazal natrvalo."))
    if len(path) >= 260:
        raise OSError(_("Cesta je pro koš Windows příliš dlouhá."))
    buf = ctypes.create_unicode_buffer(path + "\0")     # seznam ukončený dvěma nulami
    op = _SHFILEOPSTRUCT()
    op.wFunc = 3                                        # FO_DELETE
    op.pFrom = ctypes.cast(buf, ctypes.c_void_p)
    # ALLOWUNDO | NOCONFIRMATION | SILENT | WANTNUKEWARNING: když se soubor do koše nevejde, Windows se zeptají
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x4000
    rc = _sh.SHFileOperationW(ctypes.byref(op))
    if rc:
        raise OSError(_("Přesun do koše se nezdařil (kód {c}).").format(c=rc))
    if op.fAnyOperationsAborted or os.path.lexists(path):
        raise OSError(_("Přesun do koše byl zrušen."))


# ---------- vzhled ----------
def dark_titlebar(hwnd, dark):
    if not hwnd:
        return
    try:
        v = ctypes.c_int(1 if dark else 0)
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(W.HWND(int(hwnd)), 20, ctypes.byref(v), ctypes.sizeof(v))
    except (OSError, AttributeError):
        pass


def set_app_id():
    try:
        _sh.SetCurrentProcessExplicitAppUserModelID("krovak1.Cistic")
    except (OSError, AttributeError):
        pass
