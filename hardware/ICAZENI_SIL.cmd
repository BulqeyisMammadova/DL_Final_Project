@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
echo Yalniz HomeSound v3 Firewall icazelerini silmek isteyirsen?
choice /C YN /N /M "Y = sil, N = cix "
if errorlevel 2 goto finish
if errorlevel 1 call BASLA.cmd --remove-access
:finish
popd
