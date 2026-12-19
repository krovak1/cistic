#!/usr/bin/env python3
"""Čistič – úklid počítače a hledač duplicit.

  cistic [SLOŽKA ...]          grafické rozhraní
  cistic --cli SLOŽKA ...      výpis duplicit v terminálu (bez PyQt6)
  cistic --analyze             co lze vyčistit (bez PyQt6)
  cistic --clean --yes         vyčistí bezpečné uživatelské položky (bez PyQt6)
  cistic --scheduled           tichý běh pro systemd timer / Plánovač úloh (čištění + oznámení)

Na Windows je pro terminál určený cistic-cli.exe, okno otevírá Cistic.exe.
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cistic_app.config import VERSION  # noqa: E402


def _lang():
    from cistic_app import i18n, store
    store.migrate()
    from cistic_app import core
    core.set_units(store.get("units") == "iec")
    i18n.set_language(i18n.detect(store.get("lang")))


def cli(a):
    from cistic_app import core
    o = core.Options(
        roots=a.paths, by_name=a.name, by_size=a.size or not (a.name or a.date), by_date=a.date,
        by_content=not a.no_content, min_size=a.min_size, hidden=a.hidden)
    groups, total = core.find_duplicates(o)
    for i, g in enumerate(groups, 1):
        print(f"# skupina {i}: {len(g.files)}x {core.human(g.size)} ({g.reason})")
        for f in g.files:
            print(f.path)
        print()
    print(f"Prohledáno {total} souborů, {len(groups)} skupin, zbytečně "
          f"{core.human(sum(g.wasted for g in groups))}", file=sys.stderr)


def clean_cli(run):
    from cistic_app import cleaner, core, store
    its = cleaner.safe_items() if run else [i for i in cleaner.items() if not i.root_cmd]
    an = cleaner.analyze(its)
    total = 0
    for i in its:
        if i.id not in an:          # pomalé položky se bez výběru neanalyzují
            continue
        a = an[i.id]
        note = f"  (zavřete {a.blocked})" if a.blocked else ""
        if a.size or a.blocked:
            print(f"{core.human(a.size):>10}  {i.title}{note}")
        if not a.blocked:
            total += a.size
    print(f"{core.human(total):>10}  celkem")
    if run:
        freed, n, errs = cleaner.clean(its, an)
        if freed or n:
            store.add_history("clean", freed, n, ", ".join(i.title for i in its)[:300], "cli")
        print(f"Uvolněno {core.human(freed)}, smazáno {n} souborů.")
        if getattr(errs, "skipped", 0):
            print(f"Přeskočeno {errs.skipped} souborů, které právě používá jiný program.")
        for e in errs:
            print("chyba:", e, file=sys.stderr)


def scheduled():
    from cistic_app import cleaner, core, store
    from cistic_app.i18n import tr as _
    its = cleaner.safe_items()
    an = cleaner.analyze(its)
    freed, n, errs = cleaner.clean(its, an)
    if freed or n:
        store.add_history("clean", freed, n, ", ".join(i.title for i in its)[:300], "scheduled")
    msg = _("Hotovo: uvolněno {s}, smazáno {n} souborů.").format(s=core.human(freed), n=n)
    print(msg)
    if os.name == "nt":
        notify_windows(msg)
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", "-i", "cistic", "Čistič", msg], check=False)


def notify_windows(msg):
    """Krátké oznámení přes dočasnou ikonu v oznamovací oblasti."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
    from cistic_app import theme, winutil
    winutil.set_app_id()
    app = QApplication(sys.argv[:1])
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return
    tray = QSystemTrayIcon(theme.app_icon())
    tray.setToolTip("Čistič")
    tray.show()
    tray.showMessage("Čistič", msg, theme.app_icon(), 8000)
    QTimer.singleShot(9000, app.quit)
    app.exec()
    tray.hide()


def elevated(a):
    """Windows: pomocný proces spuštěný přes UAC. Přijímá jen známá ID, žádné cesty."""
    from cistic_app import winutil
    if not winutil.is_admin():
        return 5
    if a.elevated_clean:
        from cistic_app import cleaner_win
        return cleaner_win.elevated_clean(a.elevated_clean.split(","), max(1, a.tmp_days))
    from cistic_app import sysmgr_win
    return sysmgr_win.elevated_startup(*a.elevated_startup)


def main():
    if os.name == "nt":
        for s in (sys.stdout, sys.stderr):
            if s is not None:
                s.reconfigure(encoding="utf-8" if s.isatty() else None, errors="replace")
    ap = argparse.ArgumentParser(prog="cistic", description="Čistič počítače a hledač duplicit")
    ap.add_argument("paths", nargs="*", help="složky")
    ap.add_argument("--cli", action="store_true", help="duplicity bez grafického rozhraní")
    ap.add_argument("--name", action="store_true", help="(cli) porovnat i název")
    ap.add_argument("--size", action="store_true", help="(cli) porovnat velikost")
    ap.add_argument("--date", action="store_true", help="(cli) porovnat i datum změny")
    ap.add_argument("--no-content", action="store_true", help="(cli) nekontrolovat obsah")
    ap.add_argument("--min-size", type=int, default=1, help="(cli) minimální velikost v B")
    ap.add_argument("--hidden", action="store_true", help="(cli) i skryté soubory")
    ap.add_argument("--analyze", action="store_true", help="vypíše, co lze vyčistit")
    ap.add_argument("--clean", action="store_true", help="vyčistí bezpečné položky (vyžaduje --yes)")
    ap.add_argument("--yes", action="store_true", help="potvrzení pro --clean")
    ap.add_argument("--minimized", action="store_true", help="spustit do systémové lišty")
    ap.add_argument("--scheduled", action="store_true", help="běh pro plánovač (systemd timer / Plánovač úloh)")
    ap.add_argument("--version", action="version", version=VERSION)
    if os.name == "nt":
        ap.add_argument("--elevated-clean", help=argparse.SUPPRESS)
        ap.add_argument("--elevated-startup", nargs=3, help=argparse.SUPPRESS)
        ap.add_argument("--tmp-days", type=int, default=2, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if os.name == "nt" and (a.elevated_clean or a.elevated_startup):
        sys.exit(elevated(a))
    _lang()
    if a.scheduled:
        return scheduled()
    if a.analyze or a.clean:
        if a.clean and not a.yes:
            ap.error("--clean vyžaduje --yes")
        return clean_cli(a.clean)
    if a.cli:
        if not a.paths:
            ap.error("--cli vyžaduje složku")
        return cli(a)
    from cistic_app.ui import main as gui
    sys.exit(gui([p for p in a.paths if os.path.isdir(p)], a.minimized))


if __name__ == "__main__":
    main()
