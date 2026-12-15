@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0run_game.py"
  goto :finish
)

where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0run_game.py"
  goto :finish
)

echo Python 3 was not found. Install it from https://www.python.org/downloads/ and try again.

:finish
echo.
pause
endlocal
