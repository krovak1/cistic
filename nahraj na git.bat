@echo off
rem Nahraje Čistič na GitHub (krovak1/cistic). S parametrem "release" vytvoří i tag.
chcp 65001 >nul
cd /d "%~dp0"
for /f %%v in ('python -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('cistic_app/config.py').read()).group(1))"') do set VER=%%v
if not exist .git ( git init -b main & git config core.autocrlf input )
git remote get-url origin >nul 2>&1 || git remote add origin https://github.com/krovak1/cistic.git
git add -A
git commit -m "Čistič %VER%" || echo Zadne zmeny k ulozeni.
git push -u origin main
if /i "%1"=="release" (
  git tag -f v%VER%
  git push -f origin v%VER%
  echo Tag v%VER% odeslan - GitHub Actions sestavi RPM, DEB a Arch/Manjaro balicek.
)
echo Hotovo: https://github.com/krovak1/cistic
pause
