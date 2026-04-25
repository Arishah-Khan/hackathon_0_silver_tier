"""WhatsApp MCP Server - Provides WhatsApp capabilities to Claude Code via Playwright.

Tools:
  - send_whatsapp_message: Send a WhatsApp message to a contact (after approval)
  - create_message_approval: Create HITL approval request (use BEFORE sending)
  - get_session_status: Check if WhatsApp Web session is active

Setup:
  1. Run: uv run python scripts/whatsapp_setup.py
  2. Scan QR code in the browser window - session saved to .whatsapp_session/
  3. Configure in .mcp.json
  4. All messages go through HITL: Pending_Approval -> Approved -> send_whatsapp_message

Note: WhatsApp watcher must NOT be running when MCP sends messages
      (both share the same .whatsapp_session directory).
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("WhatsAppMCP")

VAULT_PATH = Path(__file__).parent.parent
SESSION_PATH = VAULT_PATH / ".whatsapp_session"

mcp = FastMCP("whatsapp-mcp")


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


def _kill_stale_chrome(session_path: Path):
    """Kill any Chrome process holding the WhatsApp session."""
    import subprocess
    try:
        result = subprocess.run(
            ["wmic", "process", "where",
             f'name="chrome.exe" and CommandLine like "%{session_path.name}%"',
             "get", "ProcessId", "/format:value"],
            capture_output=True, text=True, timeout=10
        )
        for line in result.stdout.splitlines():
            if line.startswith("ProcessId=") and line.strip() != "ProcessId=":
                pid = line.split("=")[1].strip()
                if pid:
                    subprocess.run(["taskkill", "/F", "/PID", pid],
                                   capture_output=True, timeout=5)
                    logger.info(f"Killed stale Chrome PID {pid}")
    except Exception as e:
        logger.debug(f"Chrome kill attempt: {e}")

    time.sleep(1)
    for lock_file in [
        session_path / "Default" / "LOCK",
        session_path / "Default" / "SingletonLock",
        session_path / "SingletonLock",
        session_path / "lockfile",
    ]:
        if lock_file.exists():
            try:
                lock_file.unlink()
            except Exception:
                pass


@mcp.tool()
async def send_whatsapp_message(contact_name: str, message: str) -> str:
    """Send a WhatsApp message to a contact using saved Playwright session.

    IMPORTANT: Only call this after human approval via /check-approvals.
    The message should come from an approved /Approved/WHATSAPP_MSG_*.md file.

    Args:
        contact_name: The exact name of the contact as it appears in WhatsApp
        message: The message text to send
    """
    if not SESSION_PATH.exists():
        return (
            "ERROR: WhatsApp session not found.\n"
            "Run: uv run python scripts/whatsapp_setup.py\n"
            "Then scan the QR code in the browser."
        )

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "ERROR: Playwright not installed. Run: uv run playwright install chromium"

    _kill_stale_chrome(SESSION_PATH)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch_persistent_context(
                str(SESSION_PATH),
                channel="chrome",
                headless=False,
                slow_mo=200,
                ignore_default_args=["--enable-unsafe-swiftshader", "--no-sandbox"],
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--window-size=1280,720",
                ],
            )
            page = browser.pages[0] if browser.pages else await browser.new_page()
            await page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )

            # Navigate to WhatsApp Web
            await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)

            # Check if session is still valid (QR code shown = session expired)
            try:
                await page.wait_for_selector(
                    '[data-testid="chat-list"], [aria-label="Chat list"]',
                    timeout=30000,
                )
            except Exception:
                await browser.close()
                return (
                    "ERROR: WhatsApp session expired or QR code required.\n"
                    "Run: uv run python scripts/whatsapp_setup.py to re-authenticate."
                )

            await page.wait_for_timeout(2000)

            # Search for the contact
            search_box = None
            for selector in [
                '[data-testid="chat-list-search"]',
                '[aria-label="Search input textbox"]',
                'div[title="Search input textbox"]',
                '[data-testid="search"]',
                'div[contenteditable="true"][data-tab="3"]',
                'div[role="textbox"][aria-label="Search input textbox"]',
            ]:
                try:
                    await page.wait_for_selector(selector, timeout=5000)
                    search_box = await page.query_selector(selector)
                    if search_box:
                        break
                except Exception:
                    continue

            if not search_box:
                await browser.close()
                return "ERROR: Could not find WhatsApp search box. UI may have changed."

            await search_box.click()
            await page.wait_for_timeout(500)
            await search_box.fill(contact_name)
            await page.wait_for_timeout(2000)

            # Click on the first matching contact
            contact_found = False
            for selector in [
                f'[title="{contact_name}"]',
                '[data-testid="cell-frame-title"]',
                'span[title]',
            ]:
                try:
                    result = await page.query_selector(selector)
                    if result:
                        await result.click()
                        contact_found = True
                        break
                except Exception:
                    continue

            if not contact_found:
                await browser.close()
                return (
                    f"ERROR: Contact '{contact_name}' not found in WhatsApp.\n"
                    "Make sure the name matches exactly as shown in WhatsApp."
                )

            await page.wait_for_timeout(3000)

            # Find the message input box
            msg_box = None
            for selector in [
                '[data-testid="conversation-compose-box-input"]',
                'div[aria-label="Type a message"]',
                'div[title="Type a message"]',
                'footer div[contenteditable="true"]',
                'div[contenteditable="true"][data-tab="10"]',
                'div[contenteditable="true"][data-tab="1"]',
                '.copyable-text.selectable-text[contenteditable="true"]',
                'div[contenteditable="true"][spellcheck="true"]',
            ]:
                try:
                    await page.wait_for_selector(selector, timeout=5000)
                    msg_box = await page.query_selector(selector)
                    if msg_box:
                        break
                except Exception:
                    continue

            if not msg_box:
                await browser.close()
                return "ERROR: Could not find WhatsApp message input box. UI may have changed."

            # Type and send the message
            await msg_box.click()
            await page.wait_for_timeout(500)
            # Use type() for ElementHandle (press_sequentially is Locator-only)
            await msg_box.type(message, delay=20)
            await page.wait_for_timeout(500)
            await msg_box.press("Enter")
            await page.wait_for_timeout(2000)

            await browser.close()

        log_action("whatsapp_sent", f"To: {contact_name} | {message[:60]}")
        logger.info(f"WhatsApp message sent to {contact_name}")
        return (
            f"SUCCESS: WhatsApp message sent!\n"
            f"To: {contact_name}\n"
            f"Message: {message[:120]}"
        )

    except Exception as e:
        log_action("whatsapp_send_error", str(e)[:80])
        logger.error(f"Error sending WhatsApp message: {e}")
        return f"ERROR sending WhatsApp message: {e}"


@mcp.tool()
def create_message_approval(
    contact_name: str,
    message: str,
    reason: str = "reply",
) -> str:
    """Create a Human-in-the-Loop approval request for a WhatsApp message.

    ALWAYS use this before sending. Human must move file to /Approved before sending.

    Args:
        contact_name: The WhatsApp contact name (exact match)
        message: The message text to send
        reason: Why this message is being sent (reply, follow_up, payment_info, etc.)
    """
    pending_dir = VAULT_PATH / "Approvals" / "Pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    approval_content = f"""---
type: approval_request
action: whatsapp_message
contact: {contact_name}
reason: {reason}
created: {now.isoformat()}
expires: {now.strftime('%Y-%m-%d')}T23:59:59
status: pending
---

## WhatsApp Message Approval Request

### Message Details

**To:** {contact_name}
**Reason:** {reason}
**Created:** {now.strftime('%Y-%m-%d %H:%M')}

### Message Content

> {message}

### Instructions
**To Approve:** Move this file to the `/Approved` folder.
**To Reject:** Move this file to the `/Rejected` folder.

---
*Generated by AI Employee - WhatsApp MCP Server*
"""

    filepath = pending_dir / f"WHATSAPP_MSG_{timestamp}.md"
    filepath.write_text(approval_content, encoding="utf-8")

    log_action("whatsapp_approval_created", f"To: {contact_name} | {message[:60]}")
    logger.info(f"WhatsApp approval request created: {filepath.name}")

    return (
        f"Approval request created: {filepath.name}\n"
        f"To: {contact_name}\n"
        f"Message: {message[:120]}\n\n"
        f"Move the file to /Approvals/Approved folder to send.\n"
        f"Or move to /Approvals/Rejected to discard."
    )


@mcp.tool()
def get_session_status() -> str:
    """Check if WhatsApp Web Playwright session is active and ready for messaging."""
    if not SESSION_PATH.exists():
        return (
            "WhatsApp session: NOT FOUND\n"
            "Action required: uv run python scripts/whatsapp_setup.py"
        )

    session_files = list(SESSION_PATH.rglob("*"))
    if not session_files:
        return (
            "WhatsApp session: EMPTY\n"
            "Action required: uv run python scripts/whatsapp_setup.py"
        )

    # Count pending approvals
    pending_dir = VAULT_PATH / "Approvals" / "Pending"
    pending_count = (
        len(list(pending_dir.glob("WHATSAPP_MSG_*.md")))
        if pending_dir.exists()
        else 0
    )

    # Count seen messages
    seen_file = VAULT_PATH / ".whatsapp_seen.json"
    seen_count = 0
    if seen_file.exists():
        try:
            seen_count = len(json.loads(seen_file.read_text(encoding="utf-8")))
        except Exception:
            pass

    return (
        f"WhatsApp session: ACTIVE\n"
        f"Session path: {SESSION_PATH}\n\n"
        f"Stats:\n"
        f"  Pending approval: {pending_count} messages\n"
        f"  Messages seen (history): {seen_count}"
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
