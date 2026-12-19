"""Skenování využití disku a rozložení treemapy. Bez Qt."""
import heapq
import os

from . import winutil
from .i18n import tr as _
from .winutil import WIN


class Node:
    __slots__ = ("name", "path", "size", "is_dir", "children", "parent", "virtual")

    def __init__(self, name, path, size=0, is_dir=False, parent=None, virtual=False):
        self.name, self.path, self.size, self.is_dir = name, path, size, is_dir
        self.children, self.parent, self.virtual = [], parent, virtual


def scan(root, progress=None, cancelled=lambda: False, big=1_000_000, top_n=300):
    """Vrátí (kořen Node, [(velikost, cesta, mtime)] největších souborů)."""
    root = os.path.abspath(root)
    heap, counter = [], [0]
    try:
        dev = os.stat(root).st_dev
    except OSError:
        dev = None

    def walk(path, name, parent):
        node = Node(name, path, 0, True, parent)
        small = 0
        try:
            it = os.scandir(path)
        except OSError:
            return node
        with it:
            for e in it:
                if cancelled():
                    break
                try:
                    if winutil.entry_is_link(e):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        if not WIN and dev is not None and st.st_dev != dev:
                            continue
                        node.children.append(walk(e.path, e.name, node))
                    elif e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        if WIN and winutil.is_cloud_only(st):
                            continue                # na disku nezabírá nic
                        size = st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size
                        counter[0] += 1
                        if progress and counter[0] % 2000 == 0:
                            progress(path, counter[0], 0)
                        if size >= big:
                            node.children.append(Node(e.name, e.path, size, False, node))
                        else:
                            small += size
                        if st.st_size >= big:
                            item = (st.st_size, e.path, st.st_mtime)
                            if len(heap) < top_n:
                                heapq.heappush(heap, item)
                            elif item > heap[0]:
                                heapq.heapreplace(heap, item)
                except OSError:
                    continue
        if small:
            node.children.append(Node(_("(menší soubory)"), path, small, False, node, True))
        node.size = sum(c.size for c in node.children)
        node.children.sort(key=lambda c: -c.size)
        return node

    tree = walk(root, root, None)
    return tree, sorted(heap, reverse=True)


def squarify(items, x, y, w, h):
    """items: [(hodnota, objekt)] seřazené sestupně. Vrací [(x, y, w, h, objekt)]."""
    items = [(v, o) for v, o in items if v > 0]
    total = sum(v for v, _o in items)
    if not items or w <= 0 or h <= 0 or total <= 0:
        return []
    k = w * h / total
    items = [(v * k, o) for v, o in items]
    out = []

    def worst(row, side):
        s = sum(v for v, _o in row)
        return max(side * side * max(v for v, _o in row) / (s * s), s * s / (side * side * min(v for v, _o in row)))

    while items:
        side = min(w, h)
        row = [items.pop(0)]
        while items and worst(row + [items[0]], side) <= worst(row, side):
            row.append(items.pop(0))
        s = sum(v for v, _o in row)
        if w >= h:
            cw = s / h
            cy = y
            for v, o in row:
                ch = v / cw
                out.append((x, cy, cw, ch, o))
                cy += ch
            x += cw
            w -= cw
        else:
            rh = s / w
            cx = x
            for v, o in row:
                cw2 = v / rh
                out.append((cx, y, cw2, rh, o))
                cx += cw2
            y += rh
            h -= rh
    return out
