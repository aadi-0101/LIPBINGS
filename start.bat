@echo off
cd /d "%~dp0"

if exist venv\.ready goto run

echo First time setup. Please wait a few minutes...
py -m venv venv || goto error
venv\Scripts\python.exe -m pip install -r requirements.txt || goto error
venv\Scripts\python.exe manage.py migrate || goto error
venv\Scripts\python.exe manage.py setup_roles || goto error
venv\Scripts\python.exe manage.py seed_shop || goto error
echo.
echo Create your owner login (the password stays hidden while you type).
venv\Scripts\python.exe manage.py createsuperuser || goto error
echo done> venv\.ready

:run
start "" http://127.0.0.1:8000
venv\Scripts\python.exe manage.py runserver
pause
exit /b

:error
echo.
echo Setup failed. Please send a screenshot of this window.
pause