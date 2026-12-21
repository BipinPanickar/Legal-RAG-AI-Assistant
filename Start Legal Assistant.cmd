@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Local environment missing. See README.md for setup.
  pause
  exit /b 1
)
echo Open http://127.0.0.1:8000/ when Django is ready. Use Ctrl+C to stop.
".venv\Scripts\python.exe" -B -X utf8 legal_ai\manage.py runserver 127.0.0.1:8000 --noreload
if errorlevel 1 pause
