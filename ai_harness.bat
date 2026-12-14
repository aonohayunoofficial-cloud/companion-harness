@echo off
chcp 65001 > nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set "PY=C:\Users\AgentUser\AppData\Local\Python\pythoncore-3.15-64\python.exe"
cd /d "%~dp0"
if not exist ".ai_harness\outbox\" mkdir ".ai_harness\outbox"
if not exist ".ai_harness\inbox\" mkdir ".ai_harness\inbox"
:menu
echo.
echo ================== 5AI harness v2 ==================
"%PY%" .ai_harness\runner.py status
echo ----------------------------------------------------
echo  [N] next: read the copied reply and go on (main key)
echo  [C] copy the current request again
echo  [1] start a task (checklist window)
echo  [X] stop the current task (restore, with backup)
echo  [K] quality (tab 4): make request / read reply
echo  [L] PM (tab 5): make request / read reply
echo  [V] approve tasks added by PM
echo  [O] open outbox folder (files to attach)
echo  [T] [P] [A] [H] [M] copy the first message of a NEW chat
echo        role and model: table at the top. edit .ai_harness\roles.txt to change
echo  [E] exit
echo ====================================================
set "choice="
set /p choice="choice: "
if /i "%choice%"=="N" ("%PY%" .ai_harness\runner.py next & pause & goto menu)
if /i "%choice%"=="C" ("%PY%" .ai_harness\runner.py copy & pause & goto menu)
if /i "%choice%"=="1" ("%PY%" .ai_harness\runner.py start & pause & goto menu)
if /i "%choice%"=="X" ("%PY%" .ai_harness\runner.py abort & pause & goto menu)
if /i "%choice%"=="K" ("%PY%" .ai_harness\runner.py quality & pause & goto menu)
if /i "%choice%"=="L" ("%PY%" .ai_harness\runner.py pm & pause & goto menu)
if /i "%choice%"=="V" ("%PY%" .ai_harness\runner.py approve & pause & goto menu)
if /i "%choice%"=="O" (start "" "%~dp0.ai_harness\outbox" & goto menu)
if /i "%choice%"=="T" ("%PY%" .ai_harness\runner.py pre 1 & pause & goto menu)
if /i "%choice%"=="P" ("%PY%" .ai_harness\runner.py pre 2 & pause & goto menu)
if /i "%choice%"=="A" ("%PY%" .ai_harness\runner.py pre 3 & pause & goto menu)
if /i "%choice%"=="H" ("%PY%" .ai_harness\runner.py pre 4 & pause & goto menu)
if /i "%choice%"=="M" ("%PY%" .ai_harness\runner.py pre 5 & pause & goto menu)
if /i "%choice%"=="E" exit /b
goto menu
:pre
powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\%~1' -Raw -Encoding UTF8 | Set-Clipboard"
echo copied: %~1
echo Paste it as the FIRST message of a NEW chat, then wait for the reply.
pause
exit /b
