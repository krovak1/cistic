import os, sys, tempfile
if os.name == "nt":       # linuxové cesty; na Windows by test sáhl na skutečný profil – viz test_windows.py
    print("OK (jen Linux)")
    sys.exit()
h = tempfile.mkdtemp()
os.environ["HOME"] = h
for k in ("XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cistic_app import cleaner


def test():
    os.makedirs(h + "/.cache/pip/http", exist_ok=True)
    open(h + "/.cache/pip/http/a", "wb").write(b"x" * 5000)
    os.makedirs(h + "/.local/share/Trash/files", exist_ok=True)
    os.makedirs(h + "/.local/share/Trash/info", exist_ok=True)
    open(h + "/.local/share/Trash/files/old.txt", "wb").write(b"y" * 3000)
    os.makedirs(h + "/.cache/google-chrome/Default/Cache", exist_ok=True)
    open(h + "/.cache/google-chrome/Default/Cache/f_1", "wb").write(b"z" * 7000)
    its = [i for i in cleaner.items() if not i.root_cmd]
    an = cleaner.analyze(its)
    assert an["pip"].size == 5000 and an["trash"].size == 3000 and an["chrome_cache"].size == 7000, \
        {k: v.size for k, v in an.items() if v.size}
    sel = [i for i in its if i.id in ("pip", "trash", "chrome_cache")]
    freed, n, errs = cleaner.clean(sel, an)
    assert freed == 15000 and not errs, (freed, errs)
    assert os.path.isdir(h + "/.cache/pip") and not os.listdir(h + "/.cache/pip")
    assert cleaner.analyze_item(sel[0]).size == 0
    py = [i for i in cleaner.items() if i.id == "pycache"][0]
    assert py.slow and "pycache" not in cleaner.analyze([py])
    assert "pycache" in cleaner.analyze([py], include_slow={"pycache"})
    print("OK")


test()
