"""Jádro: hledání duplicit, mazání, export. Bez závislosti na Qt."""
import csv
import fnmatch
import hashlib
import os
import shutil
import time
import urllib.parse
from dataclasses import dataclass

from . import winutil
from .winutil import WIN

CHUNK = 1024 * 1024
PARTIAL = 64 * 1024

CATEGORIES = {
    "Obrázky": ("jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff", "heic", "svg", "raw", "cr2", "nef"),
    "Video": ("mp4", "mkv", "avi", "mov", "wmv", "webm", "m4v", "ts", "flv"),
    "Hudba": ("mp3", "flac", "wav", "ogg", "m4a", "aac", "opus", "wma"),
    "Dokumenty": ("pdf", "doc", "docx", "odt", "xls", "xlsx", "ods", "ppt", "pptx", "txt", "md", "epub", "csv"),
    "Archivy": ("zip", "rar", "7z", "tar", "gz", "xz", "bz2", "zst", "iso", "deb", "rpm"),
}


@dataclass
class Options:
    roots: list
    by_name: bool = False
    by_size: bool = True
    by_date: bool = False
    by_content: bool = True
    ignore_case: bool = True
    min_size: int = 1
    max_size: int = 0            # 0 = bez limitu
    extensions: tuple = ()       # prázdné = vše
    exclude: tuple = ()          # masky složek/souborů, např. node_modules
    hidden: bool = False
    follow_mounts: bool = True
    similar: int = -1            # >=0: hledání podobných obrázků (max. Hammingova vzdálenost)
    protected: tuple = ()        # chráněné složky – odtud se nikdy nemaže


@dataclass
class FileInfo:
    path: str
    size: int
    mtime: float
    inode: tuple = (0, 0)

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def folder(self):
        return os.path.dirname(self.path)


@dataclass
class Group:
    files: list
    size: int
    reason: str = ""

    @property
    def wasted(self):
        return self.size * (len(self.files) - 1)


class Cancelled(Exception):
    pass


_IEC = False


def set_units(iec):
    global _IEC
    _IEC = bool(iec)


def human(n):
    n = float(n)
    base = 1024.0 if _IEC else 1000.0
    names = ("B", "KiB", "MiB", "GiB", "TiB") if _IEC else ("B", "kB", "MB", "GB", "TB")
    for i, u in enumerate(names):
        if n < base or i == len(names) - 1:
            return f"{int(n)} B" if i == 0 else f"{n:.1f} {u}"
        n /= base


def _hash_file(path, partial=False, size=0):
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        if partial:
            h.update(f.read(PARTIAL))
            if size > 2 * PARTIAL:
                f.seek(size - PARTIAL)
                h.update(f.read(PARTIAL))
        else:
            while True:
                b = f.read(CHUNK)
                if not b:
                    break
                h.update(b)
    return h.digest()


def collect(opts, progress=None, cancelled=lambda: False):
    """Projde složky a vrátí seznam FileInfo (bez hardlinků na stejný inode)."""
    exts = tuple(e.lower().lstrip(".") for e in opts.extensions)
    seen, out = set(), []
    count = 0
    sysdirs = winutil.system_dirs() if WIN else ()
    for root in opts.roots:
        root = os.path.abspath(root)
        try:
            root_dev = os.stat(root).st_dev
        except OSError:
            continue
        devs = {root_dev}
        stack = [root]
        while stack:
            if cancelled():
                raise Cancelled
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        name = e.name
                        if not opts.hidden and (name.startswith(".") or (WIN and e.stat(
                                follow_symlinks=False).st_file_attributes & winutil.FILE_ATTRIBUTE_HIDDEN)):
                            continue
                        if any(fnmatch.fnmatch(name, m) for m in opts.exclude):
                            continue
                        if winutil.entry_is_link(e):
                            if WIN and opts.follow_mounts and os.path.ismount(e.path):
                                dev = os.stat(e.path).st_dev
                                if dev not in devs:         # disk připojený do složky, každý jen jednou
                                    devs.add(dev)
                                    stack.append(e.path)
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if WIN:
                                # systémové složky se přeskočí – smazání „duplicit“ by rozbilo Windows i programy
                                if name.lower() not in winutil.SYSTEM_NAMES and winutil.norm(e.path) not in sysdirs:
                                    stack.append(e.path)
                                continue
                            if not opts.follow_mounts and e.stat().st_dev != root_dev:
                                continue
                            stack.append(e.path)
                            continue
                        if not e.is_file(follow_symlinks=False):
                            continue
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if st.st_size < opts.min_size or (opts.max_size and st.st_size > opts.max_size):
                        continue
                    if exts and os.path.splitext(name)[1].lower().lstrip(".") not in exts:
                        continue
                    if WIN:
                        if winutil.is_cloud_only(st):
                            continue                        # soubor je jen na OneDrivu, čtení by ho stáhlo
                        try:
                            st = os.stat(e.path)            # scandir na Windows nezná číslo souboru (inode)
                        except OSError:
                            continue
                    key = (st.st_dev, st.st_ino)
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append(FileInfo(e.path, st.st_size, st.st_mtime, key))
                    count += 1
                    if progress and count % 500 == 0:
                        progress("Procházím soubory…", count, 0)
    return out


def is_protected(path, protected):
    if WIN:
        path, protected = winutil.norm(path), [winutil.norm(p) for p in protected]
    return any(path == p or path.startswith(p.rstrip(os.sep) + os.sep) for p in protected)


def find_duplicates(opts, progress=None, cancelled=lambda: False):
    if opts.similar >= 0:
        from .imagesim import find_similar
        return find_similar(opts, progress, cancelled)
    files = collect(opts, progress, cancelled)
    if progress:
        progress("Porovnávám…", len(files), 0)

    def meta_key(f):
        k = []
        if opts.by_name:
            k.append(f.name.lower() if opts.ignore_case else f.name)
        if opts.by_size or opts.by_content:
            k.append(f.size)
        if opts.by_date:
            k.append(int(f.mtime))
        return tuple(k)

    buckets = {}
    for f in files:
        buckets.setdefault(meta_key(f), []).append(f)
    cands = [b for b in buckets.values() if len(b) > 1]

    parts = []
    if opts.by_name: parts.append("název")
    if opts.by_size: parts.append("velikost")
    if opts.by_date: parts.append("datum")
    if opts.by_content: parts.append("obsah")
    reason = " + ".join(parts)

    groups = []
    if not opts.by_content:
        for b in cands:
            groups.append(Group(sorted(b, key=lambda f: f.path), b[0].size, reason))
    else:
        total = sum(len(b) for b in cands)
        done = 0
        for b in cands:
            stage = {}
            for f in b:
                if cancelled():
                    raise Cancelled
                try:
                    stage.setdefault(_hash_file(f.path, True, f.size), []).append(f)
                except OSError:
                    pass
            for sub in stage.values():
                if len(sub) < 2:
                    continue
                full = {}
                for f in sub:
                    if cancelled():
                        raise Cancelled
                    try:
                        full.setdefault(_hash_file(f.path), []).append(f)
                    except OSError:
                        pass
                    done += 1
                    if progress:
                        progress("Ověřuji obsah…", done, total)
                for same in full.values():
                    if len(same) > 1:
                        groups.append(Group(sorted(same, key=lambda f: f.path), same[0].size, reason))
    groups.sort(key=lambda g: g.wasted, reverse=True)
    return groups, len(files)


# ---------- akce ----------
def trash_path():
    return os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "Trash")


def move_to_trash(path):
    """Přesun do koše podle specifikace freedesktop.org (home koš), na Windows do systémového koše."""
    if WIN:
        return winutil.recycle(path)
    base = trash_path()
    files_d, info_d = os.path.join(base, "files"), os.path.join(base, "info")
    os.makedirs(files_d, exist_ok=True)
    os.makedirs(info_d, exist_ok=True)
    name = os.path.basename(path)
    target, i = name, 1
    while os.path.exists(os.path.join(files_d, target)) or os.path.exists(os.path.join(info_d, target + ".trashinfo")):
        i += 1
        target = f"{name}.{i}"
    info = ("[Trash Info]\nPath=%s\nDeletionDate=%s\n"
            % (urllib.parse.quote(os.path.abspath(path)), time.strftime("%Y-%m-%dT%H:%M:%S")))
    with open(os.path.join(info_d, target + ".trashinfo"), "w") as f:
        f.write(info)
    try:
        shutil.move(path, os.path.join(files_d, target))
    except Exception:
        os.remove(os.path.join(info_d, target + ".trashinfo"))
        raise


def apply_action(action, paths, keeper=None):
    """action: trash | delete | hardlink. Vrací (počet_ok, uvolněno_B, chyby)."""
    ok, freed, errors = 0, 0, []
    for p in paths:
        try:
            size = os.path.getsize(p)
            if action == "trash":
                move_to_trash(p)
            elif action == "delete":
                os.remove(p)
            elif action == "hardlink":
                if not keeper or os.stat(p).st_dev != os.stat(keeper).st_dev:
                    raise OSError("jiný souborový systém")
                tmp = p + ".cistic-tmp"
                os.link(keeper, tmp)
                os.replace(tmp, p)
            else:
                raise ValueError(action)
            ok += 1
            freed += size
        except Exception as e:
            errors.append(f"{p}: {e}")
    return ok, freed, errors


def auto_select(group, rule, protected=()):
    """Vrátí množinu cest k označení; jeden soubor v každé skupině vždy zůstane.
    Soubory v chráněných složkách se nikdy neoznačí."""
    fs = group.files
    prot = [f for f in fs if is_protected(f.path, protected)]
    if rule == "none":
        return set()
    if prot:
        return {f.path for f in fs if f not in prot}
    if rule == "newest":
        keep = max(fs, key=lambda f: (f.mtime, -len(f.path)))
    elif rule == "oldest":
        keep = min(fs, key=lambda f: (f.mtime, len(f.path)))
    elif rule == "shortest":
        keep = min(fs, key=lambda f: (len(f.path), f.path))
    elif rule == "largest":
        keep = max(fs, key=lambda f: (f.size, f.mtime))
    elif rule == "first":
        keep = fs[0]
    else:
        return set()
    return {f.path for f in fs if f is not keep}


def export_csv(groups, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["skupina", "název", "složka", "velikost_B", "změněno"])
        for i, g in enumerate(groups, 1):
            for f in g.files:
                w.writerow([i, f.name, f.folder, f.size, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.mtime))])
