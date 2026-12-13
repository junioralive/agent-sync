@echo off
rem Install agent-sync on Windows. Options: --auto-sidebar --with-skills --with-instructions --no-schedule --no-hook
setlocal
call :find_python || exit /b 1
%PY% "%~dp0lib\install_windows.py" install %*
exit /b %ERRORLEVEL%

:find_python
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY exit /b 0
where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
if defined PY exit /b 0
echo agent-sync needs Python 3.10 or newer (3.14 recommended). Install it from https://www.python.org/downloads/ and run this again.
exit /b 1
