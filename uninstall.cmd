@echo off
rem Remove agent-sync from Windows. Option: --purge also deletes its settings and state.
setlocal
call :find_python || exit /b 1
%PY% "%~dp0lib\install_windows.py" uninstall %*
exit /b %ERRORLEVEL%

:find_python
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY exit /b 0
where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
if defined PY exit /b 0
echo Python 3.10 or newer was not found, so agent-sync cannot remove itself. Install Python and run this again.
exit /b 1
