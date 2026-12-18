@echo off
rem Cistic - vydani jednim prikazem (Windows): test, push, tag.
chcp 65001 >nul
cd /d "%~dp0"
set REPO=krovak1/cistic
if "%CISTIC_URL%"=="" (set URL=https://github.com/%REPO%.git) else (set URL=%CISTIC_URL%)
for /f %%v in ('python -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('cistic_app/config.py').read()).group(1))"') do set VER=%%v
if "%VER%"=="" ( echo Nelze precist verzi & pause & exit /b 1 )
echo == Testy
for %%t in (tests\test_*.py) do (
  python "%%t" >nul 2>&1 || ( python "%%t" & echo Test %%t selhal & pause & exit /b 1 )
)
echo == Git
if not exist .git git init -q -b main
git config core.autocrlf input
git remote get-url origin >nul 2>&1 && git remote set-url origin %URL% || git remote add origin %URL%
git ls-remote --exit-code --heads origin main >nul 2>&1
if %errorlevel%==0 (
  git fetch -q origin main || ( echo Nelze stahnout z GitHubu & pause & exit /b 1 )
  git update-ref refs/heads/main FETCH_HEAD
)
git symbolic-ref HEAD refs/heads/main
git add -A
git commit -q -m "Čistič %VER%" || echo Zadne nove zmeny.
git push -u origin main || ( echo Push selhal & pause & exit /b 1 )
git tag -f v%VER%
git push -f origin v%VER% || ( echo Tag selhal & pause & exit /b 1 )
echo Hotovo. Prubeh: https://github.com/%REPO%/actions
echo Balicky:   https://github.com/%REPO%/releases/tag/v%VER%
pause
