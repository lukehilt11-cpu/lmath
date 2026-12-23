@echo off
rem lmath remote: runs lmath_remote.py with whichever Python you have. Double-click, or run from cmd.
where python >nul 2>nul && (python "%~dp0lmath_remote.py" %* & goto :done)
where py >nul 2>nul && (py -3 "%~dp0lmath_remote.py" %* & goto :done)
echo Python 3 was not found. Install it from python.org, then run this again.
pause
:done
