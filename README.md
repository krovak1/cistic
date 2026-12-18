# Čistič

**Computer cleaner and duplicate file finder for Linux** (PyQt6). A CCleaner-style tool with a clean modern UI, English and Czech.

- **Cleanup** – trash, temp files, thumbnails, logs, browser caches (Chrome, Chromium, Brave, Edge, Vivaldi, Opera, Firefox), app caches, dev tools (Go, Rust, Gradle, Maven, JetBrains, Conda…), games (Steam, Wine, Lutris) and package caches (APT, DNF, Pacman, Zypper). Simple one-click mode and an advanced mode.
- **Duplicates** – by name, size, date and content (BLAKE2b); similar images (perceptual hash); protected folders; preview; review before every action.
- **Disk map** – treemap, folders by size, largest files.
- **Tools** – startup manager and application uninstaller (apt, dnf, pacman, flatpak).
- **Scheduled cleaning** (systemd user timer), history, tray icon, keyboard shortcuts.

## Install
Download the package for your distro from [Releases](https://github.com/krovak1/cistic/releases):

| Distro | Package | Install |
|---|---|---|
| Debian, Ubuntu, Mint | `cistic_*_all.deb` | `sudo apt install ./cistic_*_all.deb` |
| Fedora, openSUSE | `cistic-*.noarch.rpm` | `sudo dnf install ./cistic-*.rpm` |
| Arch, Manjaro | `cistic-*-any.pkg.tar.zst` | `sudo pacman -U cistic-*.pkg.tar.zst` |
| Any | `cistic-*.tar.gz` | `sudo ./install.sh` |

Run from source: `pip install PyQt6 && python3 cistic.py`

## Command line
```
cistic.py --analyze          # what can be cleaned
cistic.py --clean --yes      # clean safe items
cistic.py --cli ~/Downloads  # duplicates in the terminal
```

Build packages: `./build.sh` (DEB; RPM and Arch when `rpmbuild` / `makepkg` are available). Pushing a `vX.Y.Z` tag builds all packages on GitHub Actions and publishes a release.

License: GPL-3.0-or-later
