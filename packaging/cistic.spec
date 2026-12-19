Name:           cistic
Version:        1.5.0
Release:        1%{?dist}
Summary:        Čistič – úklid počítače a hledač duplicit
License:        GPL-3.0-or-later
URL:            https://github.com/krovak1/cistic
Source0:        cistic-%{version}.tar.gz
BuildArch:      noarch
Obsoletes:      dvojnik < 1.3.0
Provides:       dvojnik = %{version}
Requires:       python3 python3-pyqt6 qt6-qtsvg polkit
Recommends:     libnotify

%description
Čistič počítače (koš, dočasné soubory, cache prohlížečů a aplikací, logy, cache balíčků)
a hledač duplicitních souborů podle názvu, velikosti, data a obsahu.

%prep
%autosetup

%build

%install
bash packaging/install-files.sh %{buildroot}

%files
%{_bindir}/cistic
%{_datadir}/cistic
%{_datadir}/applications/cistic.desktop
%{_datadir}/icons/hicolor/scalable/apps/cistic.svg
%{_datadir}/pixmaps/cistic.svg

%post
gtk-update-icon-cache -q %{_datadir}/icons/hicolor 2>/dev/null || :
update-desktop-database -q 2>/dev/null || :

%changelog
* Sat Dec 19 2026 Marek Chromý <marekchromy@seznam.cz> - 1.6.1-1
- Oprava názvu aplikace v instalátoru pro Windows

* Sat Dec 19 2026 Marek Chromý <marekchromy@seznam.cz> - 1.6.0-1
- Verze pro Windows
- Opravy: pád stránky Disk po skenování, chyba KeyError při --analyze, oříznuté tlačítko Vyčistit

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.5.0-1
- Nová ikona aplikace, přepracovaný postranní panel, oznámení místo dialogů, klávesové zkratky
- Přívětivější Úklid: pozdrav, přehled položek v tabulce, stav „vše čisté“, zapamatování velikosti okna

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.4.0-1
- Úklid: nové skupiny Vývoj a Hry, desítky dalších položek, hledání, výběr (doporučené/vše/nic), skrytí prázdných
- Nastavení: potvrzení, stáří dočasných souborů, jednotky, spouštění do lišty, vyloučené složky

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.3.1-1
- Oprava vzhledu Úklidu: zaškrtávací políčka, šipky stromu, stopa ukazatele, mezera v pokročilém režimu

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.3.0-1
- Přejmenováno na Čistič (balíček cistic), přenos nastavení ze starého názvu
- Oprava: invalid literal for int() ('(none)') při načítání aplikací

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.2.2-1
- Oprava zamrzání v Nástroje > Aplikace: rychlý seznam podle .desktop souborů, bez dotazů na metadata

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.2.1-1
- Analýza se nespouští při startu, paralelní analýza, drahé položky jen na vyžádání
- Opravy: vyhodnocení provedených akcí u duplicit, rychlejší náhled obrázků, plán čištění

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.2.0-1
- Jednoduchý režim čističe, analýza při startu, čištění jednotlivých položek
- Mapa disku a největší soubory, podobné obrázky, chráněné složky, náhled
- Správce spouštění a aplikací, plánované čištění, historie, vlastní pravidla
- Angličtina podle systému, ikona v systémové liště

* Tue Dec 15 2026 Marek Chromý <marekchromy@seznam.cz> - 1.0.0-1
- Čistič systému a prohlížečů, hledání duplicit
