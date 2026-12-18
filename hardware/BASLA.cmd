@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title HomeSound V3.4.3 Bark - Balans+Fon - Wi-Fi - iPhone + HONOR Watch 4
pushd "%~dp0" || exit /b 1
if not exist "pc\app.html" goto extract
if not exist "flow\index.html" goto extract
for %%F in (bridge.py bf_weights.py air.py win_access.py instance.py watchpush.py bark_net.py bark_vault.py qrencoder.py mqt\__init__.py pc\setup.html ONIZLEME.html) do if not exist "%%F" goto extract
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH="
set "MODE="
if /i "%~1"=="--choose" set "MODE=--choose"
if /i "%~1"=="--remove-access" set "MODE=--remove-access"
echo HomeSound V3.4.3 Bark - Balans+Fon - Windows + Wi-Fi
echo Python yoxlanilir...
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" goto local311
py -3 -I -B -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto launcher
python -I -B -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto normal
if exist "%USERPROFILE%\Downloads\DL_Final_Project\.venv\Scripts\python.exe" goto venv
echo Python 3 tapilmadi. Python 3.11 qurasdir ve yeniden ac.
echo https://www.python.org/downloads/windows/
goto failed
:launcher
py -3 -E -B -X utf8 bridge.py %MODE%
goto done
:local311
"%LocalAppData%\Programs\Python\Python311\python.exe" -E -B -X utf8 bridge.py %MODE%
goto done
:normal
python -E -B -X utf8 bridge.py %MODE%
goto done
:venv
"%USERPROFILE%\Downloads\DL_Final_Project\.venv\Scripts\python.exe" -E -B -X utf8 bridge.py %MODE%
:done
if errorlevel 1 goto failed
if "%MODE%"=="--remove-access" pause
popd
exit /b 0
:extract
echo Evvel ZIP faylini Extract All ile tam cixar.
:failed
pause
popd
exit /b 1
