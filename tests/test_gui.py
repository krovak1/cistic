"""Projde okno bez obrazovky: všechny stránky, analýzu a sken disku (přeskočí se, když není PyQt6)."""
import os, sys, tempfile, time
h = tempfile.mkdtemp()
os.environ.update(HOME=h, USERPROFILE=h, QT_QPA_PLATFORM="offscreen", APPDATA=h + "/Roaming", LOCALAPPDATA=h + "/Local",
                  TEMP=h + "/Local/Temp", TMP=h + "/Local/Temp")
for k in ("XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
try:
    from PyQt6.QtWidgets import QApplication
except ImportError:
    print("OK (bez PyQt6)")
    sys.exit()
from cistic_app import ui
errors = []
sys.excepthook = lambda t, v, tb: errors.append(v)
app = QApplication([])
w = ui.MainWindow()
w.show()


def wait(busy):
    end = time.time() + 60
    while busy() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    for _ in range(5):
        app.processEvents()


for i in range(len(w.nav)):
    w.go(i)
    app.processEvents()
os.makedirs(h + "/data/sub")
open(h + "/data/sub/velky", "wb").write(b"1" * 2_000_000)
w.disk.path_lbl.setText(h)
w.disk.scan()
wait(lambda: w.disk.task.isRunning())
assert w.disk.ftree.topLevelItemCount() >= 1
w.disk.ftree.expandAll()
w.cleaner.adv.setChecked(True)
w.cleaner.analyze()
wait(w.cleaner.busy)
assert w.cleaner.an and not errors, errors
w.close()
print("OK")
