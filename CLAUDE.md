# AI Employee - Silver Tier: Functional Assistant

This is a Personal AI Employee vault powered by Claude Code + Obsidian.

## Architecture
- **Brain**: Claude Code (you) - reasoning and decision making
- **Memory/GUI**: Obsidian vault (this directory) - local markdown files
- **Senses (Watchers)**:
  - File System Watcher (`watchers/filesystem_watcher.py`) - monitors `/Drop_Folder`
  - Gmail Watcher (`watchers/gmail_watcher.py`) - monitors Gmail for important emails
  - LinkedIn Watcher (`watchers/linkedin_watcher.py`) - monitors LinkedIn messages
  - Approval Watcher (`watchers/approval_watcher.py`) - monitors `/Approved` folder for HITL
- **Hands (MCP)**: Email MCP Server (`mcp-servers/email-mcp/`) - send/draft/search emails
- **Skills**: Agent Skills in `.claude/skills/` - your capabilities
- **Orchestrator**: `orchestrator.py` - master process managing all watchers + scheduling

## Key Files
- `Dashboard.md` - Real-time status dashboard (update with /update-dashboard)
- `Company_Handbook.md` - Rules of engagement - READ THIS before taking actions
- `orchestrator.py` - Master process that runs all watchers and scheduled tasks

## Folder Structure
| Folder | Stage | Purpose |
|--------|-------|---------|
| `/Inbox` | Stage 1 - Raw | Watchers dump raw items here (unprocessed) |
| `/Plans` | Stage 2 - Think | Claude creates action plan for each inbox item |
| `/Needs_Action` | Stage 3 - Queue | Analyzed items waiting to be executed |
| `/Approvals/Pending` | Stage 4a - Review | Sensitive actions waiting for human approval |
| `/Approvals/Approved` | Stage 5a - Execute | Human approved → MCP executes the action |
| `/Approvals/Rejected` | Stage 5b - Discard | Human rejected → archived, no action taken |
| `/Done` | Stage 6 - Complete | All finished items (approved+executed or normal) |
| `/Drop_Folder` | Input | Manual file drop → goes to /Inbox via FileSystem Watcher |
| `/Logs` | Always | Audit trail of every action with timestamp |
| `/Briefings` | Output | Daily/weekly CEO briefings |
| `/LinkedIn_Posts` | Output | LinkedIn post drafts and published archive |

## Workflow
1. Watchers detect events (email, WhatsApp, LinkedIn, file drop) → write raw item to `/Inbox`
2. `/process-inbox` skill runs → reads `/Inbox`, analyzes each item, creates plan in `/Plans`, moves item to `/Needs_Action`
3. Sensitive actions → create approval request in `/Pending_Approval`
4. Human approves (moves to `/Approved`) → action is executed via MCP
5. After execution → move items to `/Done`
6. Always update `Dashboard.md` after changes

### Folder Flow
```
┌─────────────────────────────────────────┐
│  Watchers (Gmail, WhatsApp, LinkedIn,   │
│  FileSystem)                            │
└──────────────────┬──────────────────────┘
                   │ raw item
                   ▼
               /Inbox
          (unprocessed dump)
                   │
                   │  /process-inbox skill
                   ▼
               /Plans
          (action plan created)
                   │
                   ▼
           /Needs_Action
         (analyzed, prioritized)
                   │
          ┌────────┴────────┐
          │                 │
    Normal action?    Sensitive action?
    (low risk)        (payment >$100,
          │            new contact,
          │            LinkedIn post)
          │                 │
          │                 ▼
          │     /Approvals/Pending
          │       (awaits human)
          │                 │
          │        ┌────────┴────────┐
          │        │                 │
          │   Human approves    Human rejects
          │        │                 │
          │        ▼                 ▼
          │  /Approvals/Approved  /Approvals/Rejected
          │   (execute via MCP)  (archived, no action)
          │        │
          └────────┘
                   │
                   ▼
               /Done
          (audit trail kept)
```

## Agent Skills (Slash Commands)
| Skill | Description |
|-------|-------------|
| `/process-inbox` | Triage raw items in /Inbox → create plans → move to /Needs_Action |
| `/update-dashboard` | Refresh Dashboard.md with current stats |
| `/move-to-done` | Move completed items to /Done |
| `/create-approval` | Create HITL approval request for sensitive actions |
| `/linkedin-post` | Generate and schedule LinkedIn business post |
| `/daily-briefing` | Generate daily briefing with status and priorities |
| `/check-approvals` | Check approval queue and process approved items |

## Human-in-the-Loop (HITL) Rules
- Payments over $100 → ALWAYS create approval request → `/Approvals/Pending/`
- Emails to new/unknown contacts → ALWAYS create approval request → `/Approvals/Pending/`
- LinkedIn posts → ALWAYS create approval request → `/Approvals/Pending/`
- Any action flagged in Company_Handbook.md → create approval request
- NEVER execute sensitive actions without approval
- Human approves → moves file to `/Approvals/Approved/`
- Human rejects → moves file to `/Approvals/Rejected/`

## MCP Servers
- **email**: Send emails, create drafts, search Gmail (configured in `.mcp.json`)
- **linkedin**: Post, update, delete LinkedIn posts with HITL approval
- **whatsapp**: Send WhatsApp messages with HITL approval

## Scheduling (via Orchestrator)
- Daily briefing at 8:00 AM
- LinkedIn post triggers on Monday 10 AM and Thursday 2 PM
- Weekly audit on Sunday 9 PM
- Health check every 5 minutes

## Rules
- Always read `Company_Handbook.md` before taking sensitive actions
- Log every action in `/Logs/YYYY-MM-DD.md`
- Never delete files, only move them
- Flag payments over $100 for human approval
- All external actions (email, social) require HITL approval
