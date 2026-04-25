"""LinkedIn Watcher - Monitors LinkedIn for new messages and notifications.

Uses Playwright for browser automation with persistent session.
Also provides LinkedIn posting capability for auto-posting business content.

Setup:
1. Run: playwright install chromium
2. First run will open LinkedIn login page - log in manually
3. Session is saved for future headless runs
"""

import logging
from datetime import datetime
from pathlib import Path

from watchers.base_watcher import BaseWatcher

logger = logging.getLogger("LinkedInWatcher")


class LinkedInWatcher(BaseWatcher):
    """Watches LinkedIn for new messages/notifications and supports posting."""

    def __init__(self, vault_path: str, session_path: str | None = None):
        super().__init__(vault_path, check_interval=300)  # Check every 5 minutes
        self.vault_path = Path(vault_path)
        self.session_path = Path(
            session_path or self.vault_path / ".linkedin_session"
        )
        self.cookies_file = self.vault_path / ".linkedin_cookies.json"
        self.keywords = ["urgent", "opportunity", "invoice", "payment", "project", "pricing", "proposal"]

    def check_for_updates(self) -> list:
        """Check LinkedIn for new messages with important keywords."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.error("Playwright not installed. Run: uv run playwright install chromium")
            return []

        messages = []

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                # Load saved cookies
                import json
                if self.cookies_file.exists():
                    storage = json.loads(self.cookies_file.read_text(encoding="utf-8"))
                    context = browser.new_context(
                        viewport={"width": 1280, "height": 720},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                        storage_state=storage,
                    )
                else:
                    logger.warning("LinkedIn cookies not found. Run linkedin_setup.py first.")
                    return []
                page = context.new_page()
                page.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                )

                # Navigate to LinkedIn messaging
                page.goto("https://www.linkedin.com/messaging/", wait_until="networkidle", timeout=30000)

                # Check if session expired
                if "login" in page.url.lower() or "checkpoint" in page.url.lower():
                    logger.warning("LinkedIn session expired. Run linkedin_setup.py to re-login.")
                    context.close()
                    browser.close()
                    return []

                # Wait for message list to load
                page.wait_for_selector(".msg-conversations-container__conversations-list", timeout=15000)

                # Find unread conversations
                unread_items = page.query_selector_all(".msg-conversation-card--unread")

                for item in unread_items[:5]:  # Process max 5 at a time
                    try:
                        sender_el = item.query_selector(".msg-conversation-card__participant-names")
                        preview_el = item.query_selector(".msg-conversation-card__message-snippet")

                        sender = sender_el.inner_text().strip() if sender_el else "Unknown"
                        preview = preview_el.inner_text().strip() if preview_el else ""

                        # Check if message contains important keywords
                        text_lower = preview.lower()
                        matched_keywords = [kw for kw in self.keywords if kw in text_lower]

                        if matched_keywords:
                            messages.append({
                                "sender": sender,
                                "preview": preview,
                                "keywords": matched_keywords,
                                "platform": "linkedin",
                            })
                    except Exception as e:
                        logger.warning(f"Error parsing message item: {e}")
                        continue

                context.close()
                browser.close()

        except Exception as e:
            logger.error(f"Error checking LinkedIn: {e}")

        if messages:
            logger.info(f"Found {len(messages)} important LinkedIn messages")

        return messages

    def create_action_file(self, item) -> Path:
        """Create an action .md file for a LinkedIn message."""
        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        sender = item["sender"]
        safe_sender = "".join(c if c.isalnum() or c in "- _" else "_" for c in sender[:30])

        content = f"""---
type: linkedin_message
from: {sender}
keywords: {', '.join(item['keywords'])}
detected: {now.isoformat()}
priority: high
status: pending
---

## LinkedIn Message from {sender}

**From:** {sender}
**Preview:** {item['preview']}
**Keywords Matched:** {', '.join(item['keywords'])}
**Detected:** {now.strftime('%Y-%m-%d %H:%M')}

### Suggested Actions
- [ ] Reply to {sender} on LinkedIn
- [ ] Create follow-up task
- [ ] Add to CRM/contacts if new lead
"""

        filepath = self.inbox / f"LINKEDIN_{timestamp}_{safe_sender}.md"
        filepath.write_text(content, encoding="utf-8")

        self._log_action("linkedin_message_received", f"{sender}: {item['preview'][:60]}")
        logger.info(f"Inbox file created: {filepath.name}")
        return filepath

    def post_to_linkedin(self, content: str) -> bool:
        """Post content to LinkedIn feed.

        Args:
            content: The text to post on LinkedIn

        Returns:
            True if posted successfully, False otherwise
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.error("Playwright not installed.")
            return False

        try:
            with sync_playwright() as p:
                session_has_data = any(self.session_path.iterdir()) if self.session_path.exists() else False
                browser = p.chromium.launch_persistent_context(
                    str(self.session_path),
                    headless=session_has_data,
                    viewport={"width": 1280, "height": 720},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    args=["--disable-blink-features=AutomationControlled"],
                )
                page = browser.pages[0] if browser.pages else browser.new_page()

                # Go to LinkedIn feed
                page.goto("https://www.linkedin.com/feed/", wait_until="networkidle", timeout=30000)

                # Click "Start a post" button
                page.click("button.share-box-feed-entry__trigger", timeout=10000)

                # Wait for post modal
                page.wait_for_selector(".ql-editor", timeout=10000)

                # Type the content
                editor = page.query_selector(".ql-editor")
                editor.fill(content)

                # Click Post button
                page.click("button.share-actions__primary-action", timeout=10000)

                # Wait for post to complete
                page.wait_for_timeout(3000)

                browser.close()
                logger.info("LinkedIn post published successfully")
                self._log_action("linkedin_post", content[:60])
                return True

        except Exception as e:
            logger.error(f"Error posting to LinkedIn: {e}")
            return False

    def _log_action(self, action_type: str, target: str):
        """Log action to daily log file."""
        logs_dir = self.vault_path / "Logs"
        logs_dir.mkdir(exist_ok=True)

        today = datetime.now().strftime("%Y-%m-%d")
        log_file = logs_dir / f"{today}.md"

        log_entry = (
            f"- [{datetime.now().strftime('%H:%M:%S')}] "
            f"**{action_type}**: {target}\n"
        )

        with open(log_file, "a", encoding="utf-8") as f:
            if log_file.stat().st_size == 0:
                f.write(f"# Activity Log - {today}\n\n")
            f.write(log_entry)


if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    vault = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent.parent)
    watcher = LinkedInWatcher(vault)
    watcher.run()
