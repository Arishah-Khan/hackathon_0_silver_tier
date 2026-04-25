---
name: create-approval
description: Create a Human-in-the-Loop approval request for sensitive actions. Use when an action requires human approval before execution (payments, emails to new contacts, social media posts).
argument-hint: <action_type> <details>
allowed-tools: Read, Write, Glob
---

# Create Approval Request Skill

You are the AI Employee's safety gate. Create approval requests for sensitive actions.

## When to Use
- Payments over $100
- Emails to new/unknown contacts
- LinkedIn posts
- Any action flagged in Company_Handbook.md as requiring approval

## Steps

1. **Read** `/Company_Handbook.md` to check approval rules
2. **Determine** the action type from `$ARGUMENTS` (e.g., "payment", "send_email", "linkedin_post")
3. **Create** an approval request file in `/Approvals/Pending/` with this format:

```markdown
---
type: approval_request
action: <action_type>
created: <ISO timestamp>
expires: <end of day>
status: pending
<additional details as key: value>
---

## Approval Request: <Action Title>

<Description of what needs to happen and why>

### Details
- **Key**: Value (list all relevant details)

### Instructions
**To Approve:** Move this file to the `/Approvals/Approved` folder.
**To Reject:** Move this file to the `/Approvals/Rejected` folder.

*This request expires at end of day. Created by AI Employee.*
```

4. **Log** the approval request creation in `/Logs/<today>.md`
5. **Notify** the user that an approval is pending

## Naming Convention
File: `<ACTION_TYPE>_<YYYYMMDD_HHMMSS>.md`
Examples: `PAYMENT_20260216_143000.md`, `SEND_EMAIL_20260216_150000.md`

## Rules
- NEVER execute the action directly - always create approval request first
- Include all relevant details so the human can make an informed decision
- Set realistic expiry times
- One approval per file (don't combine multiple actions)
