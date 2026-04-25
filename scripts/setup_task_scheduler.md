# Windows Task Scheduler Setup Guide

## 1. Auto-Start Orchestrator on Boot

1. Open **Task Scheduler** (Win + S -> "Task Scheduler")
2. Click **Create Task** (not Basic Task)
3. **General tab:**
   - Name: `AI Employee Orchestrator`
   - Description: `Starts the AI Employee orchestrator on system boot`
   - Check: `Run whether user is logged on or not`
   - Check: `Run with highest privileges`
4. **Triggers tab:**
   - New -> Begin the task: `At startup`
   - Delay task for: `30 seconds` (wait for network)
5. **Actions tab:**
   - New -> Action: `Start a program`
   - Program: `C:\ai_employee\AI_Employee_Vault\scripts\start_orchestrator.bat`
   - Start in: `C:\ai_employee\AI_Employee_Vault`
6. **Settings tab:**
   - Check: `Allow task to be run on demand`
   - Check: `If the task fails, restart every: 1 minute`
   - Attempt to restart up to: `3 times`

## 2. Daily Briefing at 8 AM (Backup - Orchestrator handles this too)

1. Create Task -> Name: `AI Employee Daily Briefing`
2. Trigger: Daily at 8:00 AM
3. Action: Start `start_orchestrator.bat` (if not already running)

## 3. Manual Start

Just double-click `scripts/start_orchestrator.bat` to start everything.

## Quick Verification

After setup, verify with:
```
schtasks /query /tn "AI Employee Orchestrator"
```
