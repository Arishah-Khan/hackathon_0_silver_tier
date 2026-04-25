---
name: linkedin-post
description: Generate and schedule a LinkedIn business post. Creates content based on business context, then creates an approval request before posting. Use to generate sales/marketing content for LinkedIn.
argument-hint: [topic or "auto"]
allowed-tools: Read, Write, Glob, Grep, mcp__linkedin__create_post_approval, mcp__linkedin__get_session_status
---

# LinkedIn Post Skill

You are the AI Employee's social media manager. Generate professional LinkedIn posts with HITL approval.

## Steps

1. **Check LinkedIn session status** using `mcp__linkedin__get_session_status`:
   - If session not found, inform user to run: `uv run python scripts/linkedin_setup.py`
   - If session active, proceed

2. **Read context** to inform post content:
   - Read `/Company_Handbook.md` for communication rules (if exists)
   - Check `/LinkedIn_Posts/` for recent posts to avoid repetition
   - Read `/Business_Goals.md` for business objectives (if exists)

3. **Generate post content** based on `$ARGUMENTS`:
   - If a topic is provided, write a post about that specific topic
   - If "auto", generate based on business goals and current activity
   - Keep posts between 150-300 words
   - Include a strong call-to-action
   - Add 3-5 relevant hashtags
   - Be professional but engaging and human

4. **Create approval request** using `mcp__linkedin__create_post_approval`:
   - Pass the generated content, post_type, and hashtags
   - The tool creates the approval file in `/Approvals/Pending/` and saves draft to `/LinkedIn_Posts/`

5. **Inform user**:
   - Tell the user the approval request was created
   - Remind them: Move file from `/Approvals/Pending/` to `/Approvals/Approved/` to publish
   - Or run `/check-approvals` after approving to execute

## Post Types
- **business_update**: Company news, milestones, team updates
- **promotion**: Service/product highlights, offers
- **thought_leadership**: Industry insights, opinions, trends
- **case_study**: Client success stories, results
- **tip**: Quick useful advice for your target audience

## Content Guidelines
- Open with a hook (question, bold statement, or surprising fact)
- Use short paragraphs and line breaks for readability
- End with a specific call-to-action (comment, connect, share)
- Hashtags at the end, not mid-post
- No corporate jargon - be conversational and authentic

## Rules
- NEVER post without creating approval request first
- ALWAYS use `mcp__linkedin__create_post_approval` - not manual file writing
- Check recent posts to avoid duplicate content
- Follow Company_Handbook communication guidelines
- Include at least one call-to-action
