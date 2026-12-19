"""Stránky Nastavení a Historie."""
import os
import time

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QCheckBox, QComboBox, QListWidget, QFileDialog, QMessageBox,
                             QInputDialog, QFrame, QScrollArea, QHeaderView, QSpinBox)

from . import core, schedule, store
from .i18n import tr as _
from .theme import icon
from .winutil import WIN, norm


def _lbl(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


def _card(layout):
    f = QFrame()
    f.setObjectName("Card")
    f.setLayout(layout)
    return f


class SettingsPage(QWidget):
    tray_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        cfg = store.load()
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
        v.addWidget(_lbl(_("Nastavení"), "H1"))

        # jazyk
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Jazyk"), "H2"))
        self.lang = QComboBox()
        for code, name in (("auto", _("Podle systému")), ("cs", "Čeština"), ("en", "English")):
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg["lang"])))
        self.lang.currentIndexChanged.connect(self.set_lang)
        l.addWidget(self.lang)
        self.lang_note = _lbl("", "Muted", True)
        l.addWidget(self.lang_note)
        v.addWidget(_card(l))

        # čištění a zobrazení
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Čištění a zobrazení"), "H2"))
        self.confirm = QCheckBox(_("Před čištěním zobrazit potvrzení"))
        self.confirm.setChecked(bool(cfg["confirm"]))
        self.confirm.toggled.connect(lambda on: store.put("confirm", bool(on)))
        l.addWidget(self.confirm)
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Dočasné soubory mazat starší než (dnů)")))
        self.tmpd = QSpinBox()
        self.tmpd.setRange(1, 365)
        self.tmpd.setValue(int(cfg["tmp_days"]))
        self.tmpd.valueChanged.connect(lambda n: store.put("tmp_days", int(n)))
        row.addWidget(self.tmpd)
        row.addStretch()
        l.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Jednotky velikosti")))
        self.units = QComboBox()
        self.units.addItem(_("kB, MB, GB (1000)"), "si")
        self.units.addItem(_("KiB, MiB, GiB (1024)"), "iec")
        self.units.setCurrentIndex(max(0, self.units.findData(cfg["units"])))
        self.units.currentIndexChanged.connect(self.set_units)
        row.addWidget(self.units)
        row.addStretch()
        l.addLayout(row)
        v.addWidget(_card(l))

        # spouštění
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Spouštění"), "H2"))
        self.autostart = QCheckBox(_("Spouštět po přihlášení (do systémové lišty)"))
        self.autostart.setChecked(schedule.autostart_enabled())
        self.autostart.toggled.connect(self.set_autostart)
        self.hidden_start = QCheckBox(_("Při spuštění neotevírat okno, jen ikonu v liště"))
        self.hidden_start.setChecked(bool(cfg["start_hidden"]))
        self.hidden_start.toggled.connect(lambda on: store.put("start_hidden", bool(on)))
        l.addWidget(self.autostart)
        l.addWidget(self.hidden_start)
        v.addWidget(_card(l))

        # tray
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Systémová lišta"), "H2"))
        self.tray = QCheckBox(_("Zobrazit ikonu v systémové liště"))
        self.tray.setChecked(bool(cfg["tray"]))
        self.close_tray = QCheckBox(_("Zavřením okna aplikaci jen skrýt do lišty"))
        self.close_tray.setChecked(bool(cfg["close_to_tray"]))
        self.close_tray.setEnabled(self.tray.isChecked())
        self.tray.toggled.connect(self.save_tray)
        self.close_tray.toggled.connect(self.save_tray)
        l.addWidget(self.tray)
        l.addWidget(self.close_tray)
        v.addWidget(_card(l))

        # plán
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Plánované čištění"), "H2"))
        l.addWidget(_lbl(_("Na pozadí vyčistí jen bezpečné položky a pošle oznámení. Používá Plánovač úloh Windows.") if WIN else
                         _("Na pozadí vyčistí jen bezpečné položky a pošle oznámení. Používá uživatelský systemd timer."),
                         "Muted", True))
        row = QHBoxLayout()
        self.sched = QCheckBox(_("Pravidelně čistit"))
        self.sched.setChecked(bool(cfg["schedule"].get("enabled")))
        self.interval = QComboBox()
        for code, name in (("daily", _("denně")), ("weekly", _("jednou týdně")), ("monthly", _("jednou měsíčně"))):
            self.interval.addItem(name, code)
        self.interval.setCurrentIndex(max(0, self.interval.findData(cfg["schedule"].get("interval", "weekly"))))
        self.sched.toggled.connect(self.save_sched)
        self.interval.currentIndexChanged.connect(self.save_sched)
        row.addWidget(self.sched)
        row.addWidget(self.interval)
        row.addStretch()
        l.addLayout(row)
        self.sched_note = _lbl("", "Muted", True)
        l.addWidget(self.sched_note)
        v.addWidget(_card(l))

        # vlastní pravidla
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Vlastní pravidla čištění"), "H2"))
        l.addWidget(_lbl(_("Složky v domovském adresáři, jejichž obsah chcete umět čistit (např. Stažené starší než 30 dnů). "
                           "Objeví se v Čističi ve skupině Vlastní pravidla."), "Muted", True))
        self.rules = QListWidget()
        self.rules.setFixedHeight(110)
        l.addWidget(self.rules)
        row = QHBoxLayout()
        b1 = QPushButton(" " + _("Přidat složku"))
        b1.setIcon(icon("plus"))
        b1.clicked.connect(self.add_rule)
        b2 = QPushButton(" " + _("Odebrat"))
        b2.setIcon(icon("minus"))
        b2.clicked.connect(self.del_rule)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch()
        l.addLayout(row)
        v.addWidget(_card(l))

        # vyloučené cesty
        l = QVBoxLayout()
        l.setContentsMargins(18, 16, 18, 16)
        l.addWidget(_lbl(_("Vyloučené složky"), "H2"))
        l.addWidget(_lbl(_("Čistič z těchto složek nikdy nic nesmaže, ani když je uvnitř nějaká položka k čištění."),
                         "Muted", True))
        self.excl = QListWidget()
        self.excl.setFixedHeight(90)
        l.addWidget(self.excl)
        row = QHBoxLayout()
        b1 = QPushButton(" " + _("Přidat složku"))
        b1.setIcon(icon("plus"))
        b1.clicked.connect(self.add_excl)
        b2 = QPushButton(" " + _("Odebrat"))
        b2.setIcon(icon("minus"))
        b2.clicked.connect(self.del_excl)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch()
        l.addLayout(row)
        v.addWidget(_card(l))
        v.addStretch()
        self.load_rules()
        self.load_excl()

    def set_units(self):
        store.put("units", self.units.currentData())
        core.set_units(self.units.currentData() == "iec")

    def set_autostart(self, on):
        try:
            schedule.set_autostart(bool(on))
        except OSError as e:
            QMessageBox.warning(self, _("Nastavení"), str(e))

    def load_excl(self):
        self.excl.clear()
        for p in store.get("exclude_paths") or []:
            self.excl.addItem(p)

    def add_excl(self):
        d = QFileDialog.getExistingDirectory(self, _("Vyberte složku"), os.path.expanduser("~"))
        if d:
            d = os.path.normpath(d)
            lst = store.get("exclude_paths") or []
            if d not in lst:
                lst.append(d)
                store.put("exclude_paths", lst)
                self.load_excl()

    def del_excl(self):
        row = self.excl.currentRow()
        lst = store.get("exclude_paths") or []
        if 0 <= row < len(lst):
            lst.pop(row)
            store.put("exclude_paths", lst)
            self.load_excl()

    def set_lang(self):
        store.put("lang", self.lang.currentData())
        self.lang_note.setText(_("Změna jazyka se projeví po restartu aplikace."))

    def save_tray(self):
        self.close_tray.setEnabled(self.tray.isChecked())
        cfg = store.load()
        cfg["tray"] = self.tray.isChecked()
        cfg["close_to_tray"] = self.tray.isChecked() and self.close_tray.isChecked()
        store.save(cfg)
        self.tray_changed.emit()

    def save_sched(self, *_a):
        cfg = store.load()
        was = bool(cfg["schedule"].get("enabled"))
        cfg["schedule"] = {"enabled": self.sched.isChecked(), "interval": self.interval.currentData()}
        store.save(cfg)
        if not self.sched.isChecked() and not was:
            return
        if self.sched.isChecked():
            ok, out = schedule.enable(self.interval.currentData())
        else:
            ok, out = schedule.disable()
        self.sched_note.setText(_("Plán je zapnutý.") if ok and self.sched.isChecked() else
                                (_("Plán je vypnutý.") if ok else (
                                    _("Nepodařilo se nastavit Plánovač úloh: {e}") if WIN else
                                    _("Nepodařilo se nastavit systemd timer: {e}")).format(e=out)))

    def load_rules(self):
        self.rules.clear()
        for r in store.get("custom_rules") or []:
            days = int(r.get("days", 0) or 0)
            self.rules.addItem(r["path"] + (("  ·  " + _("starší než {d} dnů").format(d=days)) if days else
                                            "  ·  " + _("vše")))

    def add_rule(self):
        d = QFileDialog.getExistingDirectory(self, _("Vyberte složku"), os.path.expanduser("~"))
        if not d:
            return
        home = os.path.expanduser("~")
        if not norm(os.path.abspath(d)).startswith(norm(home) + os.sep):
            QMessageBox.warning(self, _("Nastavení"), _("Pravidlo musí být uvnitř vaší domovské složky."))
            return
        days, ok = QInputDialog.getInt(self, _("Nastavení"), _("Mazat jen soubory starší než (dnů, 0 = všechny):"), 30, 0, 3650)
        if not ok:
            return
        rules = store.get("custom_rules") or []
        rules.append({"path": os.path.abspath(d), "days": days})
        store.put("custom_rules", rules)
        self.load_rules()

    def del_rule(self):
        row = self.rules.currentRow()
        rules = store.get("custom_rules") or []
        if 0 <= row < len(rules):
            rules.pop(row)
            store.put("custom_rules", rules)
            self.load_rules()


class HistoryPage(QWidget):
    KINDS = {"clean": "Čištění", "duplicates": "Duplicity", "trash": "Koš", "uninstall": "Odinstalace"}

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(12)
        v.addWidget(_lbl(_("Historie"), "H1"))
        hero = QHBoxLayout()
        hero.setContentsMargins(20, 14, 20, 14)
        self.big = _lbl("0 B", "Big")
        self.sub = _lbl("", "Muted", True)
        left = QVBoxLayout()
        left.addWidget(self.big)
        left.addWidget(self.sub)
        hero.addLayout(left, 1)
        hf = QFrame()
        hf.setObjectName("Hero")
        hf.setLayout(hero)
        v.addWidget(hf)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("Datum"), _("Akce"), _("Uvolněno"), _("Souborů"), _("Podrobnosti")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        h = self.tree.header()
        for i in (0, 1, 2, 3):
            h.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.tree, 1)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton(" " + _("Vymazat historii"))
        b.setIcon(icon("trash"))
        b.clicked.connect(self.clear)
        row.addWidget(b)
        v.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        hist = store.read_history()
        self.tree.clear()
        total = 0
        for r in hist:
            it = QTreeWidgetItem(self.tree)
            kind = _(self.KINDS.get(r["kind"], r["kind"]))
            if r.get("source") == "scheduled":
                kind += " (" + _("plán") + ")"
            it.setText(0, time.strftime("%d.%m.%Y %H:%M", time.localtime(r["ts"])))
            it.setText(1, kind)
            it.setText(2, core.human(r["freed"]))
            it.setText(3, str(r["files"]))
            it.setText(4, r.get("details", ""))
            it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if r["kind"] != "uninstall":
                total += r["freed"]
        self.big.setText(core.human(total))
        self.sub.setText(_("celkem uvolněno · {n} záznamů").format(n=len(hist)))

    def clear(self):
        if QMessageBox.question(self, _("Historie"), _("Opravdu vymazat celou historii?")) == QMessageBox.StandardButton.Yes:
            store.clear_history()
            self.refresh()
