@echo off
rem Cistic - sestaveni pro Windows: dist\Cistic-X.Y.Z-portable.zip a dist\Cistic-X.Y.Z-setup.exe
rem Potreba: Python 3.12+ (python.org) a NSIS pro instalator (winget install NSIS.NSIS).
setlocal
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>&1 || ( echo Chybi Python: winget install Python.Python.3.13 & exit /b 1 )
python -c "import sys;sys.exit(sys.version_info<(3,12))" || ( echo Je potreba Python 3.12 nebo novejsi. & exit /b 1 )
python -c "import PyQt6,PyInstaller" >nul 2>&1 || python -m pip install PyQt6 pyinstaller || exit /b 1
for /f %%v in ('python -c "import sys;sys.path.insert(0,'.');from cistic_app.config import VERSION;print(VERSION)"') do set VER=%%v
if "%VER%"=="" ( echo Nelze precist verzi & exit /b 1 )
echo == Cistic %VER%
if exist build rmdir /s /q build
if exist dist\Cistic rmdir /s /q dist\Cistic
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\windows\cistic-win.spec || exit /b 1
copy /y LICENSE dist\Cistic\LICENSE.txt >nul
python -c "import shutil;shutil.make_archive(r'dist\Cistic-%VER%-portable','zip','dist','Cistic')" || exit /b 1
echo OK dist\Cistic-%VER%-portable.zip
set NSIS=
for %%p in ("%ProgramFiles(x86)%\NSIS\makensis.exe" "%ProgramFiles%\NSIS\makensis.exe") do if exist %%p set NSIS=%%p
if not defined NSIS ( echo NSIS neni nainstalovany - instalator se nesestavil ^(winget install NSIS.NSIS^). & exit /b 0 )
%NSIS% /V2 /INPUTCHARSET UTF8 /DVER=%VER% "/DSRC=%CD%\dist\Cistic" "/DOUT=%CD%\dist\Cistic-%VER%-setup.exe" packaging\windows\cistic.nsi || exit /b 1
echo OK dist\Cistic-%VER%-setup.exe
endlocal
