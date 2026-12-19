# Čistič

Čistič počítače a hledač duplicit pro Linux a Windows 10/11 (PyQt6). Vzhled sdílí se Strážcem (tmavý / světlý / Mušle). Čeština a angličtina podle systému.

## Čistič
- **Jednoduchý režim:** po startu se sám analyzuje, velké číslo ukazuje, kolik jde bezpečně uvolnit, jedno tlačítko vyčistí.
- **Pokročilý režim:** strom položek seřazený od největší, u každé řádku vlastní tlačítko Vyčistit.
- Koš, dočasné soubory, miniatury, logy; cache Chrome/Chromium/Brave/Edge/Vivaldi/Firefox, VS Code, Discord, Slack, Spotify, pip, npm, shadery; volitelně cookies, historie, celá `~/.cache`.
- Systém přes pkexec: APT / DNF / Pacman cache, žurnál, rotované logy, hlášení o pádech.
- Vlastní pravidla (složka + stáří souborů), běžící prohlížeč se přeskočí.

## Úklid – přehled položek
- **Systém:** koš, dočasné soubory (stáří nastavitelné), miniatury, logy, cache písem, správců softwaru a Qt
- **Prohlížeče:** Chrome, Chromium, Brave, Edge, Vivaldi, Opera, Firefox – cache, cookies, historie, hlášení o pádech
- **Aplikace:** VS Code, Discord, Slack, Spotify, Thunderbird, VLC/mpv/Kodi, Zoom/Teams, LibreOffice, pip, npm, shadery
- **Vývoj:** Go, Rust, Gradle, Maven, JetBrains, Conda, poetry/uv/pre-commit
- **Hry:** Steam (logy, shader cache), Wine, Lutris
- **Systém s heslem:** APT/DNF/Pacman/Zypper/PackageKit cache, žurnál, rotované logy, coredumpy, hlášení o pádech
- V pokročilém režimu: hledání, Doporučené / Vybrat vše / Zrušit výběr, skrytí prázdných, rozbalit/sbalit

## Duplicity
- Kritéria: název, velikost, datum, obsah (BLAKE2b) – libovolná kombinace; **podobné obrázky** (dHash).
- **Chráněné složky** – originály se nikdy neoznačí. Náhled obrázků a textu, přehled „co zůstane / co se odstraní“ před každou akcí.
- Do koše, natrvalo, hardlink, export CSV; v každé skupině vždy zůstane jeden soubor.

## Další
- **Disk:** treemapa, složky podle velikosti, největší soubory (do koše).
- **Nástroje:** správce spouštění (autostart), odinstalace aplikací (apt, dnf, pacman, flatpak).
- **Plánované čištění:** uživatelský systemd timer (denně/týdně/měsíčně), oznámení přes notify-send.
- **Historie** uvolněného místa, ikona v systémové liště.

## Windows
- **Instalátor** `Cistic-*-setup.exe` (pro všechny uživatele, vyžaduje správce), nebo **portable** `Cistic-*-portable.zip` (rozbalit a spustit `Cistic.exe`, bez instalace a bez práv správce).
- Instalátor není podepsaný, SmartScreen proto může ukázat varování: Další informace → Přesto spustit.
- Aplikace běží bez práv správce. Jen položky ze skupiny *Systém (vyžaduje správce)* maže oddělený proces po potvrzení UAC; přijímá pouze ID položek, ne cesty.
- Maže se po jednotlivých souborech: co právě používá jiný program, se přeskočí. Spojovací body (junction) se nenásledují.
- Terminál: `cistic-cli.exe --analyze`, `cistic-cli.exe --clean --yes`, `cistic-cli.exe --cli C:\Users\já\Downloads`
- Nastavení: `%APPDATA%\Cistic`, historie a `error.log`: `%LOCALAPPDATA%\Cistic`
- Sestavení: `build.bat` (Python 3.12+, pro instalátor NSIS)

## Spuštění
    python3 cistic.py                      # GUI
    python3 cistic.py --analyze            # co lze vyčistit (bez GUI)
    python3 cistic.py --clean --yes        # vyčistí bezpečné položky (bez GUI)
    python3 cistic.py --scheduled          # běh pro timer
    python3 cistic.py --cli ~/Stažené      # duplicity v terminálu

## Balíčky
    ./build.sh          # dist/*.tar.gz, *.deb, *.rpm, *.pkg.tar.zst (podle dostupných nástrojů)
    sudo ./install.sh
    ./vydat.sh   # push + tag vX.Y.Z → GitHub Actions sestaví DEB, RPM, Arch/Manjaro a Windows

Instalace: Debian/Ubuntu `sudo apt install ./cistic_*.deb`, Fedora `sudo dnf install ./cistic-*.rpm`, Arch/Manjaro `sudo pacman -U cistic-*.pkg.tar.zst`.

Nastavení: `~/.config/cistic/config.json`, historie: `~/.local/share/cistic/history.jsonl`.

Licence: GPL-3.0-or-later
