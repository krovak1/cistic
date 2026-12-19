"""Testy Windows částí. Parsery běží všude, zbytek jen na Windows – vždy v dočasné složce, nikdy nad skutečným profilem."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NT = os.name == "nt"
h = os.path.realpath(tempfile.mkdtemp(prefix="cistic [test] "))
if NT:
    os.environ.update(USERPROFILE=h, LOCALAPPDATA=h + r"\AppData\Local", APPDATA=h + r"\AppData\Roaming",
                      TEMP=h + r"\AppData\Local\Temp", TMP=h + r"\AppData\Local\Temp")
    os.makedirs(os.environ["TEMP"])
    os.makedirs(os.environ["APPDATA"])
from cistic_app import schedule_win, sysmgr_win, winutil


def mk(rel, n=1000, old=False):
    p = os.path.join(h, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(b"x" * n)
    if old:
        age(p)
    return p


def age(p, days=30):
    """Zestárne soubor i složku včetně času vytvoření."""
    import ctypes
    from ctypes import wintypes as W
    t = int((time.time() - days * 86400 + 11644473600) * 1e7)
    ft = W.FILETIME(t & 0xFFFFFFFF, t >> 32)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = W.HANDLE
    k.SetFileTime.argtypes = [W.HANDLE] + [ctypes.POINTER(W.FILETIME)] * 3
    k.CloseHandle.argtypes = [W.HANDLE]
    hd = k.CreateFileW(p, 0x100, 7, None, 3, 0x02000000, None)
    assert k.SetFileTime(hd, ctypes.byref(ft), ctypes.byref(ft), ctypes.byref(ft)), ctypes.get_last_error()
    k.CloseHandle(hd)


# ---------- parsery ----------
def test_uninstall_parsers():
    u = lambda c, *files: sysmgr_win.uninstall_command(c, lambda p: p in files)
    assert u(r'"C:\Program Files\A B\unins000.exe" /SILENT') == (r"C:\Program Files\A B\unins000.exe", "/SILENT")
    assert u(r"C:\Program Files\A B\un.exe /x", r"C:\Program Files\A B\un.exe") == (r"C:\Program Files\A B\un.exe", "/x")
    assert u(r"C:\Program Files\A B\un.exe") == (r"C:\Program Files\A B\un.exe", "")
    g = "{90160000-008C-0000-1000-0000000FF1CE}"
    assert u("MsiExec.exe /I" + g) == ("msiexec.exe", "/X" + g)
    assert u("MsiExec.exe /X" + g) == ("msiexec.exe", "/X" + g)
    assert sysmgr_win.parse_uninstall((0, "x"), dict(DisplayName="A", UninstallString="u", EstimatedSize=10))["size"] == 10240
    assert sysmgr_win.parse_uninstall((0, "x"), dict(DisplayName="A")) is None
    assert not sysmgr_win.is_visible_app(dict(SystemComponent=1))
    assert sysmgr_win.is_visible_app(dict(DisplayName="A"))


def test_store_parser():
    p = sysmgr_win.parse_store('{"full":"A.B_1.0_x64__abc","name":"A.B","title":"Áčko","version":"1.0"}')
    assert p[0]["title"] == "Áčko" and p[0]["backend"] == "store"
    assert sysmgr_win.parse_store('[{"full":"A\'; rm","name":"x","title":"x"}]') == []
    assert sysmgr_win.parse_store('[{"full":"A.B","name":"x","title":null}]') == []
    assert sysmgr_win.parse_store("") == [] and sysmgr_win.parse_store("chyba") == []


def test_approved():
    assert sysmgr_win.approved_enabled(None) and sysmgr_win.approved_enabled(sysmgr_win.approved_blob(True))
    off = sysmgr_win.approved_blob(False)
    assert len(off) == 12 and not sysmgr_win.approved_enabled(off)


def test_task_xml():
    import xml.etree.ElementTree as ET
    for i in ("daily", "weekly", "monthly"):
        x = schedule_win.render(i, r"C:\A & B\Cistic.exe", "--scheduled", r"PC\Já")
        r = ET.fromstring(x.split("\n", 1)[1])
        ns = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
        assert r.find(f".//{ns}Command").text == r"C:\A & B\Cistic.exe" and r.find(f".//{ns}RunLevel").text == "LeastPrivilege"


def test_installer_encoding():
    """Bez BOM by NSIS na Windows rozbil češtinu (Čistič → ÄŒistiÄ)."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packaging", "windows", "cistic.nsi"), "rb") as f:
        assert f.read(3) == b"\xef\xbb\xbf"


# ---------- jen Windows ----------
def win_clean():
    from cistic_app import cleaner, cleaner_win
    mk("AppData/Local/pip/cache/http/a", 5000)
    ro = mk("AppData/Local/pip/cache/http/readonly", 10)
    os.chmod(ro, 0o444)
    mk("AppData/Local/Google/Chrome/User Data/Default/Cache/Cache_Data/f_1", 7000)
    mk("AppData/Local/Google/Chrome/User Data/Default/Login Data", 99)
    mk("AppData/Local/Google/Chrome/User Data/Default/Bookmarks", 99)
    mk("AppData/Local/JetBrains/Toolbox/apps/x.exe", 50)
    mk("AppData/Local/JetBrains/PyCharm2025.1/caches/c", 60)
    its = {i.id: i for i in cleaner.items()}
    assert len(its) == len(cleaner.items())
    safe = {i.id for i in cleaner.safe_items()}
    assert not any(i.startswith("a_") or "cookies" in i or "hist" in i for i in safe)
    sel = [its["pip"], its["chrome_cache"], its["jetbrains"]]
    an = cleaner.analyze(sel)
    assert [an[i.id].size for i in sel] == [5010, 7000, 60], an
    freed, n, errs = cleaner.clean(sel, an)
    assert freed == 12070 and n == 4 and not errs and not errs.skipped, (freed, n, errs)
    prof = h + r"\AppData\Local\Google\Chrome\User Data\Default"
    assert os.path.exists(prof + r"\Login Data") and os.path.exists(prof + r"\Bookmarks")
    assert os.path.exists(h + r"\AppData\Local\JetBrains\Toolbox\apps\x.exe")


def win_temp():
    from cistic_app import cleaner
    T = os.environ["TEMP"]
    new, old = mk("AppData/Local/Temp/new.txt"), mk("AppData/Local/Temp/old.txt", 11, True)
    mk("AppData/Local/Temp/mix/old", 5, True)
    fresh = mk("AppData/Local/Temp/mix/fresh", 5)
    busy = mk("AppData/Local/Temp/busy/file", 7, True)
    other = mk("AppData/Local/Temp/busy/other", 7, True)
    age(T + r"\mix"); age(T + r"\busy")
    it = [i for i in cleaner.items() if i.id == "tmp"][0]
    lockdir = mk("zamek/f")
    with open(lockdir, "rb"):
        try:
            os.rename(h + r"\zamek", h + r"\zamek2")
            real = False        # Wine dovolí přejmenovat i používanou složku, skutečné Windows ne
        except OSError:
            real = True
    with open(busy, "rb"):
        an = cleaner.analyze([it])
        assert an["tmp"].size == 25, an
        freed, n, errs = cleaner.clean([it], an)
        if real:
            assert os.path.exists(busy) and os.path.exists(other), "používaná složka musí zůstat celá"
    if not real:
        print("  (Wine: zamčená složka se neověřuje)")
    assert (freed == 11 or not real) and errs.skipped == 1 and not errs, (freed, errs, errs.skipped)
    assert os.path.exists(new) and os.path.exists(fresh) and not os.path.exists(old)


def win_junction():
    """Mazání nesmí projít spojovacím bodem do cizí složky."""
    import subprocess
    from cistic_app import cleaner, core, disk
    keep = mk("Dokumenty/dulezite.txt", 123)
    c = os.path.join(h, r"AppData\Local\pip\cache")
    os.makedirs(c, exist_ok=True)
    r = subprocess.run(["cmd", "/c", "mklink", "/J", c + r"\odkaz", os.path.dirname(keep)], capture_output=True)
    if r.returncode or not os.path.isjunction(c + r"\odkaz"):
        print("  (mklink /J tu nefunguje, přeskočeno)")
        return
    assert cleaner.size_of(c)[0] == 0
    assert disk.scan(c)[0].size == 0
    assert core.collect(core.Options([c])) == []
    it = [i for i in cleaner.items() if i.id == "pip"][0]
    cleaner.clean([it], cleaner.analyze([it]))
    assert os.path.exists(keep) and not os.path.lexists(c + r"\odkaz")


def win_guard():
    from cistic_app import cleaner, cleaner_win
    w = os.environ["SystemRoot"]
    for p in (w + r"\System32\kernel32.dll", w[:3], h, w + r"\Temp\x", r"C:\Program Files\a"):
        assert not cleaner._allowed(p), p
    assert cleaner._allowed(h.upper() + r"\x")
    assert cleaner._allowed(w + r"\Temp\x", admin=True)
    for p in (w + r"\Temp", w + r"\System32\x", w[:3] + "Users", w + r"\WinSxS\x"):
        assert not cleaner._allowed(p, admin=True), p
    os.environ["TEMP"], t = w[:3], os.environ["TEMP"]
    assert cleaner_win.temp_dir() == t
    os.environ["TEMP"] = t
    for f in (0, 5 << 20, 300 << 30):
        assert cleaner_win.decode_result(cleaner_win.encode_result(f)) == min(f, (256 << 30) - 1024)
    assert cleaner_win.decode_result(1) is None and cleaner_win.decode_result(0xC0000005) is None


def win_dupes():
    from cistic_app import core
    d = os.path.join(h, "dup")
    for n in ("a.txt", "Orig/a.txt", "b/a2.txt"):
        mk("dup/" + n, 3000)
    mk("dup/jiny.txt", 3001)
    mk("dup/Windows.old/a.txt", 3000)
    g, total = core.find_duplicates(core.Options([d.replace("\\", "/")]))
    assert total == 4 and len(g) == 1 and len(g[0].files) == 3, (g, total)
    sel = core.auto_select(g[0], "first", (d.replace("\\", "/").upper() + "/ORIG",))
    assert sorted(os.path.relpath(p, d) for p in sel) == ["a.txt", r"b\a2.txt"], sel
    os.link(d + r"\jiny.txt", d + r"\jiny2.txt")
    assert len([f for f in core.collect(core.Options([d])) if "jiny" in f.name]) == 1
    ok, freed, err = core.apply_action("trash", [d + r"\b\a2.txt"])
    assert ok == 1 and not err and not os.path.exists(d + r"\b\a2.txt"), err
    ok, _f, err = core.apply_action("trash", [os.environ["SystemRoot"] + r"\win.ini"])
    assert ok == 0 and err


def win_system():
    from cistic_app import schedule, sysmgr
    assert winutil.lang() in ("cs", "sk", "en")
    assert any(p.startswith("python") for p in winutil.processes()), winutil.processes()
    was = schedule.autostart_enabled()
    if not was:
        schedule.set_autostart(True)
        assert schedule.autostart_enabled()
        e = [x for x in sysmgr.list_autostart() if x["file"] == "Cistic"][0]
        assert "--minimized" in e["exec"] and not e["system"]
        sysmgr.set_autostart(e, False)
        assert not schedule.autostart_enabled()
        sysmgr.set_autostart(e, True)
        assert schedule.autostart_enabled()
        schedule.set_autostart(False)
        assert not schedule.autostart_enabled()
    assert isinstance(sysmgr_win.list_win32(True), list)
    assert winutil.recycle_bin_info()[0] >= 0
    c = os.environ["ComSpec"]
    assert winutil.shell_run(c, "/c exit 7", show=0) == 7


for n, fn in list(globals().items()):
    if n.startswith("test_") or (NT and n.startswith("win_") and callable(fn)):
        fn()
        if NT:
            print(" ", n)
print("OK")
