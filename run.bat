@echo off
rem myAISky backend -> http://127.0.0.1:8000
cd /d "%~dp0"
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
