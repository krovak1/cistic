# PyInstaller: Cistic.exe (okno) + cistic-cli.exe (terminál) v jedné složce.
import os
import re

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
with open(os.path.join(ROOT, "cistic_app", "config.py"), encoding="utf-8") as f:
    VER = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)
NUM = tuple((list(map(int, VER.split("."))) + [0] * 4)[:4])
ICON = os.path.join(SPECPATH, "cistic.ico")


def info(exe):
    from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                     StringStruct, VarFileInfo, VarStruct)
    s = [StringStruct(k, v) for k, v in (
        ("CompanyName", "Marek Chromý"), ("FileDescription", "Čistič"), ("FileVersion", VER),
        ("LegalCopyright", "GPL-3.0-or-later"), ("OriginalFilename", exe), ("ProductName", "Čistič"),
        ("ProductVersion", VER))]
    return VSVersionInfo(ffi=FixedFileInfo(filevers=NUM, prodvers=NUM), kids=[
        StringFileInfo([StringTable("040504B0", s)]), VarFileInfo([VarStruct("Translation", [0x0405, 1200])])])


a = Analysis([os.path.join(ROOT, "cistic.py")], pathex=[ROOT],
             excludes=["tkinter", "unittest", "pydoc", "test", "PyQt6.QtNetwork", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtPdf"])
# softwarové OpenGL se nepoužívá (20 MB); z překladů stačí čeština a angličtina
a.binaries = [b for b in a.binaries if os.path.basename(b[0]).lower() != "opengl32sw.dll"]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/")
           or os.path.basename(d[0]) in ("qtbase_cs.qm", "qtbase_en.qm")]
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, exclude_binaries=True, name="Cistic", console=False, icon=ICON, version=info("Cistic.exe"), upx=False)
cli = EXE(pyz, a.scripts, exclude_binaries=True, name="cistic-cli", console=True, icon=ICON, version=info("cistic-cli.exe"), upx=False)
COLLECT(gui, cli, a.binaries, a.datas, name="Cistic", upx=False)
