@echo off
chcp 65001 > nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set "PY=C:\Users\AgentUser\AppData\Local\Python\pythoncore-3.15-64\python.exe"
cd /d "%~dp0"
:menu
echo.
echo ================ 3AI harness ================
echo  [0] list tasks (no clipboard)
echo  [1] pick tasks (window) + QA -^> paste to tab 1
echo  [2] save tests + red      -^> paste to tab 2
echo  [3] check code (go)       -^> tab 2 again or tab 3
echo  [4] forward REJECT        -^> paste to tab 2
echo  [5] APPROVE: done, commit, push
echo  [P1] copy preamble for tab 1 (QA)
echo  [P2] copy preamble for tab 2 (coder)
echo  [P3] copy preamble for tab 3 (auditor)
echo  [Q] quit
echo =============================================
set "choice="
set /p choice="number: "
if "%choice%"=="0" ("%PY%" .ai_harness\runner.py 0 & pause & goto menu)
if "%choice%"=="1" ("%PY%" .ai_harness\runner.py 1 & pause & goto menu)
if "%choice%"=="2" ("%PY%" .ai_harness\runner.py 2 & pause & goto menu)
if "%choice%"=="3" ("%PY%" .ai_harness\runner.py 3 & pause & goto menu)
if "%choice%"=="4" ("%PY%" .ai_harness\runner.py 4 & pause & goto menu)
if "%choice%"=="5" ("%PY%" .ai_harness\runner.py 5 & pause & goto menu)
if /i "%choice%"=="P1" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\1_QA_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for tab 1 & pause & goto menu)
if /i "%choice%"=="P2" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\2_CODER_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for tab 2 & pause & goto menu)
if /i "%choice%"=="P3" (powershell -NoProfile -Command "Get-Content -LiteralPath '.ai_harness\preambles\3_AUDITOR_preamble.md' -Raw -Encoding UTF8 | Set-Clipboard" & echo copied: preamble for tab 3 & pause & goto menu)
if /i "%choice%"=="Q" exit /b
goto menu
