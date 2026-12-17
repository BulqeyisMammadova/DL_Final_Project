@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
title HomeSound - Expo Go
echo HomeSound Flow  /  iPhone
echo.
if not exist "package-lock.json" goto not_extracted
if not exist "..\index.html" goto not_extracted
where node.exe >nul 2>&1 || goto portable
where npm.cmd >nul 2>&1 || goto portable
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit((a===22&&b>=13)||(a===24&&b>=3)||a===26?0:1)"
if not errorlevel 1 goto setup
:portable
set "HS_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "HS_ARCH=%PROCESSOR_ARCHITEW6432%"
if /I "%HS_ARCH%"=="AMD64" goto x64
if /I "%HS_ARCH%"=="ARM64" goto arm
goto node_help
:x64
set "HS_NODE=node-v24.24.0-win-x64"
set "HS_SHA=97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc"
goto obtain
:arm
set "HS_NODE=node-v24.24.0-win-arm64"
set "HS_SHA=e182bd1026a6811c5ef22d8380dcc0bbb78006f752ee911f830f9b418e0da22f"
:obtain
set "HS_DIR=%LOCALAPPDATA%\HomeSoundFlow\runtime"
set "HS_ZIP=%HS_DIR%\%HS_NODE%.zip"
set "PATH=%HS_DIR%\%HS_NODE%;%PATH%"
if exist "%HS_DIR%\%HS_NODE%\node.exe" if exist "%HS_DIR%\%HS_NODE%\npm.cmd" goto setup
if not exist "%HS_DIR%" mkdir "%HS_DIR%"
if not exist "%HS_DIR%" goto node_help
echo Node.js 24.24.0 nodejs.org saytından yalnız bu tətbiq üçün endirilir.
echo SHA-256 yoxlanacaq. Windows ayarları dəyişmir.
"%SystemRoot%\System32\curl.exe" --fail --show-error --progress-bar --retry 2 --connect-timeout 20 --proto "=https" "https://nodejs.org/dist/v24.24.0/%HS_NODE%.zip" -o "%HS_ZIP%"
if errorlevel 1 goto node_help
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if((Get-FileHash -LiteralPath $env:HS_ZIP -Algorithm SHA256).Hash -ne $env:HS_SHA){throw 'SHA-256 failed'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory($env:HS_ZIP,$env:HS_DIR)"
if errorlevel 1 goto node_help
if not exist "%HS_DIR%\%HS_NODE%\npm.cmd" goto node_help
del "%HS_ZIP%" >nul 2>&1
:setup
set "EXPO_NO_TELEMETRY=1"
set "EXPO_UNSTABLE_BONJOUR=0"
set "CI="
if exist "node_modules\.bin\expo.cmd" if exist "node_modules\expo-file-system\package.json" if exist "node_modules\.homesound-ready-2" goto start
echo İlk açılış üçün paketlər yüklənir. Pəncərəni bağlama.
call npm.cmd ci --ignore-scripts --no-fund --no-audit --prefer-offline
if errorlevel 1 goto problem
echo installed>node_modules\.homesound-ready-2
:start
echo.
echo Telefon və kompüter eyni Wi-Fi şəbəkəsində olmalıdır.
echo QR kodu iPhone kamerası ilə oxut və Expo Go-da aç.
echo Sınaq bitənədək bu pəncərəni açıq saxla.
call npm.cmd start
if errorlevel 1 goto problem
popd
exit /b 0
:not_extracted
echo Əvvəl ZIP faylını ayrıca qovluğa çıxar. Sonra BASLA.cmd faylını aç.
goto fail
:node_help
echo Node.js avtomatik hazırlana bilmədi. Node.js 24 LTS quraşdırıb yenidən aç.
echo https://nodejs.org/en/download
goto fail
:problem
echo Başlatmaq alınmadı. Yuxarıdakı xətanı və OXU.md faylını yoxla.
:fail
popd
pause
exit /b 1
