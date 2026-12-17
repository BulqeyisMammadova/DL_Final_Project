@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title HomeSound - iPhone
pushd "%~dp0" || exit /b 1
if not exist "pc\app.html" goto build
if not exist "pc\setup.html" goto build
if not exist "flow\index.html" goto extract
if not exist "bridge.py" goto extract
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH="
set "MODE="
if /i "%~1"=="--choose" set "MODE=--choose"
py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto launcher
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" goto local311
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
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
popd
exit /b 0
:build
echo Read hardware/README.md to prepare the PC pages or run BASLA.cmd from the extracted release ZIP.
goto failed
:extract
echo Evvel ZIP faylini Extract All ile tam cixar.
:failed
pause
popd
exit /b 1
