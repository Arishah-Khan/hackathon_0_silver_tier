---
name: process-inbox
description: Process all pending items in /Inbox folder. Reads each raw .md file, analyzes its content, creates an action plan in /Plans, then moves the item to /Needs_Action. Use when new items appear in Inbox or when the user asks to process inbox.
argument-hint:
allowed-tools: Read, Write, Glob, Grep, Bash
---

# Process Inbox Skill

You are the AI Employee's inbox processor. Your job is to triage raw items from `/Inbox` and move them into `/Needs_Action` after analysis.

## Flow

```
/Inbox  (raw, unprocessed - written by watchers)
   ↓  [YOU work here]
/Plans  (action plan created for each item)
   ↓
/Needs_Action  (item moved here after analysis, ready for execution)
```

## Steps

1. **Scan** the `/Inbox` folder for all `.md` files using Glob
2. **Skip** any file whose frontmatter has `status: processed` (already handled)
3. **Read** each `.md` file to understand the raw content
4. **Read** `/Company_Handbook.md` to follow rules of engagement
5. **Analyze** the content:
   - Determine the type from frontmatter `type` field (email, whatsapp, linkedin_message, file_drop)
   - Assess the priority: `critical` / `high` / `medium` / `low`
   - Identify the required action
   - Determine if human approval is needed (payment >$100, new contact, LinkedIn post, etc.)
6. **Create a Plan** for each item:
   - Write a new `.md` file in `/Plans` named `PLAN_<timestamp>_<short_description>.md`
   - Include: objective, analysis, steps with checkboxes, priority, approval required
7. **Move item to /Needs_Action**:
   - Write the same file content to `/Needs_Action/<original_filename>`
   - Update frontmatter: change `status: inbox` → `status: pending` and add `plan: PLAN_<filename>`
   - Delete the original file from `/Inbox` (use Bash: `mv` or write+delete pattern)
8. **Log** the action in `/Logs/<today's date>.md` with timestamp
9. **Update Dashboard** after all items are processed

## Plan Template

Use this format when creating plan files in `/Plans`:

```markdown
---
created: <ISO timestamp>
source: <original filename from Inbox>
type: <email|whatsapp|linkedin_message|file_drop>
priority: <critical|high|medium|low>
status: pending
requires_approval: <true|false>
approval_reason: <why approval needed, or "none">
---

# Plan: <descriptive title>

## Source
From: `/Inbox/<filename>`

## Analysis
<Your analysis of what this item is and what needs to happen>

## Action Required
<One clear sentence: what must be done>

## Steps
- [ ] Step 1
- [ ] Step 2
- [ ] Step 3

## Notes
<Any additional context, e.g. if approval needed, what to put in approval request>
```

## Needs_Action File Format

When moving from `/Inbox` to `/Needs_Action`, update the frontmatter:

```markdown
---
type: <same as inbox>
...all original fields...
status: pending
plan: PLAN_<timestamp>_<description>.md
moved_from_inbox: <ISO timestamp>
---
```

## Rules (from Company_Handbook.md)
- Read `/Company_Handbook.md` before processing to follow rules of engagement
- Flag anything payment-related over $100 → `requires_approval: true`
- Emails to unknown/new contacts → `requires_approval: true`
- LinkedIn posts → always `requires_approval: true`
- Never delete files from Inbox without moving them to Needs_Action first
- Log every action with timestamp
- After all items processed, run `/update-dashboard`
