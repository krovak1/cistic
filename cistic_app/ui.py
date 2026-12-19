"""Hlavní okno, hledání duplicit a výsledky (PyQt6)."""
import os
import sys
import time

from PyQt6.QtCore import Qt, QUrl, QSize, QTimer, QTranslator, QLibraryInfo
from PyQt6.QtGui import (QDesktopServices, QAction, QGuiApplication, QIcon, QPixmap, QImageReader,
                         QBrush, QColor, QShortcut, QKeySequence)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QGridLayout, QLabel, QPushButton,
    QListWidget, QCheckBox, QComboBox, QSpinBox, QLineEdit, QProgressBar, QStackedWidget, QScrollArea,
    QTreeWidget, QTreeWidgetItem, QFileDialog, QMessageBox, QMenu, QFrame, QHeaderView, QAbstractItemView,
    QSplitter, QPlainTextEdit, QDialog, QSystemTrayIcon,
)

from . import core, i18n, imagesim, store, theme
from .cleaner_ui import CleanerPage
from .config import VERSION, APP_NAME
from .disk_ui import DiskPage
from .i18n import tr as _
from .settings_ui import SettingsPage, HistoryPage
from .theme import T, icon
from .tools_ui import ToolsPage
from .winutil import WIN
from .workers import Task

UNITS = {"B": 1, "kB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3}


def presets():
    return [
        (_("Přesné kopie (velikost + obsah)"), dict(name=False, size=True, date=False, content=True)),
        (_("Stejný název + velikost + obsah"), dict(name=True, size=True, date=False, content=True)),
        (_("Stejný název a velikost (rychlé)"), dict(name=True, size=True, date=False, content=False)),
        (_("Jen stejná velikost (rychlé)"), dict(name=False, size=True, date=False, content=False)),
        (_("Jen stejný název (rychlé)"), dict(name=True, size=False, date=False, content=False)),
        (_("Název + velikost + datum (rychlé)"), dict(name=True, size=True, date=True, content=False)),
        (_("Podobné obrázky (vizuálně)"), dict(name=False, size=False, date=False, content=False, sim=True)),
    ]


def sim_levels():
    return [(_("Téměř identické"), 2), (_("Velmi podobné"), 5), (_("Podobné"), 8), (_("Volně podobné"), 11)]


def card(layout=None):
    f = QFrame()
    f.setObjectName("Card")
    if layout is not None:
        f.setLayout(layout)
    return f


def label(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


class ScanPage(QWidget):
    def __init__(self):
        super().__init__()
        self.on_start_cb = None
        self.on_stop_cb = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body = QWidget()
        sc.setWidget(body)
        outer.addWidget(sc)
        v = QVBoxLayout(body)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        v.addWidget(label(_("Duplicity"), "H1"))
        v.addWidget(label(_("Najde soubory se stejným názvem, velikostí, datem nebo přesně stejným obsahem – "
                            "i podobné obrázky."), "Muted", True))

        sl = QHBoxLayout()
        self.start = QPushButton(" " + _("Hledat duplicity"))
        self.start.setObjectName("Primary")
        self.start.setIcon(icon("play", "#ffffff"))
        self.start.setMinimumHeight(40)
        self.start.clicked.connect(self.on_start)
        self.stop = QPushButton(" " + _("Zastavit"))
        self.stop.setIcon(icon("stop"))
        self.stop.setMinimumHeight(40)
        self.stop.setEnabled(False)
        self.stop.clicked.connect(lambda: self.on_stop_cb and self.on_stop_cb())
        sl.addWidget(self.start)
        sl.addWidget(self.stop)
        sl.addStretch()
        v.addLayout(sl)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.status = label("", "Muted")
        v.addWidget(self.status)

        # složky
        fl = QVBoxLayout()
        fl.setContentsMargins(18, 16, 18, 16)
        fl.addWidget(label(_("Kde hledat"), "H2"))
        if WIN:
            fl.addWidget(label(_("Složky Windows a Program Files a soubory uložené jen na OneDrivu se přeskakují."), "Muted", True))
        self.folders = QListWidget()
        self.folders.setFixedHeight(100)
        self.folders.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        fl.addWidget(self.folders)
        row = QHBoxLayout()
        b1 = QPushButton(" " + _("Přidat složku"))
        b1.setIcon(icon("plus"))
        b1.clicked.connect(lambda: self.add_to(self.folders))
        b2 = QPushButton(" " + _("Odebrat"))
        b2.setIcon(icon("minus"))
        b2.clicked.connect(lambda: self.remove_from(self.folders))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch()
        fl.addLayout(row)
        v.addWidget(card(fl))

        # chráněné
        pl = QVBoxLayout()
        pl.setContentsMargins(18, 16, 18, 16)
        pl.addWidget(label(_("Chráněné složky (originály)"), "H2"))
        pl.addWidget(label(_("Soubory z těchto složek se nikdy neoznačí ke smazání. Duplicity se označí vždy jinde."),
                           "Muted", True))
        self.prot = QListWidget()
        self.prot.setFixedHeight(80)
        self.prot.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        pl.addWidget(self.prot)
        row = QHBoxLayout()
        b1 = QPushButton(" " + _("Přidat složku"))
        b1.setIcon(icon("shield"))
        b1.clicked.connect(lambda: self.add_to(self.prot, True))
        b2 = QPushButton(" " + _("Odebrat"))
        b2.setIcon(icon("minus"))
        b2.clicked.connect(lambda: self.remove_from(self.prot, True))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch()
        pl.addLayout(row)
        v.addWidget(card(pl))
        for p in store.get("protected") or []:
            if os.path.isdir(p):
                self.prot.addItem(p)

        # kritéria
        cl = QVBoxLayout()
        cl.setContentsMargins(18, 16, 18, 16)
        cl.addWidget(label(_("Co je duplicita"), "H2"))
        self.presets = presets()
        self.preset = QComboBox()
        for n, _p in self.presets:
            self.preset.addItem(n)
        self.preset.currentIndexChanged.connect(self.apply_preset)
        cl.addWidget(self.preset)
        g = QGridLayout()
        self.c_name = QCheckBox(_("Stejný název"))
        self.c_size = QCheckBox(_("Stejná velikost"))
        self.c_date = QCheckBox(_("Stejné datum změny"))
        self.c_content = QCheckBox(_("Stejný obsah (kontrolní součet)"))
        self.c_case = QCheckBox(_("Nerozlišovat velká/malá písmena v názvu"))
        self.c_case.setChecked(True)
        g.addWidget(self.c_name, 0, 0)
        g.addWidget(self.c_size, 0, 1)
        g.addWidget(self.c_date, 1, 0)
        g.addWidget(self.c_content, 1, 1)
        g.addWidget(self.c_case, 2, 0, 1, 2)
        cl.addLayout(g)
        self.sim_box = QWidget()
        sr = QHBoxLayout(self.sim_box)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.addWidget(QLabel(_("Podobnost")))
        self.sim = QComboBox()
        for n, val in sim_levels():
            self.sim.addItem(n, val)
        self.sim.setCurrentIndex(1)
        sr.addWidget(self.sim)
        sr.addStretch()
        cl.addWidget(self.sim_box)
        self.hint = label("", "Muted", True)
        cl.addWidget(self.hint)
        for c in (self.c_name, self.c_size, self.c_date, self.c_content):
            c.toggled.connect(self.update_hint)
        v.addWidget(card(cl))

        # filtry
        ll = QGridLayout()
        ll.setContentsMargins(18, 16, 18, 16)
        ll.setHorizontalSpacing(12)
        ll.setVerticalSpacing(10)
        ll.addWidget(label(_("Filtry"), "H2"), 0, 0, 1, 4)
        ll.addWidget(QLabel(_("Minimální velikost")), 1, 0)
        self.min_v, self.min_u = self._size_row(1, "kB", ll, 1)
        ll.addWidget(QLabel(_("Maximální velikost (0 = bez limitu)")), 2, 0)
        self.max_v, self.max_u = self._size_row(0, "MB", ll, 2)
        ll.addWidget(QLabel(_("Typ souborů")), 3, 0)
        self.kind = QComboBox()
        self.kind.addItem(_("Všechny"))
        self.cat_names = list(core.CATEGORIES)
        for k in self.cat_names:
            self.kind.addItem(_(k))
        self.kind.addItem(_("Vlastní přípony…"))
        self.kind.currentIndexChanged.connect(lambda i: self.ext.setEnabled(i == self.kind.count() - 1))
        ll.addWidget(self.kind, 3, 1, 1, 3)
        self.ext = QLineEdit()
        self.ext.setPlaceholderText(_("např. jpg, png, pdf"))
        self.ext.setEnabled(False)
        ll.addWidget(self.ext, 4, 1, 1, 3)
        ll.addWidget(QLabel(_("Vynechat (masky)")), 5, 0)
        self.excl = QLineEdit()
        self.excl.setPlaceholderText("node_modules, *.tmp, .git")
        ll.addWidget(self.excl, 5, 1, 1, 3)
        self.hidden = QCheckBox(_("Prohledávat i skryté soubory a složky"))
        ll.addWidget(self.hidden, 6, 0, 1, 4)
        self.mounts = QCheckBox(_("Procházet i jiné připojené disky uvnitř složky"))
        self.mounts.setChecked(True)
        ll.addWidget(self.mounts, 7, 0, 1, 4)
        ll.setColumnStretch(1, 1)
        v.addWidget(card(ll))
        v.addStretch()
        self.apply_preset(0)

    def _size_row(self, val, unit, grid, row):
        sp = QSpinBox()
        sp.setRange(0, 1000000)
        sp.setValue(val)
        cb = QComboBox()
        cb.addItems(list(UNITS))
        cb.setCurrentText(unit)
        grid.addWidget(sp, row, 1)
        grid.addWidget(cb, row, 2)
        return sp, cb

    def is_sim(self):
        return bool(self.presets[self.preset.currentIndex()][1].get("sim"))

    def apply_preset(self, i):
        p = self.presets[i][1]
        self.c_name.setChecked(p["name"])
        self.c_size.setChecked(p["size"])
        self.c_date.setChecked(p["date"])
        self.c_content.setChecked(p["content"])
        sim = bool(p.get("sim"))
        for c in (self.c_name, self.c_size, self.c_date, self.c_content, self.c_case):
            c.setEnabled(not sim)
        self.sim_box.setVisible(sim)
        self.update_hint()

    def update_hint(self):
        if self.is_sim():
            self.hint.setText(_("Najde stejné fotky v jiné velikosti, kvalitě nebo formátu. "
                                "Před smazáním zkontrolujte náhled."))
        elif self.c_content.isChecked():
            self.hint.setText(_("Obsah se porovnává až u souborů se shodnou velikostí – je to přesné a rychlé."))
        else:
            self.hint.setText(_("Bez kontroly obsahu jde o odhad podle metadat. Před smazáním zkontrolujte výsledky."))

    def add_to(self, lst, protected=False):
        d = QFileDialog.getExistingDirectory(self, _("Vyberte složku"), os.path.expanduser("~"))
        d = os.path.normpath(d) if d else ""
        if d and d not in self.paths(lst):
            lst.addItem(d)
            if protected:
                store.put("protected", self.paths(lst))

    def remove_from(self, lst, protected=False):
        for it in lst.selectedItems():
            lst.takeItem(lst.row(it))
        if protected:
            store.put("protected", self.paths(lst))

    @staticmethod
    def paths(lst):
        return [lst.item(i).text() for i in range(lst.count())]

    def set_paths(self, ps):
        self.folders.clear()
        for p in ps:
            if os.path.isdir(p):
                self.folders.addItem(os.path.abspath(p))

    def options(self):
        if not self.paths(self.folders):
            QMessageBox.information(self, APP_NAME, _("Přidejte alespoň jednu složku."))
            return None
        sim = self.is_sim()
        if not sim and not (self.c_name.isChecked() or self.c_size.isChecked() or self.c_date.isChecked()
                            or self.c_content.isChecked()):
            QMessageBox.information(self, APP_NAME, _("Zvolte alespoň jedno kritérium."))
            return None
        i = self.kind.currentIndex()
        if i == 0:
            exts = ()
        elif i == self.kind.count() - 1:
            exts = tuple(x.strip() for x in self.ext.text().replace(";", ",").split(",") if x.strip())
        else:
            exts = core.CATEGORIES[self.cat_names[i - 1]]
        excl = tuple(x.strip() for x in self.excl.text().split(",") if x.strip())
        return core.Options(
            roots=self.paths(self.folders), by_name=self.c_name.isChecked(), by_size=self.c_size.isChecked(),
            by_date=self.c_date.isChecked(), by_content=self.c_content.isChecked(),
            ignore_case=self.c_case.isChecked(),
            min_size=self.min_v.value() * UNITS[self.min_u.currentText()],
            max_size=self.max_v.value() * UNITS[self.max_u.currentText()],
            extensions=exts, exclude=excl, hidden=self.hidden.isChecked(),
            follow_mounts=self.mounts.isChecked(),
            similar=self.sim.currentData() if sim else -1,
            protected=tuple(self.paths(self.prot)))

    def on_start(self):
        o = self.options()
        if o and self.on_start_cb:
            self.on_start_cb(o)

    def set_running(self, running):
        self.start.setEnabled(not running)
        self.stop.setEnabled(running)
        self.bar.setVisible(running)
        if running:
            self.bar.setRange(0, 0)

    def on_progress(self, msg, a, b):
        if b:
            self.bar.setRange(0, b)
            self.bar.setValue(a)
            self.status.setText(f"{msg} {a} / {b}")
        else:
            self.bar.setRange(0, 0)
            self.status.setText(f"{msg} {a}")


class ReviewDialog(QDialog):
    """Přehled: co zůstane a co se odstraní."""

    def __init__(self, parent, title, plan, action_label, size, confirm=True, warn=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(820, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        n = sum(len(r) for _g, _k, r in plan)
        v.addWidget(label(title, "H2"))
        v.addWidget(label(_("{n} souborů ve {g} skupinách · uvolní {s}").format(n=n, g=len(plan), s=core.human(size)),
                          "Muted"))
        if warn:
            v.addWidget(label(warn, None, True))
        tree = QTreeWidget()
        tree.setHeaderLabels([_("Soubor"), _("Akce")])
        tree.setAlternatingRowColors(True)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for gi, keep, rem in plan:
            top = QTreeWidgetItem(tree)
            top.setText(0, _("Skupina {n}").format(n=gi))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            for p in keep:
                it = QTreeWidgetItem(top)
                it.setText(0, p)
                it.setText(1, _("Ponechat"))
                it.setForeground(1, QBrush(QColor(T["ok"])))
            for p in rem:
                it = QTreeWidgetItem(top)
                it.setText(0, p)
                it.setText(1, action_label)
                it.setForeground(1, QBrush(QColor(T["danger"])))
            top.setExpanded(True)
        v.addWidget(tree, 1)
        row = QHBoxLayout()
        row.addStretch()
        if confirm:
            no = QPushButton(_("Zrušit"))
            no.clicked.connect(self.reject)
            ok = QPushButton(" " + _("Potvrdit a provést"))
            ok.setObjectName("Primary")
            ok.setIcon(icon("check", "#ffffff"))
            ok.clicked.connect(self.accept)
            row.addWidget(no)
            row.addWidget(ok)
        else:
            c = QPushButton(_("Zavřít"))
            c.clicked.connect(self.accept)
            row.addWidget(c)
        v.addLayout(row)


class ResultsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.groups = []
        self.total = 0
        self.prot = ()
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(12)
        v.addWidget(label(_("Výsledky duplicit"), "H1"))
        hero = QHBoxLayout()
        hero.setContentsMargins(20, 14, 20, 14)
        self.big = label("–", "Big")
        self.summary = label(_("Zatím nic nenalezeno. Spusťte hledání na stránce Duplicity."), "Muted", True)
        hero.addWidget(self.big)
        hero.addSpacing(12)
        hero.addWidget(self.summary, 1)
        hf = QFrame()
        hf.setObjectName("Hero")
        hf.setLayout(hero)
        v.addWidget(hf)

        tb = QHBoxLayout()
        self.sel_btn = QPushButton(" " + _("Označit"))
        self.sel_btn.setIcon(icon("check"))
        m = QMenu(self)
        for text, rule in ((_("Ponechat nejnovější (označit ostatní)"), "newest"),
                           (_("Ponechat nejstarší (označit ostatní)"), "oldest"),
                           (_("Ponechat největší soubor"), "largest"),
                           (_("Ponechat nejkratší cestu"), "shortest"),
                           (_("Ponechat první ze seznamu"), "first")):
            a = QAction(text, self)
            a.triggered.connect(lambda _c=False, r=rule: self.auto(r))
            m.addAction(a)
        m.addSeparator()
        a = QAction(_("Zrušit označení"), self)
        a.triggered.connect(lambda: self.auto("none"))
        m.addAction(a)
        self.sel_btn.setMenu(m)
        self.b_review = QPushButton(" " + _("Přehled označení"))
        self.b_review.setIcon(icon("eye"))
        self.b_review.clicked.connect(self.review)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(_("Filtrovat podle názvu nebo cesty…"))
        self.filter.textChanged.connect(self.apply_filter)
        tb.addWidget(self.sel_btn)
        tb.addWidget(self.b_review)
        tb.addWidget(self.filter, 1)
        v.addLayout(tb)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels([_("Název"), _("Složka"), _("Velikost"), _("Změněno")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setColumnWidth(0, 260)
        self.tree.itemChanged.connect(self.update_sel)
        self.tree.itemDoubleClicked.connect(self.open_item)
        self.tree.currentItemChanged.connect(lambda cur, prev: self.show_preview(
            cur.data(0, Qt.ItemDataRole.UserRole) if cur else None))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.ctx)

        # náhled
        pv = QVBoxLayout()
        pv.setContentsMargins(14, 14, 14, 14)
        pv.addWidget(label(_("Náhled"), "H3"))
        self.img = QLabel()
        self.img.setObjectName("Preview")
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setMinimumSize(240, 200)
        self.img.setVisible(False)
        pv.addWidget(self.img)
        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setVisible(False)
        pv.addWidget(self.txt, 1)
        self.info = label(_("Vyberte soubor v seznamu."), "Muted", True)
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop)
        pv.addWidget(self.info)
        pv.addStretch()
        pcard = card(pv)
        pcard.setMinimumWidth(260)
        sp = QSplitter(Qt.Orientation.Horizontal)
        sp.addWidget(self.tree)
        sp.addWidget(pcard)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 1)
        v.addWidget(sp, 1)

        bt = QHBoxLayout()
        self.sel_lbl = label(_("Nic není označeno"), "Muted")
        bt.addWidget(self.sel_lbl, 1)
        self.b_csv = QPushButton(" " + _("Export CSV"))
        self.b_csv.setIcon(icon("export"))
        self.b_csv.clicked.connect(self.export)
        self.b_link = QPushButton(" " + _("Nahradit hardlinkem"))
        self.b_link.setIcon(icon("link"))
        self.b_link.setToolTip(_("Označené soubory se nahradí odkazem na ponechaný – místo se uvolní, cesty zůstanou."))
        self.b_link.clicked.connect(lambda: self.act("hardlink"))
        self.b_del = QPushButton(" " + _("Smazat natrvalo"))
        self.b_del.setObjectName("Danger")
        self.b_del.setIcon(icon("trash", "#ffffff"))
        self.b_del.clicked.connect(lambda: self.act("delete"))
        self.b_trash = QPushButton(" " + _("Do koše"))
        self.b_trash.setObjectName("Primary")
        self.b_trash.setIcon(icon("trash", "#ffffff"))
        self.b_trash.clicked.connect(lambda: self.act("trash"))
        for b in (self.b_csv, self.b_link, self.b_del, self.b_trash):
            bt.addWidget(b)
        v.addLayout(bt)
        self.update_sel()

    # --- data
    def set_groups(self, groups, total, protected=()):
        self.groups = groups
        self.total = total
        self.prot = tuple(protected)
        self.rebuild()

    def rebuild(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.tree.setUpdatesEnabled(False)
        for n, g in enumerate(self.groups, 1):
            top = QTreeWidgetItem(self.tree)
            top.setText(0, _("Skupina {n} · {c}× · {s} · zbytečně {w}").format(
                n=n, c=len(g.files), s=core.human(g.size), w=core.human(g.wasted)))
            top.setFirstColumnSpanned(True)
            f0 = top.font(0)
            f0.setBold(True)
            top.setFont(0, f0)
            for f in g.files:
                it = QTreeWidgetItem(top)
                locked = core.is_protected(f.path, self.prot)
                if locked:
                    it.setText(0, "🔒 " + f.name)
                    it.setToolTip(0, _("Chráněná složka – soubor se nesmaže.") + "\n" + f.path)
                else:
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.CheckState.Unchecked)
                    it.setText(0, f.name)
                    it.setToolTip(0, f.path)
                it.setText(1, f.folder)
                it.setText(2, core.human(f.size))
                it.setText(3, time.strftime("%d.%m.%Y %H:%M", time.localtime(f.mtime)))
                it.setData(0, Qt.ItemDataRole.UserRole, f.path)
                it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            top.setExpanded(True)
        self.tree.setUpdatesEnabled(True)
        self.tree.blockSignals(False)
        wasted = sum(g.wasted for g in self.groups)
        files = sum(len(g.files) for g in self.groups)
        if self.groups:
            self.big.setText(core.human(wasted))
            self.summary.setText(_("zbytečně zabírají duplicity · {g} skupin, {f} souborů (prohledáno {t} souborů)").format(
                g=len(self.groups), f=files, t=self.total))
        else:
            self.big.setText("0 B")
            self.summary.setText(_("Žádné duplicity nenalezeny (prohledáno {t} souborů).").format(t=self.total))
        self.show_preview(None)
        self.update_sel()

    def checked_paths(self):
        out = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                c = top.child(j)
                if c.checkState(0) == Qt.CheckState.Checked:
                    out.append(c.data(0, Qt.ItemDataRole.UserRole))
        return out

    def auto(self, rule):
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            sel = core.auto_select(self.groups[i], rule, self.prot)
            for j in range(top.childCount()):
                c = top.child(j)
                if not (c.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                    continue
                on = c.data(0, Qt.ItemDataRole.UserRole) in sel
                c.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        self.update_sel()

    def update_sel(self, *_a):
        paths = set(self.checked_paths())
        size = sum(f.size for g in self.groups for f in g.files if f.path in paths)
        self.sel_lbl.setText(_("Označeno {n} souborů · uvolní {s}").format(n=len(paths), s=core.human(size))
                             if paths else _("Nic není označeno"))
        for b in (self.b_link, self.b_del, self.b_trash, self.b_review):
            b.setEnabled(bool(paths))

    def apply_filter(self, text):
        t = text.lower().strip()
        self.tree.setUpdatesEnabled(False)
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            vis = False
            for j in range(top.childCount()):
                c = top.child(j)
                hit = not t or t in c.text(0).lower() or t in c.text(1).lower()
                if c.isHidden() == hit:
                    c.setHidden(not hit)
                vis |= hit
            if top.isHidden() == vis:
                top.setHidden(not vis)
        self.tree.setUpdatesEnabled(True)

    # --- náhled
    def show_preview(self, path):
        self.img.setVisible(False)
        self.txt.setVisible(False)
        self.img.clear()
        self.txt.clear()
        if not path or not os.path.exists(path):
            self.info.setText(_("Vyberte soubor v seznamu."))
            return
        st = os.stat(path)
        info = f"{path}\n{core.human(st.st_size)} · {time.strftime('%d.%m.%Y %H:%M', time.localtime(st.st_mtime))}"
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        if ext in imagesim.IMG_EXTS + ("svg",):
            rd = QImageReader(path)
            rd.setAutoTransform(True)
            sz = rd.size()
            if sz.isValid():
                info += f"\n{sz.width()} × {sz.height()} px"
                sz.scale(280, 220, Qt.AspectRatioMode.KeepAspectRatio)
                rd.setScaledSize(sz)
            img = rd.read()
            if not img.isNull():
                self.img.setPixmap(QPixmap.fromImage(img))
                self.img.setVisible(True)
        elif st.st_size > 0:
            try:
                with open(path, "rb") as f:
                    data = f.read(4000)
                if b"\0" not in data:
                    self.txt.setPlainText(data.decode("utf-8", "replace"))
                    self.txt.setVisible(True)
            except OSError:
                pass
        self.info.setText(info)

    # --- akce
    def open_item(self, it, _col=0):
        p = it.data(0, Qt.ItemDataRole.UserRole)
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def ctx(self, pos):
        it = self.tree.itemAt(pos)
        if not it or not it.data(0, Qt.ItemDataRole.UserRole):
            return
        p = it.data(0, Qt.ItemDataRole.UserRole)
        m = QMenu(self)
        a1 = m.addAction(_("Otevřít soubor"))
        a2 = m.addAction(_("Otevřít složku"))
        a3 = m.addAction(_("Kopírovat cestu"))
        r = m.exec(self.tree.viewport().mapToGlobal(pos))
        if r == a1:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        elif r == a2:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(p)))
        elif r == a3:
            QGuiApplication.clipboard().setText(p)

    def plan(self):
        sel = {p for p in self.checked_paths() if not core.is_protected(p, self.prot)}
        todo, keepers, plan, skipped, size = [], {}, [], 0, 0
        for gi, g in enumerate(self.groups, 1):
            mine = [f for f in g.files if f.path in sel]
            if not mine:
                continue
            rest = [f.path for f in g.files if f.path not in sel]
            if not rest:
                skipped += 1
                continue
            for f in mine:
                todo.append(f.path)
                keepers[f.path] = rest[0]
                size += f.size
            plan.append((gi, rest, [f.path for f in mine]))
        return todo, keepers, plan, skipped, size

    def review(self):
        todo, keepers, plan, skipped, size = self.plan()
        if todo:
            ReviewDialog(self, _("Přehled označení"), plan, _("Odstranit"), size, confirm=False).exec()

    def act(self, action):
        todo, keepers, plan, skipped, size = self.plan()
        if not todo:
            QMessageBox.warning(self, APP_NAME, _("V každé skupině musí zůstat alespoň jeden soubor neoznačený."))
            return
        label_ = {"trash": _("Do koše"), "delete": _("Smazat natrvalo"), "hardlink": _("Nahradit hardlinkem")}[action]
        warn = ""
        if skipped:
            warn += _("{n} skupin přeskočeno – měly označené všechny soubory.").format(n=skipped) + "\n"
        if action == "delete":
            warn += _("Tuto akci nelze vrátit.")
        if not ReviewDialog(self, label_, plan, label_, size, True, warn.strip()).exec():
            return
        ok = freed = 0
        errs = []
        if action == "hardlink":
            for p in todo:
                o, f, e = core.apply_action("hardlink", [p], keepers[p])
                ok += o
                freed += f
                errs += e
        else:
            ok, freed, errs = core.apply_action(action, todo)
        if action == "hardlink":
            done = {p for p in todo if os.path.exists(p) and os.path.samefile(p, keepers[p])}
        else:
            done = {p for p in todo if not os.path.exists(p)}
        for g in self.groups:
            g.files = [f for f in g.files if f.path not in done]
        self.groups = [g for g in self.groups if len(g.files) > 1]
        self.rebuild()
        if ok:
            store.add_history("duplicates", freed, ok, label_)
        text = _("Hotovo: {n} souborů, uvolněno {s}.").format(n=ok, s=core.human(freed))
        if errs:
            text += "\n\n" + _("Chyby ({n}):").format(n=len(errs)) + "\n" + "\n".join(errs[:8])
        QMessageBox.information(self, APP_NAME, text)

    def export(self):
        if not self.groups:
            return
        p, _f = QFileDialog.getSaveFileName(self, _("Export CSV"), os.path.expanduser("~/duplicity.csv"), "CSV (*.csv)")
        if p:
            core.export_csv(self.groups, p)


class AboutPage(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(14)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.app_pixmap(72))
        head.addWidget(logo)
        col = QVBoxLayout()
        col.addWidget(label(APP_NAME, "H1"))
        col.addWidget(label(_("čistič a hledač duplicit") + f" · {_('Verze')} {VERSION} · GPL-3.0-or-later", "Muted"))
        head.addSpacing(10)
        head.addLayout(col)
        head.addStretch()
        v.addLayout(head)
        feats = (
            _("Úklid: koš, dočasné soubory, miniatury, cache prohlížečů a aplikací, zbytky aktualizací Windows") if WIN else
            _("Úklid: koš, dočasné soubory, miniatury, cache prohlížečů a aplikací, logy, cache balíčků"),
            _("Jednoduchý režim jedním klikem a pokročilý režim s výběrem položek"),
            _("Mapa disku a největší soubory"),
            _("Duplicity podle názvu, velikosti, data i obsahu; podobné obrázky; chráněné složky; náhled"),
            _("Správce spouštění a odinstalace aplikací"),
            _("Plánované čištění na pozadí a historie"),
            _("Systémové položky se mažou jen po povolení správce, běžící prohlížeč se přeskočí") if WIN else
            _("Systémové položky se mažou přes pkexec, běžící prohlížeč se přeskočí"),
        )
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.setSpacing(8)
        l.addWidget(label(_("Co umím"), "H2"))
        for f in feats:
            l.addWidget(label("•  " + f, None, True))
        v.addWidget(card(l))
        k = QVBoxLayout()
        k.setContentsMargins(18, 16, 18, 16)
        k.setSpacing(6)
        k.addWidget(label(_("Klávesové zkratky"), "H2"))
        for keys, what in (("Ctrl+1 … Ctrl+8", _("přepínání stránek")), ("F5", _("spustí analýzu nebo hledání")),
                           ("Ctrl+Q", _("ukončí aplikaci"))):
            k.addWidget(label(f"<b>{keys}</b>  —  {what}", None, True))
        v.addWidget(card(k))
        v.addStretch()


class Toast(QLabel):
    """Nenápadné oznámení v rohu okna."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.hide()
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.hide)

    def show_text(self, text, ms=4000):
        self.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._t.start(ms)

    def reposition(self):
        p = self.parentWidget()
        if p is not None:
            self.move(p.width() - self.width() - 28, p.height() - self.height() - 28)


class MainWindow(QMainWindow):
    def __init__(self, folders=None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 800)
        cfg = store.load()
        self.worker = None
        self.tray = None
        self._quitting = False
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 18, 14, 14)
        sv.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.app_pixmap(38))
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        bcol.addWidget(label(APP_NAME, "Brand"))
        bcol.addWidget(label(_("čistič a hledač duplicit"), "BrandSub"))
        brand.addSpacing(6)
        brand.addLayout(bcol)
        brand.addStretch()
        sv.addLayout(brand)
        sv.addSpacing(18)
        self.stack = QStackedWidget()
        self.cleaner = CleanerPage()
        self.scan = ScanPage()
        self.results = ResultsPage()
        self.disk = DiskPage()
        self.tools = ToolsPage()
        self.history = HistoryPage()
        self.settings = SettingsPage()
        self.about = AboutPage()
        self.nav = []
        self.index = {}
        pages = (("clean", _("Úklid"), "shield", self.cleaner), ("dupes", _("Duplicity"), "search", self.scan),
                 ("results", _("Výsledky duplicit"), "dup", self.results), ("disk", _("Disk"), "pie", self.disk),
                 ("tools", _("Nástroje"), "tools", self.tools), ("history", _("Historie"), "clock", self.history),
                 ("settings", _("Nastavení"), "settings", self.settings), ("about", _("O aplikaci"), "info", self.about))
        for i, (key, t, ic, page) in enumerate(pages):
            b = QPushButton("  " + t)
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            b.setToolTip(f"{t}  (Ctrl+{i + 1})")
            b.clicked.connect(lambda _c=False, k=i: self.go(k))
            sv.addWidget(b)
            self.nav.append((b, ic))
            self.index[key] = i
            self.stack.addWidget(page)
        sv.addStretch()
        sv.addWidget(label(_("Vzhled"), "BrandSub"))
        self.theme_cb = QComboBox()
        for k, n in theme.THEME_NAMES.items():
            self.theme_cb.addItem(_(n), k)
        self.theme_cb.setCurrentIndex(max(0, self.theme_cb.findData(cfg["theme"])))
        self.theme_cb.currentIndexChanged.connect(self.change_theme)
        sv.addWidget(self.theme_cb)
        sv.addWidget(label(f"v{VERSION}", "Version"))
        h.addWidget(side)
        h.addWidget(self.stack, 1)

        self.scan.on_start_cb = self.start_scan
        self.scan.on_stop_cb = lambda: self.worker and self.worker.cancel()
        self.results_title = _("Výsledky duplicit")
        self.cleaner.analyzed.connect(self.on_analyzed)
        self.settings.tray_changed.connect(self.apply_tray)
        saved = cfg["folders"]
        self.scan.set_paths(folders or saved or [os.path.expanduser("~")])
        self.apply_theme(cfg["theme"])
        self.go(0)
        self.apply_tray()
        self.toast = Toast(root)
        self.cleaner.cleaned.connect(lambda freed: self.toast.show_text(
            "✓  " + _("Hotovo – uvolněno {s}.").format(s=core.human(freed)) + (
                "\n" + _("Přeskočeno {n} souborů, které právě používá jiný program.").format(n=self.cleaner.skipped)
                if self.cleaner.skipped else "")))
        for i in range(len(self.nav)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self).activated.connect(lambda k=i: self.go(k))
        QShortcut(QKeySequence("F5"), self).activated.connect(self.run_current)
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.quit_app)
        for w_ in self.findChildren(QPushButton):
            w_.setCursor(Qt.CursorShape.PointingHandCursor)
        for w_ in self.findChildren(QComboBox):
            w_.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(980, 640)
        geo = cfg.get("geometry")
        if geo and len(geo) == 3:
            self.resize(int(geo[0]), int(geo[1]))
            if geo[2]:
                self.showMaximized()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "toast"):
            self.toast.reposition()

    def run_current(self):
        cur = self.stack.currentIndex()
        if cur == self.index["clean"]:
            self.cleaner.analyze()
        elif cur == self.index["dupes"]:
            self.scan.on_start()
        elif cur == self.index["disk"]:
            self.disk.scan()
        elif cur == self.index["tools"]:
            pass

    def go(self, i):
        self.stack.setCurrentIndex(i)
        for k, (b, _ic) in enumerate(self.nav):
            b.setChecked(k == i)
        self.refresh_icons()

    def refresh_icons(self):
        for k, (b, ic) in enumerate(self.nav):
            b.setIcon(icon(ic, T["accent"] if b.isChecked() else T["muted"]))

    def change_theme(self):
        k = self.theme_cb.currentData()
        store.put("theme", k)
        self.apply_theme(k)

    def apply_theme(self, k):
        theme.set_theme(k)
        QApplication.instance().setStyleSheet(theme.stylesheet())
        self.refresh_icons()
        if WIN:
            from . import winutil
            winutil.dark_titlebar(self.winId(), k == "dark")

    # --- hledání duplicit
    def start_scan(self, opts):
        store.put("folders", self.scan.paths(self.scan.folders))
        self.scan.set_running(True)
        self.scan.status.setText(_("Spouštím…"))
        self.opts = opts
        self.worker = Task(lambda p, c: core.find_duplicates(opts, p, c))
        self.worker.progress.connect(self.scan.on_progress)
        self.worker.result.connect(self.scan_done)
        self.worker.start()

    def scan_done(self, res):
        self.scan.set_running(False)
        if isinstance(res, core.Cancelled):
            self.scan.status.setText(_("Hledání zastaveno."))
            return
        if isinstance(res, Exception):
            self.scan.status.setText(_("Chyba: {e}").format(e=res))
            return
        groups, total = res
        self.scan.status.setText(_("Hotovo – {n} skupin duplicit.").format(n=len(groups)))
        self.results.set_groups(groups, total, self.opts.protected)
        self.nav[self.index["results"]][0].setText("  " + self.results_title + (f" ({len(groups)})" if groups else ""))
        self.go(self.index["results"])

    # --- tray
    def make_icon(self):
        return QIcon.fromTheme("cistic", theme.app_icon())

    def apply_tray(self):
        cfg = store.load()
        app = QApplication.instance()
        if cfg["tray"] and QSystemTrayIcon.isSystemTrayAvailable():
            if self.tray is None:
                self.tray = QSystemTrayIcon(self.make_icon(), self)
                m = QMenu()
                a_open = QAction(_("Otevřít Čistič"), self)
                a_open.triggered.connect(self.show_window)
                a_an = QAction(_("Analyzovat"), self)
                a_an.triggered.connect(self.tray_analyze)
                a_quit = QAction(_("Konec"), self)
                a_quit.triggered.connect(self.quit_app)
                for a in (a_open, a_an):
                    m.addAction(a)
                m.addSeparator()
                m.addAction(a_quit)
                self._tray_menu = m
                self.tray.setContextMenu(m)
                self.tray.activated.connect(self.tray_activated)
            self.tray.setToolTip(APP_NAME)
            self.tray.show()
        elif self.tray is not None:
            self.tray.hide()
        visible = self.tray is not None and self.tray.isVisible()
        app.setQuitOnLastWindowClosed(not (visible and cfg["close_to_tray"]))

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def tray_analyze(self):
        self.show_window()
        self.go(0)
        self.cleaner.analyze()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show_window()

    def on_analyzed(self, size):
        if self.tray is not None:
            self.tray.setToolTip(_("{app} – lze uvolnit {s}").format(app=APP_NAME, s=core.human(size)))

    def quit_app(self):
        self._quitting = True
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, e):
        cfg = store.load()
        if (not self._quitting and self.tray is not None and self.tray.isVisible() and cfg["close_to_tray"]):
            self.hide()
            e.ignore()
            return
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        g = self.normalGeometry() if self.isMaximized() else self.geometry()
        store.put("geometry", [g.width(), g.height(), self.isMaximized()])
        super().closeEvent(e)


def report_crash(tp, val, tb):
    """Neošetřená chyba v obsluze okna by jinak PyQt6 celou aplikaci ukončila."""
    import traceback
    text = "".join(traceback.format_exception(tp, val, tb))
    if sys.stderr is not None:
        print(text, file=sys.stderr)
    try:
        os.makedirs(store.data_dir(), exist_ok=True)
        with open(os.path.join(store.data_dir(), "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + VERSION + "\n" + text + "\n")
    except OSError:
        pass
    if QApplication.activeModalWidget() is None:
        QMessageBox.critical(None, APP_NAME, _("Chyba: {e}").format(e=val))


def main(folders=None, minimized=False):
    sys.excepthook = report_crash
    store.migrate()
    cfg = store.load()
    i18n.set_language(i18n.detect(cfg["lang"]))
    core.set_units(cfg["units"] == "iec")
    if WIN:
        from . import winutil
        winutil.set_app_id()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("cistic")
    qt_tr = QTranslator(app)         # tlačítka Ano/Ne v dialozích podle jazyka aplikace
    if qt_tr.load("qtbase_" + i18n.language(), QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt_tr)
    app.setDesktopFileName("cistic")
    w = MainWindow(folders)
    w.setWindowIcon(w.make_icon())
    hidden = (minimized or cfg["start_hidden"]) and w.tray is not None and w.tray.isVisible()
    if not hidden:
        w.show()
    return app.exec()
