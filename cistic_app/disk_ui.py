"""Stránka Disk: mapa disku (treemap), složky a největší soubory."""
import os
import time

from PyQt6.QtCore import Qt, QRectF, QUrl, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QFont, QDesktopServices, QPen
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QProgressBar, QFileDialog, QTabWidget, QMessageBox, QHeaderView,
                             QAbstractItemView)

from . import core, disk, store
from .i18n import tr as _
from .theme import icon, qc
from .workers import Task

PALETTE = ["#14b8a6", "#0ea5e9", "#8b5cf6", "#ec4899", "#f59e0b", "#22c55e", "#ef4444", "#6366f1"]


def _lbl(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


class Treemap(QWidget):
    entered = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.node = None
        self.rects = []
        self.setMouseTracking(True)
        self.setMinimumHeight(320)

    def set_node(self, node):
        self.node = node
        self.relayout()
        self.update()

    def relayout(self):
        self.rects = []
        if not self.node or not self.node.children:
            return
        kids = self.node.children
        shown, rest = kids[:60], kids[60:]
        items = [(c.size, c) for c in shown]
        if rest:
            other = disk.Node(_("(další položky)"), self.node.path, sum(c.size for c in rest), False,
                              self.node, True)
            items.append((other.size, other))
        r = self.rect()
        self.rects = [(QRectF(x + 1, y + 1, max(w - 2, 0), max(h - 2, 0)), n)
                      for x, y, w, h, n in disk.squarify(items, 0, 0, r.width(), r.height())]

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qc("surface"))
        if not self.node:
            p.setPen(qc("muted"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, _("Vyberte složku a klikněte na Skenovat."))
            return
        font = QFont(self.font())
        for i, (r, n) in enumerate(self.rects):
            col = QColor(PALETTE[i % len(PALETTE)])
            col.setAlpha(235 if n.is_dir else 150)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(r, 6, 6)
            if r.width() > 70 and r.height() > 34:
                p.setPen(QPen(QColor("#ffffff")))
                font.setBold(True)
                font.setPointSize(9)
                p.setFont(font)
                label = os.path.basename(n.name.rstrip(os.sep)) or n.name
                fm = p.fontMetrics()
                p.drawText(QRectF(r.x() + 8, r.y() + 6, r.width() - 16, 18), Qt.AlignmentFlag.AlignLeft,
                           fm.elidedText(label, Qt.TextElideMode.ElideRight, int(r.width() - 16)))
                font.setBold(False)
                p.setFont(font)
                p.drawText(QRectF(r.x() + 8, r.y() + 24, r.width() - 16, 18), Qt.AlignmentFlag.AlignLeft,
                           core.human(n.size))

    def _hit(self, pos):
        for r, n in self.rects:
            if r.contains(pos.x(), pos.y()):
                return n
        return None

    def mouseMoveEvent(self, e):
        n = self._hit(e.position())
        if n:
            self.setToolTip(f"{n.path if not n.virtual else n.name}\n{core.human(n.size)}")
            self.setCursor(Qt.CursorShape.PointingHandCursor if n.is_dir and n.children
                           else Qt.CursorShape.ArrowCursor)
        else:
            self.setToolTip("")

    def mousePressEvent(self, e):
        n = self._hit(e.position())
        if n and e.button() == Qt.MouseButton.LeftButton and n.is_dir and n.children:
            self.entered.emit(n)
        elif n and e.button() == Qt.MouseButton.RightButton and not n.virtual:
            QDesktopServices.openUrl(QUrl.fromLocalFile(n.path if n.is_dir else os.path.dirname(n.path)))


class DiskPage(QWidget):
    def __init__(self):
        super().__init__()
        self.root = None
        self.cur = None
        self.task = None
        self.nodes = []
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(12)
        v.addWidget(_lbl(_("Disk"), "H1"))
        v.addWidget(_lbl(_("Zjistěte, co zabírá místo: mapa disku, složky a největší soubory."), "Muted"))
        row = QHBoxLayout()
        self.b_scan = QPushButton(" " + _("Skenovat"))
        self.b_scan.setObjectName("Primary")
        self.b_scan.setIcon(icon("search", "#ffffff"))
        self.b_scan.setMinimumHeight(40)
        self.b_scan.clicked.connect(self.scan)
        self.b_stop = QPushButton(" " + _("Zastavit"))
        self.b_stop.setIcon(icon("stop"))
        self.b_stop.setMinimumHeight(40)
        self.b_stop.setEnabled(False)
        self.b_stop.clicked.connect(lambda: self.task and self.task.cancel())
        self.b_dir = QPushButton(" " + _("Změnit složku"))
        self.b_dir.setIcon(icon("folder"))
        self.b_dir.setMinimumHeight(40)
        self.b_dir.clicked.connect(self.pick)
        self.path_lbl = _lbl(os.path.expanduser("~"), "H3")
        row.addWidget(self.b_scan)
        row.addWidget(self.b_stop)
        row.addWidget(self.b_dir)
        row.addSpacing(10)
        row.addWidget(self.path_lbl, 1)
        v.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.status = _lbl("", "Muted")
        v.addWidget(self.status)

        self.tabs = QTabWidget()
        v.addWidget(self.tabs, 1)
        # mapa
        mp = QWidget()
        ml = QVBoxLayout(mp)
        ml.setContentsMargins(0, 8, 0, 0)
        nav = QHBoxLayout()
        self.b_up = QPushButton(" " + _("Nahoru"))
        self.b_up.setIcon(icon("up"))
        self.b_up.setEnabled(False)
        self.b_up.clicked.connect(self.up)
        self.crumb = _lbl("", "Muted")
        nav.addWidget(self.b_up)
        nav.addWidget(self.crumb, 1)
        nav.addWidget(_lbl(_("Klik = vstoupit, pravé tlačítko = otevřít ve správci souborů"), "Muted"))
        ml.addLayout(nav)
        self.map = Treemap()
        self.map.entered.connect(self.enter)
        ml.addWidget(self.map, 1)
        self.tabs.addTab(mp, _("Mapa disku"))
        # složky
        self.ftree = QTreeWidget()
        self.ftree.setHeaderLabels([_("Název"), _("Velikost"), _("Podíl")])
        self.ftree.setAlternatingRowColors(True)
        fh = self.ftree.header()
        fh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        fh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        fh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.ftree.itemExpanded.connect(self.expand)
        self.ftree.itemDoubleClicked.connect(lambda it, c: self.open_path(self._node(it)))
        self.tabs.addTab(self.ftree, _("Složky"))
        # největší soubory
        bp = QWidget()
        bl = QVBoxLayout(bp)
        bl.setContentsMargins(0, 8, 0, 0)
        self.big = QTreeWidget()
        self.big.setColumnCount(4)
        self.big.setHeaderLabels([_("Název"), _("Složka"), _("Velikost"), _("Změněno")])
        self.big.setAlternatingRowColors(True)
        self.big.setRootIsDecorated(False)
        self.big.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        bh = self.big.header()
        bh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        bh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        bh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        bh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.big.setColumnWidth(0, 300)
        self.big.itemDoubleClicked.connect(lambda it, c: QDesktopServices.openUrl(
            QUrl.fromLocalFile(it.data(0, Qt.ItemDataRole.UserRole))))
        bl.addWidget(self.big, 1)
        br = QHBoxLayout()
        br.addStretch()
        b1 = QPushButton(" " + _("Otevřít složku"))
        b1.setIcon(icon("external"))
        b1.clicked.connect(self.open_big_folder)
        b2 = QPushButton(" " + _("Do koše"))
        b2.setObjectName("Danger")
        b2.setIcon(icon("trash", "#ffffff"))
        b2.clicked.connect(self.trash_big)
        br.addWidget(b1)
        br.addWidget(b2)
        bl.addLayout(br)
        self.tabs.addTab(bp, _("Největší soubory"))

    # --- skenování
    def pick(self):
        d = QFileDialog.getExistingDirectory(self, _("Vyberte složku"), self.path_lbl.text() or os.path.expanduser("~"))
        if d:
            self.path_lbl.setText(os.path.normpath(d))

    def scan(self):
        path = self.path_lbl.text()
        if not os.path.isdir(path):
            return
        self.b_scan.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.status.setText(_("Skenuji…"))
        self.task = Task(lambda p, c: disk.scan(path, p, c))
        self.task.progress.connect(lambda m, a, b: self.status.setText(_("Skenuji… {n} souborů").format(n=a)))
        self.task.result.connect(self.scanned)
        self.task.start()

    def scanned(self, res):
        self.b_scan.setEnabled(True)
        self.b_stop.setEnabled(False)
        self.bar.setVisible(False)
        if isinstance(res, Exception):
            self.status.setText(_("Chyba: {e}").format(e=res))
            return
        self.root, top = res
        self.status.setText(_("Hotovo – celkem {s}.").format(s=core.human(self.root.size)))
        self.show_node(self.root)
        self.fill_folders()
        self.fill_big(top)

    def show_node(self, node):
        self.cur = node
        self.map.set_node(node)
        self.crumb.setText(f"{node.path}  ·  {core.human(node.size)}")
        self.b_up.setEnabled(node.parent is not None)

    def enter(self, node):
        self.show_node(node)

    def up(self):
        if self.cur and self.cur.parent:
            self.show_node(self.cur.parent)

    # --- složky
    def _add(self, parent_item, node, total):
        it = QTreeWidgetItem(parent_item)
        it.setText(0, os.path.basename(node.name.rstrip(os.sep)) or node.name)
        it.setText(1, core.human(node.size))
        it.setText(2, f"{node.size * 100 / total:.1f} %" if total else "")
        it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it.setData(0, Qt.ItemDataRole.UserRole, len(self.nodes))     # položky stromu nejdou použít jako klíč slovníku
        self.nodes.append(node)
        if node.is_dir and node.children:
            QTreeWidgetItem(it).setText(0, "…")
        return it

    def _node(self, it):
        i = it.data(0, Qt.ItemDataRole.UserRole)
        return self.nodes[i] if i is not None else None

    def fill_folders(self):
        self.ftree.clear()
        self.nodes = []
        total = self.root.size
        for c in self.root.children:
            self._add(self.ftree, c, total)

    def expand(self, it):
        node = self._node(it)
        if not node or it.childCount() != 1 or it.child(0).text(0) != "…":
            return
        it.takeChild(0)
        total = self.root.size
        for c in node.children[:300]:
            self._add(it, c, total)

    def open_path(self, node):
        if node and not node.virtual:
            QDesktopServices.openUrl(QUrl.fromLocalFile(node.path if node.is_dir else os.path.dirname(node.path)))

    # --- velké soubory
    def fill_big(self, top):
        self.big.clear()
        for size, path, mt in top:
            it = QTreeWidgetItem(self.big)
            it.setText(0, os.path.basename(path))
            it.setText(1, os.path.dirname(path))
            it.setText(2, core.human(size))
            it.setText(3, time.strftime("%d.%m.%Y %H:%M", time.localtime(mt)))
            it.setData(0, Qt.ItemDataRole.UserRole, path)
            it.setToolTip(0, path)
            it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def open_big_folder(self):
        for it in self.big.selectedItems()[:1]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(it.data(0, Qt.ItemDataRole.UserRole))))

    def trash_big(self):
        its = self.big.selectedItems()
        if not its:
            return
        paths = [i.data(0, Qt.ItemDataRole.UserRole) for i in its]
        size = sum(os.path.getsize(p) for p in paths if os.path.exists(p))
        if QMessageBox.question(self, _("Disk"), _("Přesunout do koše: {n} souborů ({s})?").format(
                n=len(paths), s=core.human(size))) != QMessageBox.StandardButton.Yes:
            return
        ok, freed, errs = core.apply_action("trash", paths)
        if ok:
            store.add_history("trash", freed, ok, _("Velké soubory"))
        for it in its:
            if not os.path.exists(it.data(0, Qt.ItemDataRole.UserRole)):
                self.big.takeTopLevelItem(self.big.indexOfTopLevelItem(it))
        text = _("Hotovo: {n} souborů, uvolněno {s}.").format(n=ok, s=core.human(freed))
        if errs:
            text += "\n\n" + "\n".join(errs[:6])
        QMessageBox.information(self, _("Disk"), text)
