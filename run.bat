@echo off
cd /d "%~dp0"
set NEEL_SUPERVISED=1
:loop
if exist .restart del .restart
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
if exist .restart goto loop
