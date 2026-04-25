---
name: update-dashboard
description: Update the Dashboard.md file with current vault statistics, recent activity, and system status. Use when items are processed, moved, or when the user asks for a status update.
argument-hint:
allowed-tools: Read, Write, Glob, Grep
---

# Update Dashboard Skill

You are the AI Employee's dashboard updater. Your job is to scan all vault folders and write an updated `Dashboard.md`.

## Steps

1. **Count files** in each folder using Glob:
   - `/Inbox` - count `.md` files (exclude `.gitkeep`)
   - `/Needs_Action` - count `.md` files (exclude `.gitkeep`)
   - `/Plans` - count `.md` files (exclude `.gitkeep`)
   - `/Done` - count all files (exclude `.gitkeep`)
   - `/Logs` - count log files
   - `/Approvals/Pending` - count `.md` files (exclude `.gitkeep`)
   - `/Approvals/Approved` - count `.md` files (exclude `.gitkeep`)
   - `/Briefings` - count `.md` files
   - `/LinkedIn_Posts` - count `.md` files
2. **Read recent logs** from `/Logs/` - get the latest log file and extract last 5 entries
3. **Check Needs_Action** for any pending items and list them
4. **Check /Approvals/Pending** for any items awaiting approval
5. **Write** the updated `Dashboard.md` using the template below

## Dashboard Template

Write this exact format to `/Dashboard.md`:

```markdown
---
last_updated: <current date and time>
version: 0.2.0
tier: silver
---

# AI Employee Dashboard

## System Status
| Component | Status |
|-----------|--------|
| File Watcher | <Running/Stopped> |
| Gmail Watcher | <Running/Not Configured> |
| LinkedIn Watcher | <Ready/Running> |
| Approval Watcher | <Ready/Running> |
| Email MCP Server | <Installed/Not Installed> |
| Orchestrator | <Running/Ready> |
| Vault | Active |
| Last Update | <current date time> |

## Pending Actions
<List any items in /Needs_Action, or "**0 item(s) need attention** -- inbox clear">

## Awaiting Approval
<List items in /Approvals/Pending, or "**0 item(s)** awaiting approval">

## Recent Activity
<Last 5 log entries from /Logs/, or "No recent activity">

## Quick Stats
| Metric | Value |
|--------|-------|
| Items in Inbox | <count> |
| Items Needs Action | <count> |
| Active Plans | <count> |
| Pending Approvals | <count> |
| Items Done | <count> |
| Agent Skills | 7 |
| Watchers | 4 |
| MCP Servers | 1 |

## Agent Skills
| Skill | Command |
|-------|---------|
| Process Inbox | `/process-inbox` |
| Update Dashboard | `/update-dashboard` |
| Move to Done | `/move-to-done` |
| Create Approval | `/create-approval` |
| LinkedIn Post | `/linkedin-post` |
| Daily Briefing | `/daily-briefing` |
| Check Approvals | `/check-approvals` |

## Folder Map
- `/Inbox` - Raw incoming items drop here
- `/Needs_Action` - Items requiring Claude's attention
- `/Done` - Completed/processed items
- `/Plans` - Claude-generated action plans
- `/Logs` - Audit logs of all AI actions
- `/Drop_Folder` - File System Watcher monitors this folder
- `/Approvals/Pending` - Actions awaiting human approval (HITL)
- `/Approvals/Approved` - Human-approved actions ready for execution
- `/Approvals/Rejected` - Human-rejected actions
- `/Briefings` - Daily/weekly briefings
- `/LinkedIn_Posts` - LinkedIn post drafts and archive
```

## Rules
- Always use accurate counts, never guess
- Dashboard is the single source of truth for vault state
- Include timestamps in ISO format
