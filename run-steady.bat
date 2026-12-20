@echo off
setlocal
set "ROOT=%~dp0"

if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
    echo Backend virtual environment not found.
    echo Create it with: cd backend ^&^& py -m venv .venv ^&^& .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

if not exist "%ROOT%frontend\node_modules" (
    echo Frontend dependencies not found.
    echo Install them with: cd frontend ^&^& npm install
    pause
    exit /b 1
)

if not exist "%ROOT%backend\.env" (
    echo backend\.env not found. Copy backend\.env.example to backend\.env and configure it.
    pause
    exit /b 1
)

start "Steady Backend" cmd /k "cd /d ""%ROOT%backend"" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010"
start "Steady Frontend" cmd /k "cd /d ""%ROOT%frontend"" && npm run dev -- --host 127.0.0.1 --port 5175 --strictPort"

echo Steady is starting.
echo Frontend: http://127.0.0.1:5175
echo Backend:  http://127.0.0.1:8010/health
echo Keep both terminal windows open while using the app.
endlocal
