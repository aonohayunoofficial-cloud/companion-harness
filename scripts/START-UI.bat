@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

echo == AI companion UI = startup ==
where python >nul 2>&1
if errorlevel 1 (
  echo [NG] python が見つかりません。Microsoft Store の Python を入れてください。
  pause
  exit /b 1
)

set "URLPATH="
if exist "%~dp0shell_v3.html" set "URLPATH=/shell_v3.html"
if exist "%~dp0ui\screens\shell_v3.html" set "URLPATH=/ui/screens/shell_v3.html"
if "%URLPATH%"=="" (
  echo [NG] shell_v3.html が見つかりません。
  echo      この bat を harness フォルダ、または harness\ui\screens に置いてください。
  pause
  exit /b 1
)

set "PORT="
for %%P in (8000 8001 8002 8010 8901) do (
  if not defined PORT (
    netstat -ano | findstr /r /c:":%%P .*LISTENING" >nul
    if errorlevel 1 set "PORT=%%P"
  )
)
if not defined PORT (
  echo [NG] 空いているポートが見つかりません。他のサーバを止めてから再実行してください。
  pause
  exit /b 1
)

echo 配信元 : %~dp0
echo ポート : %PORT%
echo URL    : http://127.0.0.1:%PORT%%URLPATH%
echo.
echo このウィンドウを閉じると表示が止まります（Ctrl+C でも停止）。
echo.

start "" /b python -m http.server %PORT% --bind 127.0.0.1
timeout /t 2 >nul
start "" "http://127.0.0.1:%PORT%%URLPATH%"
pause >nul
