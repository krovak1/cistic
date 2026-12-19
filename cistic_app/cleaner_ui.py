"""Stránka Čistič (PyQt6): jednoduchý režim pro běžné uživatele + pokročilý se stromem položek."""
import html
import os
import shutil
import time

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QProgressBar, QFrame, QMessageBox, QHeaderView,
                             QAbstractItemView, QCheckBox, QLineEdit)

from . import cleaner, core, store
from .config import APP_NAME
from .i18n import tr as _
from .theme import T, icon
from .winutil import WIN
from .workers import Task


def _lbl(text, obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    l.setWordWrap(wrap)
    return l


class CleanerPage(QWidget):
    analyzed = pyqtSignal(object)      # bajtů k uvolnění z bezpečných položek
    cleaned = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.items = cleaner.items()
        self.by_id = {i.id: i for i in self.items}
        self.an = {}
        self.skipped = 0
        self.checked = {i.id: i.default for i in self.items}
        self.task = None
        self.bfu = bool(store.get("bfu"))
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(_lbl(_("Úklid"), "H1"))
        top.addStretch()
        self.adv = QCheckBox(_("Pokročilý režim"))
        self.adv.setChecked(not self.bfu)
        self.adv.toggled.connect(self.set_mode)
        top.addWidget(self.adv)
        v.addLayout(top)
        self.subtitle = _lbl("", "Muted", True)
        v.addWidget(self.subtitle)

        bt = QHBoxLayout()
        self.b_an = QPushButton(" " + _("Analyzovat"))
        self.b_an.setObjectName("Primary")
        self.b_an.setIcon(icon("search", "#ffffff"))
        self.b_an.setMinimumHeight(40)
        self.b_an.clicked.connect(self.analyze)
        self.b_clean = QPushButton(" " + _("Vyčistit"))
        self.b_clean.setObjectName("Danger")
        self.b_clean.setIcon(icon("trash", "#ffffff"))
        self.b_clean.setMinimumHeight(40)
        self.b_clean.setEnabled(False)
        self.b_clean.clicked.connect(self.clean_selected)
        bt.addWidget(self.b_an)
        bt.addWidget(self.b_clean)
        bt.addStretch()
        v.addLayout(bt)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.status = _lbl("", "Muted")
        v.addWidget(self.status)

        hero = QHBoxLayout()
        hero.setContentsMargins(20, 14, 20, 14)
        self.caption = _lbl(_("Lze uvolnit").upper(), "Caption")
        self.big = _lbl("–", "Big")
        self.sub = _lbl(_("Klikněte na Analyzovat a zjistíte, kolik místa lze uvolnit."), "Muted", True)
        left = QVBoxLayout()
        left.setSpacing(2)
        left.addWidget(self.caption)
        left.addWidget(self.big)
        left.addWidget(self.sub)
        hero.addLayout(left, 1)
        right = QVBoxLayout()
        self.disk_lbl = _lbl("", "Muted")
        self.disk = QProgressBar()
        self.disk.setRange(0, 100)
        self.disk.setFixedWidth(240)
        right.addWidget(self.disk_lbl)
        right.addWidget(self.disk)
        hero.addLayout(right)
        hf = QFrame()
        hf.setObjectName("Hero")
        hf.setLayout(hero)
        v.addWidget(hf)

        # jednoduchý režim
        sl = QVBoxLayout()
        sl.setContentsMargins(18, 16, 18, 16)
        sl.addWidget(_lbl(_("Co se vyčistí"), "H2"))
        self.simple_list = _lbl("", None, True)
        self.simple_list.setTextFormat(Qt.TextFormat.RichText)
        sl.addWidget(self.simple_list)
        sl.addWidget(_lbl(_("Čistí se jen bezpečné věci. Vaše dokumenty, fotky ani hesla se nesmažou."), "Muted", True))
        self.simple = QFrame()
        self.simple.setObjectName("Card")
        self.simple.setLayout(sl)
        v.addWidget(self.simple)
        self.filler = QWidget()
        v.addWidget(self.filler, 1)

        # pokročilý režim
        self.adv_bar = QWidget()
        ab = QHBoxLayout(self.adv_bar)
        ab.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Hledat položku…"))
        self.search.textChanged.connect(lambda _t: self.apply_tree_filter())
        ab.addWidget(self.search, 1)
        self.hide_empty = QCheckBox(_("Skrýt prázdné"))
        self.hide_empty.setChecked(bool(store.get("hide_empty")))
        self.hide_empty.toggled.connect(self.on_hide_empty)
        ab.addWidget(self.hide_empty)
        for text, fn in ((_("Doporučené"), lambda: self.preset("rec")), (_("Vybrat vše"), lambda: self.preset("all")),
                         (_("Zrušit výběr"), lambda: self.preset("none")),
                         (_("Rozbalit"), lambda: self.tree.expandAll()), (_("Sbalit"), lambda: self.tree.collapseAll())):
            b = QPushButton(text)
            b.setObjectName("Ghost")
            b.clicked.connect(lambda _c=False, f=fn: f())
            ab.addWidget(b)
        v.addWidget(self.adv_bar)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([_("Co vyčistit"), _("Velikost"), ""])
        self.tree.setIndentation(18)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, 130)
        self.tree.setColumnWidth(2, 110)
        self.tree.itemChanged.connect(self.on_item_changed)
        v.addWidget(self.tree, 1)

        self.build_tree()
        self.apply_mode()
        self.refresh_disk()

    # ----- režimy
    def set_mode(self, advanced):
        self.bfu = not advanced
        store.put("bfu", self.bfu)
        self.apply_mode()
        self.update_total()

    @staticmethod
    def greeting():
        h = time.localtime().tm_hour
        return _("Dobré ráno") if 4 <= h < 10 else (_("Dobrý den") if 10 <= h < 18 else _("Dobrý večer"))

    def apply_mode(self):
        self.simple.setVisible(self.bfu)
        self.adv_bar.setVisible(not self.bfu)
        self.filler.setVisible(self.bfu)
        self.tree.setVisible(not self.bfu)
        self.subtitle.setText(_("{g}! Uvolněte místo na disku jedním klikem.").format(g=self.greeting()) if self.bfu else
                              _("Vyberte, co vyčistit. Položky jsou seřazené od největší."))
        self.b_clean.setText(" " + (_("Vyčistit vše bezpečně") if self.bfu else _("Vyčistit označené")))

    # ----- strom
    def build_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        for g in cleaner.GROUPS:
            its = [i for i in self.items if i.group == g]
            if not its:
                continue
            its.sort(key=lambda i: -(self.an[i.id].size if i.id in self.an else 0))
            top = QTreeWidgetItem(self.tree)
            top.setText(0, cleaner.group_title(g))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            gsize = sum(self.an[i.id].size for i in its if i.id in self.an and not self.an[i.id].blocked)
            top.setText(1, core.human(gsize) if self.an and gsize else "")
            top.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for it in its:
                n = QTreeWidgetItem(top)
                n.setFlags(n.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                a = self.an.get(it.id)
                blocked = bool(a and a.blocked)
                n.setCheckState(0, Qt.CheckState.Checked if self.checked.get(it.id) and not blocked
                                else Qt.CheckState.Unchecked)
                n.setText(0, it.title)
                n.setToolTip(0, it.desc)
                n.setData(0, Qt.ItemDataRole.UserRole, it.id)
                n.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if blocked:
                    n.setText(1, _("zavřete {app}").format(app=a.blocked))
                    n.setFlags(n.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                elif a and a.unknown:
                    n.setText(1, _("neznámá"))
                    n.setToolTip(1, _("Velikost lze zjistit jen s právy správce."))
                elif a:
                    n.setText(1, core.human(a.size) if a.size else "–")
                else:
                    n.setText(1, "–")
                btn = QPushButton(_("Vyčistit"))
                btn.setObjectName("Ghost")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setEnabled(bool(a and (a.size or a.unknown) and not blocked))
                btn.clicked.connect(lambda _c=False, iid=it.id: self.clean_one(iid))
                self.tree.setItemWidget(n, 2, btn)
            top.setExpanded(True)
        self.tree.blockSignals(False)
        self.apply_tree_filter()

    def on_hide_empty(self, on):
        store.put("hide_empty", bool(on))
        self.apply_tree_filter()

    def apply_tree_filter(self):
        t = self.search.text().lower().strip()
        he = self.hide_empty.isChecked() and bool(self.an)
        self.tree.setUpdatesEnabled(False)
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            vis = False
            for j in range(top.childCount()):
                ch = top.child(j)
                iid = ch.data(0, Qt.ItemDataRole.UserRole)
                it = self.by_id.get(iid)
                a = self.an.get(iid)
                hit = not t or t in ch.text(0).lower() or bool(it and t in it.desc.lower())
                if he and a and a.size == 0 and not a.blocked and not a.unknown:
                    hit = False
                if ch.isHidden() == hit:
                    ch.setHidden(not hit)
                vis = vis or hit
            if top.isHidden() == vis:
                top.setHidden(not vis)
        self.tree.setUpdatesEnabled(True)

    def preset(self, mode):
        for it in self.items:
            a = self.an.get(it.id)
            if mode == "rec":
                self.checked[it.id] = it.default
            elif mode == "all":
                self.checked[it.id] = not (a and a.blocked)
            else:
                self.checked[it.id] = False
        self.build_tree()
        if any(i.slow and self.checked.get(i.id) and i.id not in self.an for i in self.items):
            self.analyze()
        else:
            self.update_total()

    def on_item_changed(self, n, col):
        iid = n.data(0, Qt.ItemDataRole.UserRole)
        if iid:
            self.checked[iid] = n.checkState(0) == Qt.CheckState.Checked
            it = self.by_id.get(iid)
            if self.checked[iid] and it and it.slow and iid not in self.an:
                self.analyze()
            else:
                self.update_total()

    # ----- data
    def refresh_disk(self):
        try:
            u = shutil.disk_usage(os.path.expanduser("~"))
            self.disk.setValue(int(u.used * 100 / u.total))
            self.disk_lbl.setText(_("Disk: využito {u} z {t}, volno {f}").format(
                u=core.human(u.used), t=core.human(u.total), f=core.human(u.free)))
        except OSError:
            pass

    def selected(self):
        if self.bfu:
            return cleaner.safe_items(self.items)
        return [i for i in self.items if self.checked.get(i.id)]

    def total(self):
        t = 0
        for it in self.selected():
            a = self.an.get(it.id)
            if a and not a.blocked:
                t += a.size
        return t

    def update_total(self):
        if not self.an:
            return
        t = self.total()
        unknown = any(i.id in self.an and self.an[i.id].unknown for i in self.selected())
        self.big.setText(core.human(t))
        if t > 0 or unknown:
            self.sub.setText(_("lze bezpečně uvolnit") if self.bfu else _("lze uvolnit z označených položek"))
        else:
            self.sub.setText(_("Počítač je v pořádku – není co čistit."))
        self.b_clean.setEnabled((t > 0 or unknown) and not self.busy())
        if self.bfu:
            rows = []
            its = sorted(self.selected(), key=lambda i: -(self.an[i.id].size if i.id in self.an else 0))
            shown = [(i, self.an[i.id]) for i in its if i.id in self.an and self.an[i.id].size and not self.an[i.id].blocked]
            for it, a in shown[:8]:
                rows.append("<tr><td>%s</td><td align='right'><span style='color:%s'>%s</span></td></tr>"
                            % (html.escape(it.title), T["muted"], core.human(a.size)))
            if len(shown) > 8:
                rows.append("<tr><td colspan='2'><span style='color:%s'>%s</span></td></tr>"
                            % (T["muted"], html.escape(_("a {n} dalších").format(n=len(shown) - 8))))
            self.simple_list.setText("<table width='100%%' cellspacing='7'>%s</table>" % "".join(rows)
                                     if rows else _("Není co čistit – počítač je v pořádku."))

    def busy(self):
        return self.task is not None and self.task.isRunning()

    def _run(self, fn, done):
        self.b_an.setEnabled(False)
        self.b_clean.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.task = Task(fn)
        self.task.progress.connect(self._prog)
        self.task.result.connect(done)
        self.task.start()

    def _prog(self, msg, a, b):
        self.status.setText(msg)
        if b:
            self.bar.setRange(0, b)
            self.bar.setValue(a)

    def analyze(self):
        if self.busy():
            return
        self.items = cleaner.items()
        self.by_id = {i.id: i for i in self.items}
        for i in self.items:
            self.checked.setdefault(i.id, i.default)
        self.status.setText(_("Analyzuji…"))
        slow = {i.id for i in self.items if i.slow and self.checked.get(i.id)}
        self._run(lambda p, c: cleaner.analyze(self.items, p, c, slow), self._analyzed)

    def _analyzed(self, res):
        self.bar.setVisible(False)
        self.b_an.setEnabled(True)
        if isinstance(res, Exception):
            self.status.setText(_("Chyba: {e}").format(e=res))
            return
        old = {k: v for k, v in self.an.items() if k not in res and self.by_id.get(k) and self.by_id[k].slow}
        self.an = {**old, **res}
        self.build_tree()
        self.status.setText(_("Analýza dokončena."))
        self.b_an.setText(" " + _("Znovu analyzovat"))
        self.update_total()
        self.analyzed.emit(sum(self.an[i.id].size for i in cleaner.safe_items(self.items)
                               if i.id in self.an and not self.an[i.id].blocked))

    # ----- čištění
    def _confirm(self, sel):
        if not store.get("confirm") and not any(i.root_cmd for i in sel):
            return True
        size = sum(self.an[i.id].size for i in sel)
        names = "\n".join("• " + i.title for i in sel[:14]) + ("\n…" if len(sel) > 14 else "")
        msg = _("Vyčistit {n} položek a uvolnit {s}?").format(n=len(sel), s=core.human(size)) + "\n\n" + names
        if any(i.root_cmd for i in sel):
            msg += "\n\n" + (_("Windows se u systémových položek zeptají na povolení správce.") if WIN
                             else _("Systémové položky vyžadují zadání hesla správce."))
        if any("cookies" in i.id for i in sel):
            msg += "\n" + _("Smazáním cookies se odhlásíte z webů.")
        msg += "\n\n" + _("Smazané soubory nepůjde vrátit.")
        return QMessageBox.question(self, APP_NAME, msg) == QMessageBox.StandardButton.Yes

    def clean_selected(self):
        sel = [i for i in self.selected() if i.id in self.an and not self.an[i.id].blocked
               and (self.an[i.id].size > 0 or self.an[i.id].unknown)]
        if sel and self._confirm(sel):
            self._start_clean(sel)

    def clean_one(self, iid):
        it = self.by_id.get(iid)
        if it and self._confirm([it]):
            self._start_clean([it])

    def _start_clean(self, sel):
        self.status.setText(_("Čistím…"))
        self._titles = ", ".join(i.title for i in sel)[:300]
        self._run(lambda p, c: cleaner.clean(sel, self.an, p), self._cleaned)

    def _cleaned(self, res):
        self.bar.setVisible(False)
        self.b_an.setEnabled(True)
        if isinstance(res, Exception):
            self.status.setText(_("Chyba: {e}").format(e=res))
            return
        freed, n, errs = res
        self.skipped = getattr(errs, "skipped", 0)
        if freed or n:
            store.add_history("clean", freed, n, self._titles)
        if errs:
            text = _("Uvolněno {s}, ale {n} položek se nepodařilo smazat:").format(s=core.human(freed), n=len(errs))
            QMessageBox.warning(self, APP_NAME, text + "\n\n" + "\n".join(errs[:8]))
        self.status.setText(_("Uvolněno {s}.").format(s=core.human(freed)))
        self.refresh_disk()
        self.cleaned.emit(freed)
        self.analyze()
