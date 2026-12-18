import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cistic_app import core


def mk(d, name, data, mt=None):
    os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
    p = os.path.join(d, name)
    open(p, "wb").write(data)
    if mt:
        os.utime(p, (mt, mt))
    return p


def test_all():
    d = tempfile.mkdtemp()
    mk(d, "a.txt", b"hello" * 1000)
    mk(d, "sub/a_copy.txt", b"hello" * 1000)
    mk(d, "sub/b.txt", b"hellO" * 1000)       # stejná velikost, jiný obsah
    mk(d, "x/a.txt", b"different")            # stejný název
    mk(d, "big1.bin", os.urandom(300000) + b"A" * 10)
    mk(d, "big2.bin", open(os.path.join(d, "big1.bin"), "rb").read()[:-1] + b"B")
    mk(d, "solo.txt", b"unique-content")
    os.link(os.path.join(d, "solo.txt"), os.path.join(d, "solo_link.txt"))   # hardlink = jedna fyzická kopie
    names = [f.name for f in core.collect(core.Options([d]))]
    assert sum(n.startswith("solo") for n in names) == 1, names     # hardlinky se nepočítají dvakrát
    o = core.Options([d])
    g, n = core.find_duplicates(o)
    assert len(g) == 1 and len(g[0].files) == 2, g
    o = core.Options([d], by_name=True, by_size=False, by_content=False)
    g, _ = core.find_duplicates(o)
    assert len(g) == 1 and all(f.name == "a.txt" for f in g[0].files)
    o = core.Options([d], by_size=True, by_content=False)
    g, _ = core.find_duplicates(o)
    assert sum(len(x.files) for x in g) >= 4
    grp = core.find_duplicates(core.Options([d]))[0][0]
    sel = core.auto_select(grp, "shortest")
    assert len(sel) == 1
    ok, freed, err = core.apply_action("delete", sel)
    assert ok == 1 and not err
    ok, freed, err = core.apply_action("hardlink", [os.path.join(d, "sub/b.txt")], os.path.join(d, "a.txt"))
    assert ok == 1
    print("OK")


if __name__ == "__main__":
    test_all()
