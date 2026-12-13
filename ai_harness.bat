@echo off
chcp 65001 > nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set "PY=C:\Users\AgentUser\AppData\Local\Python\pythoncore-3.15-64\python.exe"
cd /d "%~dp0"
if not exist ".ai_harness\outbox\" mkdir ".ai_harness\outbox"
:menu
echo.
echo ================ 3AI harness ================
echo  [0] list tasks (no clipboard)
echo  [1] pick task + request   -^> paste to tab 1 (tester)
echo  [2] save tests + red      -^> paste to tab 2 (programmer)
echo  [3] check code (go)       -^> tab 2 (programmer) again or tab 3 (auditor)
echo  [4] forward REJECT        -^> paste to tab 2 (programmer)
echo  [5] APPROVE: done, commit, push
echo  [T] copy preamble: tab 1 tester
echo  [P] copy preamble: tab 2 programmer
echo  [A] copy preamble: tab 3 auditor
echo  [O] open outbox folder: files to attach instead of pasting
echo  [Q] quit
echo =============================================
set "choice="
set /p choice="choice: "
if "%choice%"=="0" ("%PY%" .ai_harness\runner.py 0 & pause & goto menu)
if "%choice%"=="1" ("%PY%" .ai_harness\runner.py 1 & pause & goto menu)
if "%choice%"=="2" ("%PY%" .ai_harness\runner.py 2 & pause & goto menu)
if "%choice%"=="3" ("%PY%" .ai_harness\runner.py 3 & pause & goto menu)
if "%choice%"=="4" ("%PY%" .ai_harness\runner.py 4 & pause & goto menu)
if "%choice%"=="5" ("%PY%" .ai_harness\runner.py 5 & pause & goto menu)
if /i "%choice%"=="T" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\1_QA_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for tester. Paste to tab 1 with Ctrl+V & pause & goto menu)
if /i "%choice%"=="P" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\2_CODER_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for programmer. Paste to tab 2 with Ctrl+V & pause & goto menu)
if /i "%choice%"=="A" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\3_AUDITOR_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for auditor. Paste to tab 3 with Ctrl+V & pause & goto menu)
if /i "%choice%"=="O" (start "" "%~dp0.ai_harness\outbox" & goto menu)
if /i "%choice%"=="Q" exit /b
goto menu
