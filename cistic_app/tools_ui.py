"""Stránka Nástroje: správce spouštění a odinstalace aplikací."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QLineEdit, QTabWidget, QMessageBox, QHeaderView, QProgressBar, QCheckBox)

from . import core, store, sysmgr
from .i18n import tr as _
from .theme import icon
from .winutil import WIN
from .workers import Task


def _lbl(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


class StartupTab(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 10, 0, 0)
        v.addWidget(_lbl(_("Programy, které se spouštějí po přihlášení. Zrušením zaškrtnutí je vypnete (lze vrátit)."),
                         "Muted", True))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("Program"), _("Příkaz"), _("Zdroj")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setColumnWidth(0, 280)
        self.tree.itemChanged.connect(self.toggled)
        v.addWidget(self.tree, 1)
        b = QPushButton(" " + _("Obnovit"))
        b.setIcon(icon("search"))
        b.clicked.connect(self.refresh)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(b)
        v.addLayout(row)
        self.entries = []
        self.refresh()

    def refresh(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.entries = sysmgr.list_autostart()
        for i, e in enumerate(self.entries):
            it = QTreeWidgetItem(self.tree)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if e["enabled"] else Qt.CheckState.Unchecked)
            it.setText(0, e["name"])
            it.setText(1, e["exec"])
            it.setText(2, _("systém") if e["system"] else _("uživatel"))
            it.setToolTip(0, e["comment"] or e["path"])
            it.setData(0, Qt.ItemDataRole.UserRole, i)
        self.tree.blockSignals(False)

    def toggled(self, it, col):
        i = it.data(0, Qt.ItemDataRole.UserRole)
        if i is None:
            return
        try:
            sysmgr.set_autostart(self.entries[i], it.checkState(0) == Qt.CheckState.Checked)
            self.entries[i]["enabled"] = it.checkState(0) == Qt.CheckState.Checked
        except OSError as e:
            QMessageBox.warning(self, _("Spouštění"), str(e))
            self.refresh()


class AppsTab(QWidget):
    def __init__(self):
        super().__init__()
        self.pkgs = []
        self.task = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 10, 0, 0)
        self.info = _lbl(_("Nainstalované programy a aplikace z Microsoft Store. Odinstalaci provede odinstalátor programu.")
                         if WIN else _("Aplikace, které jste nainstalovali. Systémové balíčky se nezobrazují."), "Muted", True)
        v.addWidget(self.info)
        self.all_cb = QCheckBox(_("Zobrazit i součásti systému a aktualizace") if WIN else
                                _("Zobrazit všechny ručně nainstalované balíčky (včetně nástrojů a knihoven)"))
        self.all_cb.toggled.connect(lambda _on: self.load())
        v.addWidget(self.all_cb)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Hledat aplikaci…"))
        self.search.textChanged.connect(self.apply_filter)
        self.b_load = QPushButton(" " + _("Načíst seznam"))
        self.b_load.setIcon(icon("search"))
        self.b_load.clicked.connect(self.load)
        row.addWidget(self.search, 1)
        row.addWidget(self.b_load)
        v.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("Název"), _("Balíček"), _("Verze"), _("Velikost"),
                                   _("Vydavatel") if WIN else _("Popis"), _("Zdroj")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        h = self.tree.header()
        for i, m in enumerate(("I", "I", "C", "C", "S", "C")):
            h.setSectionResizeMode(i, {"I": QHeaderView.ResizeMode.Interactive, "C": QHeaderView.ResizeMode.ResizeToContents,
                                       "S": QHeaderView.ResizeMode.Stretch}[m])
        self.tree.setColumnWidth(0, 320 if WIN else 220)
        self.tree.setColumnHidden(1, WIN)
        self.tree.setColumnWidth(1, 160)
        v.addWidget(self.tree, 1)
        row2 = QHBoxLayout()
        self.status = _lbl("", "Muted")
        row2.addWidget(self.status, 1)
        self.b_rm = QPushButton(" " + _("Odinstalovat"))
        self.b_rm.setObjectName("Danger")
        self.b_rm.setIcon(icon("trash", "#ffffff"))
        self.b_rm.clicked.connect(self.remove)
        row2.addWidget(self.b_rm)
        v.addLayout(row2)
        if not sysmgr.backends():
            self.info.setText(_("Nebyl nalezen správce balíčků (apt, dnf, pacman, flatpak)."))
            self.b_load.setEnabled(False)

    def _busy(self, on, text=""):
        self.b_load.setEnabled(not on)
        self.b_rm.setEnabled(not on)
        self.bar.setVisible(on)
        if on:
            self.bar.setRange(0, 0)
        self.status.setText(text)

    def load(self):
        if self.task is not None and self.task.isRunning():
            return
        self._busy(True, _("Načítám seznam…"))
        allp = self.all_cb.isChecked()
        self.task = Task(lambda p, c: sysmgr.list_packages(allp))
        self.task.result.connect(self.loaded)
        self.task.start()

    def loaded(self, res):
        self._busy(False)
        if isinstance(res, Exception):
            self.status.setText(_("Chyba: {e}").format(e=res))
            return
        self.pkgs = res
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for i, p in enumerate(res):
            it = QTreeWidgetItem(self.tree)
            it.setText(0, p.get("title") or p["name"])
            it.setText(1, p["name"])
            it.setText(2, p["version"])
            it.setText(3, core.human(p["size"]) if p["size"] else "")
            it.setText(4, p["summary"])
            it.setText(5, {"windows": "Windows", "store": "Microsoft Store"}.get(p["backend"], p["backend"]))
            it.setTextAlignment(3, right)
            it.setData(0, Qt.ItemDataRole.UserRole, i)
        self.tree.setUpdatesEnabled(True)
        self.status.setText(_("Aplikací: {n}").format(n=len(res)))
        if self.search.text().strip():
            self.apply_filter(self.search.text())

    def apply_filter(self, text):
        t = text.lower().strip()
        self.tree.setUpdatesEnabled(False)
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            hide = bool(t) and not any(t in it.text(c).lower() for c in (0, 1, 4))
            if it.isHidden() != hide:
                it.setHidden(hide)
        self.tree.setUpdatesEnabled(True)

    def remove(self):
        it = self.tree.currentItem()
        if not it or self.busy():
            return
        pkg = self.pkgs[it.data(0, Qt.ItemDataRole.UserRole)]
        self._busy(True, _("Zjišťuji závislosti…"))
        self._pkg = pkg
        self.task = Task(lambda p, c: sysmgr.simulate_remove(pkg))
        self.task.result.connect(self.confirm_remove)
        self.task.start()

    def busy(self):
        return self.task is not None and self.task.isRunning()

    def confirm_remove(self, extra):
        self._busy(False)
        pkg = self._pkg
        if isinstance(extra, Exception):
            extra = []
        msg = _("Odinstalovat {n}?").format(n=pkg.get("title") or pkg["name"])
        if extra:
            msg += "\n\n" + _("Spolu s ním se odstraní i: {l}").format(
                l=", ".join(extra[:15]) + (" …" if len(extra) > 15 else ""))
        if pkg["backend"] == "windows":
            msg += "\n\n" + _("Otevře se odinstalátor programu. Windows se mohou zeptat na povolení.")
        elif pkg["backend"] not in ("flatpak", "store"):
            msg += "\n\n" + _("Vyžaduje heslo správce.")
        if QMessageBox.question(self, _("Aplikace"), msg) != QMessageBox.StandardButton.Yes:
            return
        self._busy(True, _("Odinstalovávám…"))
        self.task = Task(lambda p, c: sysmgr.uninstall(pkg))
        self.task.result.connect(self.removed)
        self.task.start()

    def removed(self, res):
        self._busy(False)
        if isinstance(res, Exception):
            QMessageBox.warning(self, _("Aplikace"), str(res))
            return
        ok, out = res
        if ok:
            store.add_history("uninstall", self._pkg["size"], 1, self._pkg["name"])
            QMessageBox.information(self, _("Aplikace"), _("Odinstalováno: {n}").format(n=self._pkg.get("title") or self._pkg["name"]))
            self.load()
        else:
            QMessageBox.warning(self, _("Aplikace"), _("Odinstalace se nezdařila.") + "\n\n" + out)


class ToolsPage(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.addWidget(_lbl(_("Nástroje"), "H1"))
        tabs = QTabWidget()
        tabs.addTab(StartupTab(), _("Spouštění"))
        tabs.addTab(AppsTab(), _("Aplikace"))
        v.addWidget(tabs, 1)
