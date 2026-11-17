@echo off
title PyTutor AI launcher
cd /d "%~dp0"

if not exist "backend\app\main.py" (
  echo This file must sit in the pytutor-ai folder, next to the "backend" and "frontend" folders.
  pause
  exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Install it from https://www.python.org and tick "Add Python to PATH".
  pause
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo Node.js is not installed. Install the LTS version from https://nodejs.org
  pause
  exit /b 1
)

if not exist "backend\.env" (
  copy "backend\.env.example" "backend\.env" >nul
  echo.
  echo A new backend\.env file was created. Notepad will open it now:
  echo paste your Gemini key after GEMINI_API_KEY= , save, and close Notepad.
  echo.
  notepad "backend\.env"
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo First run: installing the backend libraries. This takes 2-3 minutes...
  python -m venv "backend\.venv"
  "backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
  if errorlevel 1 (
    echo Backend install failed. Send a screenshot of this window.
    pause
    exit /b 1
  )
)

if not exist "frontend\node_modules" (
  echo First run: installing the frontend libraries. This takes 1-2 minutes...
  pushd frontend
  call npm install
  popd
  if not exist "frontend\node_modules" (
    echo Frontend install failed. Send a screenshot of this window.
    pause
    exit /b 1
  )
)

echo Starting PyTutor AI...
start "PyTutor Backend" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --reload"
start "PyTutor Frontend" /D "%~dp0frontend" cmd /k "npm run dev"

echo Waiting for the app to start...
timeout /t 10 /nobreak >nul
start "" http://localhost:5173

echo.
echo PyTutor AI is running in two new windows (Backend and Frontend).
echo Keep them open while you use the app. To stop, close both windows.
echo You can close this window now.
pause
