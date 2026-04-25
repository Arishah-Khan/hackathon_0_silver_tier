"""LinkedIn MCP Server - Provides LinkedIn capabilities to Claude Code via Playwright.

Tools:
  - post_to_linkedin: Publish a post to LinkedIn feed
  - update_linkedin_post: Edit an existing published post
  - delete_linkedin_post: Delete an existing published post
  - create_post_approval: Create HITL approval request (use BEFORE posting/updating)
  - create_delete_approval: Create HITL approval request (use BEFORE deleting)
  - get_session_status: Check if LinkedIn session is active

Setup:
  1. Run: uv run python scripts/linkedin_setup.py
  2. Log in manually in the browser - session saved to .linkedin_session/
  3. Configure in .mcp.json
  4. All posts go through HITL: Approvals/Pending -> Approvals/Approved -> post_to_linkedin
"""

import logging
from datetime import datetime
from pathlib import Path

from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("LinkedInMCP")

VAULT_PATH = Path(__file__).parent.parent
SESSION_PATH = VAULT_PATH / ".linkedin_session"
COOKIES_FILE = VAULT_PATH / ".linkedin_cookies.json"

mcp = FastMCP("linkedin-mcp")


def log_action(action_type: str, target: str):
    """Log action to daily log file."""
    logs_dir = VAULT_PATH / "Logs"
    logs_dir.mkdir(exist_ok=True)

    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S")
    log_file = logs_dir / f"{today}.md"

    entry = f"- [{time_str}] **{action_type}**: {target}\n"

    if log_file.exists():
        content = log_file.read_text(encoding="utf-8")
    else:
        content = f"# Activity Log - {today}\n\n"

    log_file.write_text(content + entry, encoding="utf-8")


@mcp.tool()
async def post_to_linkedin(content: str) -> str:
    """Publish content to LinkedIn feed using saved Playwright session.

    IMPORTANT: Only call this after human approval via /check-approvals.
    The content should come from an approved /Approvals/Approved/LINKEDIN_POST_*.md file.

    Args:
        content: The full post text including hashtags
    """
    if not COOKIES_FILE.exists() and not SESSION_PATH.exists():
        return (
            "ERROR: LinkedIn session not found.\n"
            "Run: uv run python scripts/linkedin_setup.py\n"
            "Then log in to LinkedIn in the browser."
        )

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "ERROR: Playwright not installed. Run: uv run playwright install chromium"

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
            )
            # Load saved cookies if available
            if COOKIES_FILE.exists():
                import json
                storage = json.loads(COOKIES_FILE.read_text(encoding="utf-8"))
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    storage_state=storage,
                )
            else:
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                )
            page = await context.new_page()
            await page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )

            # Navigate to LinkedIn feed
            await page.goto("https://www.linkedin.com/feed/", wait_until="networkidle", timeout=30000)

            # Check if session is still valid
            if "login" in page.url.lower() or "checkpoint" in page.url.lower():
                await browser.close()
                return (
                    "ERROR: LinkedIn session expired.\n"
                    "Run: uv run python scripts/linkedin_setup.py to re-authenticate."
                )

            # Click "Start a post" button - try multiple selectors
            posted = False
            for selector in [
                "button.share-box-feed-entry__trigger",
                "[aria-label='Start a post']",
                "button:has-text('Start a post')",
            ]:
                try:
                    await page.click(selector, timeout=5000)
                    posted = True
                    break
                except Exception:
                    continue

            if not posted:
                await browser.close()
                return "ERROR: Could not find 'Start a post' button. LinkedIn UI may have changed."

            # Wait for post modal / text editor
            editor = None
            for selector in [
                "div.ql-editor[contenteditable='true']",
                "div[contenteditable='true'][data-placeholder]",
                "div[contenteditable='true'][role='textbox']",
                "div[contenteditable='true']",
            ]:
                try:
                    await page.wait_for_selector(selector, timeout=8000)
                    editor = await page.query_selector(selector)
                    if editor:
                        break
                except Exception:
                    continue

            if not editor:
                await browser.close()
                return "ERROR: Post editor not found. LinkedIn UI may have changed."

            # Type the content
            await editor.click()
            await editor.fill(content)
            await page.wait_for_timeout(1000)

            # Click Post button
            submitted = False
            for selector in [
                "button.share-actions__primary-action",
                "button[type='submit']:has-text('Post')",
                ".share-actions__primary-action",
            ]:
                try:
                    await page.click(selector, timeout=5000)
                    submitted = True
                    break
                except Exception:
                    continue

            if not submitted:
                await browser.close()
                return "ERROR: Could not find Post submit button. LinkedIn UI may have changed."

            # Wait for post to complete
            await page.wait_for_timeout(4000)
            await context.close()
            await browser.close()

        # Archive the published post
        posts_dir = VAULT_PATH / "LinkedIn_Posts"
        posts_dir.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive = posts_dir / f"POSTED_{timestamp}.md"
        archive.write_text(
            f"""---
posted: {datetime.now().isoformat()}
status: published
---

# LinkedIn Post - Published

{content}
""",
            encoding="utf-8",
        )

        log_action("linkedin_posted", content[:60])
        logger.info(f"LinkedIn post published: {content[:60]}")
        return (
            f"SUCCESS: LinkedIn post published!\n"
            f"Content preview: {content[:120]}...\n"
            f"Archived to: {archive.name}"
        )

    except Exception as e:
        log_action("linkedin_post_error", str(e)[:80])
        logger.error(f"Error posting to LinkedIn: {e}")
        return f"ERROR posting to LinkedIn: {e}"


@mcp.tool()
def create_post_approval(
    content: str,
    post_type: str = "business_update",
    hashtags: str = "",
) -> str:
    """Create a Human-in-the-Loop approval request for a LinkedIn post.

    ALWAYS use this before posting. Human must move file to /Approvals/Approved before posting.

    Args:
        content: The post text content (without hashtags)
        post_type: Type - business_update, promotion, thought_leadership, case_study, tip
        hashtags: Comma-separated hashtags (e.g. "AI, Business, Tech")
    """
    pending_dir = VAULT_PATH / "Approvals" / "Pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    posts_dir = VAULT_PATH / "LinkedIn_Posts"
    posts_dir.mkdir(exist_ok=True)

    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    # Build full content with hashtags
    full_content = content
    if hashtags:
        tags = [t.strip().lstrip("#") for t in hashtags.split(",") if t.strip()]
        full_content += "\n\n" + " ".join(f"#{tag}" for tag in tags)

    approval_content = f"""---
type: approval_request
action: linkedin_post
post_type: {post_type}
created: {now.isoformat()}
expires: {now.strftime('%Y-%m-%d')}T23:59:59
status: pending
---

## LinkedIn Post Approval Request

### Post Content

{full_content}

### Post Details
- **Type:** {post_type}
- **Hashtags:** {hashtags or 'None'}
- **Character Count:** {len(full_content)}

### Instructions
**To Approve:** Move this file to the `/Approvals/Approved` folder.
**To Reject:** Move this file to the `/Approvals/Rejected` folder.

*Generated by AI Employee - LinkedIn MCP Server*
"""

    filepath = pending_dir / f"LINKEDIN_POST_{timestamp}.md"
    filepath.write_text(approval_content, encoding="utf-8")

    # Save draft to LinkedIn_Posts archive
    draft = posts_dir / f"DRAFT_{timestamp}_{post_type}.md"
    draft.write_text(
        f"""---
created: {now.isoformat()}
type: {post_type}
status: pending_approval
approval_file: {filepath.name}
---

# LinkedIn Post Draft

{full_content}
""",
        encoding="utf-8",
    )

    log_action("linkedin_approval_created", f"{post_type}: {content[:60]}")
    logger.info(f"LinkedIn post approval request created: {filepath.name}")

    return (
        f"Approval request created: {filepath.name}\n"
        f"Post type: {post_type}\n"
        f"Character count: {len(full_content)}\n\n"
        f"Move the file to /Approvals/Approved folder to publish.\n"
        f"Or move to /Approvals/Rejected to discard."
    )


async def _get_browser_context():
    """Launch a Playwright browser with saved LinkedIn cookies. Returns (playwright, browser, context, page)."""
    from playwright.async_api import async_playwright

    pw = await async_playwright().start()
    browser = await pw.chromium.launch(
        headless=True,
        args=["--disable-blink-features=AutomationControlled"],
    )

    if COOKIES_FILE.exists():
        import json as _json
        storage = _json.loads(COOKIES_FILE.read_text(encoding="utf-8"))
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            storage_state=storage,
        )
    else:
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )

    page = await context.new_page()
    await page.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
    )
    return pw, browser, context, page


def _check_session_valid(page) -> bool:
    """Return True if logged in, False if on login/checkpoint page."""
    return "login" not in page.url.lower() and "checkpoint" not in page.url.lower()


@mcp.tool()
async def update_linkedin_post(post_content_preview: str, new_content: str) -> str:
    """Edit an existing LinkedIn post by finding it via content preview.

    IMPORTANT: Only call this after human approval via /check-approvals.
    Use create_post_approval first with the new content.

    Args:
        post_content_preview: First 60-80 characters of the existing post to identify it
        new_content: The full updated post text (including hashtags)
    """
    if not COOKIES_FILE.exists() and not SESSION_PATH.exists():
        return (
            "ERROR: LinkedIn session not found.\n"
            "Run: uv run python scripts/linkedin_setup.py"
        )

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "ERROR: Playwright not installed. Run: uv run playwright install chromium"

    try:
        pw, browser, context, page = await _get_browser_context()

        # Go to own profile recent activity
        await page.goto(
            "https://www.linkedin.com/in/me/recent-activity/all/",
            wait_until="networkidle",
            timeout=30000,
        )

        if not _check_session_valid(page):
            await browser.close()
            await pw.stop()
            return (
                "ERROR: LinkedIn session expired.\n"
                "Run: uv run python scripts/linkedin_setup.py to re-authenticate."
            )

        await page.wait_for_timeout(3000)

        # Find the post matching the preview text
        posts = await page.query_selector_all("div.feed-shared-update-v2")
        target_post = None
        for post in posts:
            try:
                text = await post.inner_text()
                if post_content_preview.lower()[:50] in text.lower():
                    target_post = post
                    break
            except Exception:
                continue

        if not target_post:
            await browser.close()
            await pw.stop()
            return (
                f"ERROR: Could not find post matching: '{post_content_preview[:60]}'\n"
                "Check the preview text or go to LinkedIn manually."
            )

        # Click the 3-dot menu on the post
        menu_opened = False
        for selector in [
            "button[aria-label*='more actions']",
            "button[aria-label*='More options']",
            ".feed-shared-control-menu__trigger",
            "button.artdeco-dropdown__trigger",
        ]:
            try:
                btn = await target_post.query_selector(selector)
                if btn:
                    await btn.click()
                    menu_opened = True
                    break
            except Exception:
                continue

        if not menu_opened:
            await browser.close()
            await pw.stop()
            return "ERROR: Could not open post menu. LinkedIn UI may have changed."

        await page.wait_for_timeout(1000)

        # Click "Edit post"
        edit_clicked = False
        for selector in [
            "div[aria-label*='Edit post']",
            "span:has-text('Edit post')",
            "li:has-text('Edit post')",
        ]:
            try:
                await page.click(selector, timeout=3000)
                edit_clicked = True
                break
            except Exception:
                continue

        if not edit_clicked:
            await browser.close()
            await pw.stop()
            return "ERROR: Could not find 'Edit post' option. LinkedIn UI may have changed."

        await page.wait_for_timeout(2000)

        # Find editor and replace content
        editor = None
        for selector in [
            "div.ql-editor[contenteditable='true']",
            "div[contenteditable='true'][data-placeholder]",
            "div[contenteditable='true'][role='textbox']",
            "div[contenteditable='true']",
        ]:
            try:
                await page.wait_for_selector(selector, timeout=6000)
                editor = await page.query_selector(selector)
                if editor:
                    break
            except Exception:
                continue

        if not editor:
            await browser.close()
            await pw.stop()
            return "ERROR: Post editor not found after clicking Edit."

        # Clear and fill new content
        await editor.click()
        await page.keyboard.press("Control+a")
        await page.wait_for_timeout(300)
        await editor.fill(new_content)
        await page.wait_for_timeout(1000)

        # Click Save/Update button
        saved = False
        for selector in [
            "button.share-actions__primary-action",
            "button:has-text('Save')",
            "button:has-text('Update')",
            "button[type='submit']",
        ]:
            try:
                await page.click(selector, timeout=4000)
                saved = True
                break
            except Exception:
                continue

        await page.wait_for_timeout(3000)
        await context.close()
        await browser.close()
        await pw.stop()

        if not saved:
            return "ERROR: Could not click Save button. LinkedIn UI may have changed."

        # Update archive if file exists
        posts_dir = VAULT_PATH / "LinkedIn_Posts"
        for archived in posts_dir.glob("POSTED_*.md"):
            try:
                content = archived.read_text(encoding="utf-8")
                if post_content_preview.lower()[:50] in content.lower():
                    archived.write_text(
                        content + f"\n\n---\n**Edited:** {datetime.now().isoformat()}\n\n{new_content}\n",
                        encoding="utf-8",
                    )
                    break
            except Exception:
                pass

        log_action("linkedin_post_updated", f"Preview: {post_content_preview[:60]}")
        return (
            f"SUCCESS: LinkedIn post updated!\n"
            f"Original preview: {post_content_preview[:80]}\n"
            f"New content preview: {new_content[:120]}..."
        )

    except Exception as e:
        log_action("linkedin_update_error", str(e)[:80])
        logger.error(f"Error updating LinkedIn post: {e}")
        return f"ERROR updating LinkedIn post: {e}"


@mcp.tool()
async def delete_linkedin_post(post_content_preview: str) -> str:
    """Delete an existing LinkedIn post by finding it via content preview.

    IMPORTANT: Only call this after human approval via /check-approvals.
    Use create_delete_approval first.

    Args:
        post_content_preview: First 60-80 characters of the post to identify and delete it
    """
    if not COOKIES_FILE.exists() and not SESSION_PATH.exists():
        return (
            "ERROR: LinkedIn session not found.\n"
            "Run: uv run python scripts/linkedin_setup.py"
        )

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "ERROR: Playwright not installed. Run: uv run playwright install chromium"

    try:
        pw, browser, context, page = await _get_browser_context()

        await page.goto(
            "https://www.linkedin.com/in/me/recent-activity/all/",
            wait_until="networkidle",
            timeout=30000,
        )

        if not _check_session_valid(page):
            await browser.close()
            await pw.stop()
            return (
                "ERROR: LinkedIn session expired.\n"
                "Run: uv run python scripts/linkedin_setup.py to re-authenticate."
            )

        await page.wait_for_timeout(3000)

        # Find matching post
        posts = await page.query_selector_all("div.feed-shared-update-v2")
        target_post = None
        for post in posts:
            try:
                text = await post.inner_text()
                if post_content_preview.lower()[:50] in text.lower():
                    target_post = post
                    break
            except Exception:
                continue

        if not target_post:
            await browser.close()
            await pw.stop()
            return (
                f"ERROR: Could not find post matching: '{post_content_preview[:60]}'\n"
                "Check the preview text or go to LinkedIn manually."
            )

        # Open 3-dot menu
        menu_opened = False
        for selector in [
            "button[aria-label*='more actions']",
            "button[aria-label*='More options']",
            ".feed-shared-control-menu__trigger",
            "button.artdeco-dropdown__trigger",
        ]:
            try:
                btn = await target_post.query_selector(selector)
                if btn:
                    await btn.click()
                    menu_opened = True
                    break
            except Exception:
                continue

        if not menu_opened:
            await browser.close()
            await pw.stop()
            return "ERROR: Could not open post menu. LinkedIn UI may have changed."

        await page.wait_for_timeout(1000)

        # Click "Delete post"
        delete_clicked = False
        for selector in [
            "div[aria-label*='Delete post']",
            "span:has-text('Delete post')",
            "li:has-text('Delete post')",
        ]:
            try:
                await page.click(selector, timeout=3000)
                delete_clicked = True
                break
            except Exception:
                continue

        if not delete_clicked:
            await browser.close()
            await pw.stop()
            return "ERROR: Could not find 'Delete post' option. LinkedIn UI may have changed."

        await page.wait_for_timeout(1500)

        # Confirm delete in the dialog
        confirmed = False
        for selector in [
            "button:has-text('Delete')",
            "button[aria-label*='Delete']",
            ".artdeco-modal__confirm-dialog-btn",
        ]:
            try:
                await page.click(selector, timeout=4000)
                confirmed = True
                break
            except Exception:
                continue

        await page.wait_for_timeout(3000)
        await context.close()
        await browser.close()
        await pw.stop()

        if not confirmed:
            return "ERROR: Could not confirm deletion. LinkedIn UI may have changed."

        # Mark archived post as deleted
        posts_dir = VAULT_PATH / "LinkedIn_Posts"
        for archived in posts_dir.glob("POSTED_*.md"):
            try:
                content = archived.read_text(encoding="utf-8")
                if post_content_preview.lower()[:50] in content.lower():
                    archived.write_text(
                        content + f"\n\n---\n**DELETED:** {datetime.now().isoformat()}\n",
                        encoding="utf-8",
                    )
                    break
            except Exception:
                pass

        log_action("linkedin_post_deleted", f"Preview: {post_content_preview[:60]}")
        return (
            f"SUCCESS: LinkedIn post deleted!\n"
            f"Post preview: {post_content_preview[:80]}"
        )

    except Exception as e:
        log_action("linkedin_delete_error", str(e)[:80])
        logger.error(f"Error deleting LinkedIn post: {e}")
        return f"ERROR deleting LinkedIn post: {e}"


@mcp.tool()
def create_delete_approval(post_content_preview: str, reason: str = "remove outdated content") -> str:
    """Create a Human-in-the-Loop approval request to delete a LinkedIn post.

    ALWAYS use this before deleting. Human must move file to /Approvals/Approved.

    Args:
        post_content_preview: First 60-80 characters of the post to be deleted
        reason: Why the post should be deleted
    """
    pending_dir = VAULT_PATH / "Approvals" / "Pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    approval_content = f"""---
type: approval_request
action: linkedin_delete_post
created: {now.isoformat()}
expires: {now.strftime('%Y-%m-%d')}T23:59:59
status: pending
---

## LinkedIn Post Deletion Approval Request

### Post to Delete

> {post_content_preview}

### Reason for Deletion
{reason}

### Warning
This action is **irreversible**. The post will be permanently deleted from LinkedIn.

### Instructions
**To Approve:** Move this file to the `/Approvals/Approved` folder.
**To Reject:** Move this file to the `/Approvals/Rejected` folder.

*Generated by AI Employee - LinkedIn MCP Server*
"""

    filepath = pending_dir / f"LINKEDIN_DELETE_{timestamp}.md"
    filepath.write_text(approval_content, encoding="utf-8")

    log_action("linkedin_delete_approval_created", f"Preview: {post_content_preview[:60]}")
    return (
        f"Delete approval request created: {filepath.name}\n"
        f"Post preview: {post_content_preview[:80]}\n\n"
        f"Move the file to /Approvals/Approved folder to proceed with deletion.\n"
        f"Or move to /Approvals/Rejected to cancel."
    )


@mcp.tool()
def get_session_status() -> str:
    """Check if LinkedIn Playwright session is active and ready for posting."""
    if not COOKIES_FILE.exists() and not SESSION_PATH.exists():
        return (
            "LinkedIn session: NOT FOUND\n"
            "Action required: uv run python scripts/linkedin_setup.py"
        )

    if not COOKIES_FILE.exists():
        return (
            "LinkedIn session: OLD FORMAT (no cookies file)\n"
            "Action required: uv run python scripts/linkedin_setup.py"
        )

    # Count pending approvals
    pending_dir = VAULT_PATH / "Approvals" / "Pending"
    pending_count = len(list(pending_dir.glob("LINKEDIN_POST_*.md"))) if pending_dir.exists() else 0

    # Count published posts
    posts_dir = VAULT_PATH / "LinkedIn_Posts"
    published_count = len(list(posts_dir.glob("POSTED_*.md"))) if posts_dir.exists() else 0
    draft_count = len(list(posts_dir.glob("DRAFT_*.md"))) if posts_dir.exists() else 0

    return (
        f"LinkedIn session: ACTIVE (cookies file found)\n"
        f"Cookies file: {COOKIES_FILE.name}\n\n"
        f"Stats:\n"
        f"  Pending approval: {pending_count} posts\n"
        f"  Published posts: {published_count}\n"
        f"  Drafts: {draft_count}"
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
