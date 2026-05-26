@echo off
cd /d %~dp0backend
if not exist .venv (
  echo Creando entorno virtual...
  py -3.12 -m venv .venv
)
call .venv\Scripts\activate
if not exist .env copy .env.example .env
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
pause
