@echo off
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found. Install Python 3.11+ and enable Add Python to PATH.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 goto failed
python manage.py makemigrations desk
if errorlevel 1 goto failed
python manage.py migrate
if errorlevel 1 goto failed
python manage.py seed_demo
if errorlevel 1 goto failed
echo.
echo Open http://127.0.0.1:8000/login/
echo Demo admin: admin / Demo@12345
echo Stop with Ctrl+C.
python manage.py runserver
exit /b 0
:failed
echo Setup failed. Check the messages above.
pause
exit /b 1
