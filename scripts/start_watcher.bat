@echo off
REM AI Employee - Start File System Watcher only
REM For running just the file watcher without full orchestrator

cd /d C:\ai_employee\AI_Employee_Vault
call .venv\Scripts\activate
python main.py

pause
