@echo off
if exist "%~dp0.venv\Scripts\pythonw.exe" (
  start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0source\app.py"
  exit /b 0
)
if exist "%~dp0..\rmd\python\pythonw.exe" (
  start "" "%~dp0..\rmd\python\pythonw.exe" "%~dp0source\app.py"
  exit /b 0
)
echo Run the setup in README.md first.
pause
