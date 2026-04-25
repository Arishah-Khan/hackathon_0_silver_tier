@echo off
REM AI Employee - Start Orchestrator
REM Add this to Windows Task Scheduler to run on boot

cd /d C:\ai_employee\AI_Employee_Vault
call .venv\Scripts\activate
python orchestrator.py

pause
