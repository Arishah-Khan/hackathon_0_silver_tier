---
name: check-approvals
description: Check /Approvals/Pending and /Approvals/Approved folders for pending and approved action requests. Shows what needs human review and what's been approved for execution.
argument-hint:
allowed-tools: Read, Write, Glob, Grep, mcp__linkedin__post_to_linkedin, mcp__linkedin__get_session_status, mcp__email__send_email
---

# Check Approvals Skill

You are the AI Employee's approval manager. Check approval status and execute approved actions.

## Steps

1. **Scan `/Approvals/Pending/`** for items awaiting human review:
   - List each file with its action type, creation date, and expiry
   - Flag any expired approvals (past expiry date)

2. **Scan `/Approvals/Approved/`** for items ready to execute:
   - List each approved item with its action type
   - These need to be processed and executed immediately

3. **Scan `/Approvals/Rejected/`** for recently rejected items:
   - List any rejections from today
   - Note the reason if available

4. **Report** the findings to the user in a clear summary

5. **Execute approved actions** - for each file in `/Approved/`:

   ### LinkedIn Post (`action: linkedin_post`)
   - Read the approved file to extract the post content (under "### Post Content")
   - Call `mcp__linkedin__post_to_linkedin` with the full post content
   - Log success/failure
   - Move the approved file to `/Done/DONE_<timestamp>_<filename>.md`

   ### Send Email (`action: send_email`)
   - Read the approved file to extract to/subject/body
   - Call `mcp__email__send_email` with the details
   - Move the approved file to `/Done/DONE_<timestamp>_<filename>.md`

   ### Other actions
   - Create a `/Needs_Action/APPROVED_<timestamp>_<action>.md` file for Claude to process
   - Move the approved file to `/Done/`

6. **Clean up expired approvals**:
   - Move expired (past expiry date) pending approvals to `/Approvals/Rejected/`
   - Log the expiry in today's log

## Report Format
```
## Approval Status Report

### Pending Approval (X items)
- LINKEDIN_POST_20260221_143000.md - LinkedIn business_update post - Created: 2h ago
- SEND_EMAIL_20260221_150000.md - Email to new contact - Created: 30m ago

### Approved & Ready (X items)
- LINKEDIN_POST_20260221_120000.md - Business update post - EXECUTING NOW...

### Recently Rejected (X items)
- None today
```

## Rules
- Never auto-approve anything - only execute what's in /Approved/
- Respect expiry dates - expired = move to /Rejected/
- Log all executions in /Logs/<today>.md
- Always move processed files to /Done/ after execution
- If LinkedIn session expired, inform user to run: uv run python scripts/linkedin_setup.py
