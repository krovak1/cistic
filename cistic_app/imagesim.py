"""Hledání podobných obrázků (dHash). Načítání obrázků přes Qt, seskupování bez Qt."""
from . import core
from .i18n import tr as _

IMG_EXTS = ("jpg", "jpeg", "png", "bmp", "webp", "gif", "tif", "tiff")


def dhash(path):
    """64bitový rozdílový hash obrázku nebo None."""
    from PyQt6.QtCore import QSize, Qt
    from PyQt6.QtGui import QImage, QImageReader
    r = QImageReader(path)
    r.setAutoTransform(True)
    r.setScaledSize(QSize(9, 8))
    img = r.read()
    if img.isNull():
        r = QImageReader(path)
        r.setAutoTransform(True)
        img = r.read()
        if img.isNull():
            return None
    img = img.convertToFormat(QImage.Format.Format_Grayscale8)
    if img.width() != 9 or img.height() != 8:
        img = img.scaled(9, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (1 if img.pixelColor(x, y).red() > img.pixelColor(x + 1, y).red() else 0)
    return bits


def cluster(hashes, threshold):
    """hashes: {klíč: int64}. Vrací seznam skupin (seznamy klíčů) s Hammingovou vzdáleností <= threshold.
    Pigeonhole: při t+1 částech se každý pár do vzdálenosti t shoduje alespoň v jedné."""
    keys = list(hashes)
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    parts = threshold + 1
    width = 64 // parts
    for i in range(parts):
        shift = i * width
        mask = (1 << width) - 1 if i < parts - 1 else (1 << (64 - shift)) - 1
        buckets = {}
        for k in keys:
            buckets.setdefault((hashes[k] >> shift) & mask, []).append(k)
        for b in buckets.values():
            if len(b) < 2:
                continue
            for x in range(len(b)):
                hx = hashes[b[x]]
                for y in range(x + 1, len(b)):
                    if bin(hx ^ hashes[b[y]]).count("1") <= threshold:
                        ra, rb = find(b[x]), find(b[y])
                        if ra != rb:
                            parent[ra] = rb
    groups = {}
    for k in keys:
        groups.setdefault(find(k), []).append(k)
    return [g for g in groups.values() if len(g) > 1]


def find_similar(opts, progress=None, cancelled=lambda: False):
    o = core.Options(roots=opts.roots, min_size=max(opts.min_size, 1), max_size=opts.max_size,
                     extensions=IMG_EXTS, exclude=opts.exclude, hidden=opts.hidden,
                     follow_mounts=opts.follow_mounts)
    files = core.collect(o, progress, cancelled)
    by_path = {f.path: f for f in files}
    hashes = {}
    for i, f in enumerate(files):
        if cancelled():
            raise core.Cancelled
        h = dhash(f.path)
        if h is not None:
            hashes[f.path] = h
        if progress and i % 20 == 0:
            progress(_("Analyzuji obrázky…"), i, len(files))
    if progress:
        progress(_("Porovnávám…"), len(files), len(files))
    groups = []
    for g in cluster(hashes, max(0, min(opts.similar, 16))):
        fs = sorted((by_path[p] for p in g), key=lambda f: f.path)
        groups.append(core.Group(fs, min(f.size for f in fs), _("podobné obrázky")))
    groups.sort(key=lambda g: g.wasted, reverse=True)
    return groups, len(files)
