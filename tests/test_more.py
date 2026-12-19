import os, sys, tempfile
h = tempfile.mkdtemp()
os.environ["HOME"] = h
NT = os.name == "nt"
if NT:
    os.environ.update(USERPROFILE=h, APPDATA=h + "\\Roaming", LOCALAPPDATA=h + "\\Local")
os.environ["XDG_CONFIG_HOME"] = h + "/.config"
os.environ["XDG_DATA_HOME"] = h + "/.local/share"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cistic_app import store, disk, imagesim, sysmgr, schedule, core, cleaner


def test_store():
    store.put("bfu", False)
    assert store.get("bfu") is False
    store.add_history("clean", 100, 3, "x")
    store.add_history("clean", 50, 1, "y", "scheduled")
    hh = store.read_history()
    assert hh[0]["freed"] == 50 and len(hh) == 2
    store.clear_history()
    assert store.read_history() == []


def linux_migrate():
    import shutil
    shutil.rmtree(store.conf_dir(), ignore_errors=True)
    old = os.path.join(os.path.dirname(store.conf_dir()), "dvojnik")
    os.makedirs(old, exist_ok=True)
    open(old + "/config.json", "w").write('{"bfu": false}')
    store.migrate()
    assert store.get("bfu") is False


def test_squarify():
    rects = disk.squarify([(6, "a"), (6, "b"), (4, "c"), (3, "d"), (2, "e"), (2, "f"), (1, "g")], 0, 0, 600, 400)
    assert len(rects) == 7
    assert abs(sum(w * h for _, _, w, h, _ in rects) - 240000) < 1
    for x, y, w, h, _ in rects:
        assert -1e-6 <= x and x + w <= 600 + 1e-6 and -1e-6 <= y and y + h <= 400 + 1e-6


def test_disk():
    d = tempfile.mkdtemp()
    os.makedirs(d + "/a/b")
    open(d + "/a/b/big", "wb").write(b"1" * 3_000_000)
    open(d + "/a/small", "wb").write(b"1" * 100)
    open(d + "/top", "wb").write(b"1" * 2_000_000)
    root, top = disk.scan(d)
    assert root.size >= 5_000_000 and top[0][0] == 3_000_000 and len(top) == 2


def test_cluster():
    hs = {"a": 0b1111, "b": 0b1110, "c": (1 << 63) | 0b1111, "d": 0xFFFFFFFFFFFF0000, "e": 0xFFFFFFFFFFFF0001}
    g = sorted(sorted(x) for x in imagesim.cluster(hs, 2))
    assert g == [["a", "b", "c"], ["d", "e"]], g
    g = sorted(sorted(x) for x in imagesim.cluster(hs, 0))
    assert g == [], g


def linux_protected():
    f = lambda p, m: core.FileInfo(p, 10, m)
    g = core.Group([f("/orig/a.jpg", 1), f("/copy/a.jpg", 2), f("/x/a.jpg", 3)], 10)
    assert core.auto_select(g, "newest", ("/orig",)) == {"/copy/a.jpg", "/x/a.jpg"}
    assert core.auto_select(g, "newest") == {"/orig/a.jpg", "/copy/a.jpg"}
    assert len(core.auto_select(g, "largest")) == 2


def linux_autostart():
    sd, ud = tempfile.mkdtemp(), tempfile.mkdtemp()
    open(sd + "/foo.desktop", "w").write("[Desktop Entry]\nType=Application\nName=Foo\nExec=foo\n")
    e = sysmgr.list_autostart(ud, [sd])
    assert e[0]["enabled"] and e[0]["system"]
    sysmgr.set_autostart(e[0], False, ud)
    e = sysmgr.list_autostart(ud, [sd])
    assert not e[0]["enabled"]
    sysmgr.set_autostart(e[0], True, ud)
    assert sysmgr.list_autostart(ud, [sd])[0]["enabled"] and not os.listdir(ud)
    open(ud + "/mine.desktop", "w").write("[Desktop Entry]\nName=Mine\nExec=m\n")
    e = [x for x in sysmgr.list_autostart(ud, [sd]) if x["file"] == "mine.desktop"][0]
    sysmgr.set_autostart(e, False, ud)
    assert not [x for x in sysmgr.list_autostart(ud, [sd]) if x["file"] == "mine.desktop"][0]["enabled"]
    sysmgr.set_autostart(e, True, ud)
    assert [x for x in sysmgr.list_autostart(ud, [sd]) if x["file"] == "mine.desktop"][0]["enabled"]


def test_parsers():
    assert sysmgr.parse_dpkg_s("vlc: /usr/share/applications/vlc.desktop\nfoo:amd64, bar: /usr/share/applications/f.desktop\n") == {
        "/usr/share/applications/vlc.desktop": "vlc", "/usr/share/applications/f.desktop": "foo"}
    assert sysmgr.parse_pacman_qo("/usr/share/applications/a.desktop is owned by firefox 120-1\n") == {
        "/usr/share/applications/a.desktop": "firefox"}
    r = sysmgr.parse_rpm_qf(["/a", "/b", "/c"], "firefox\t120-1\t1000\tBrowser\nfile /b is not owned by any package\nvlc\t3\t5\tPlayer\n")
    assert set(r) == {"/a", "/c"} and r["/c"]["name"] == "vlc"
    r = sysmgr.parse_rpm_qf(["/a"], "gpg-pubkey\t1\t(none)\t(none)\n")
    assert r["/a"]["size"] == 0
    q = sysmgr.parse_pacman_qi("Name : vlc\nVersion : 3.0\nInstalled Size : 2.5 MiB\nDescription : Player\n\nName : x\nVersion : 1\n")
    assert q[0]["name"] == "vlc" and q[0]["size"] == int(2.5 * 1024 ** 2) and len(q) == 2


def linux_misc():
    assert sysmgr.uninstall_cmd(dict(name="vlc", backend="apt"))[-1] == "vlc"
    try:
        sysmgr.uninstall_cmd(dict(name="x; rm -rf /", backend="apt")); assert False
    except ValueError:
        pass
    s, t = schedule.render("weekly")
    assert "OnCalendar=weekly" in t and "--scheduled" in s
    store.put("custom_rules", [{"path": h + "/old", "days": 30}])
    os.makedirs(h + "/old", exist_ok=True)
    open(h + "/old/f", "w").write("x")
    os.utime(h + "/old/f", (1, 1))
    open(h + "/old/g", "w").write("y")
    it = [i for i in cleaner.items() if i.id == "custom0"][0]
    an = cleaner.analyze_item(it)
    assert an.size == 1 and len(an.roots) == 1


for n, fn in list(globals().items()):
    if n.startswith("test_") or (not NT and n.startswith("linux_")):
        fn()
print("OK")
