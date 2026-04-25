"""WhatsApp Watcher - Monitors WhatsApp Web for new messages.

Architecture: Browser opens ONCE and stays running (no open/close cycles).
Checks messages every 30 seconds on the same page.

Flow:
  Detects message → writes raw .md to /Inbox
  /process-inbox skill → analyzes, moves to /Needs_Action

Setup:
1. Run: uv run python scripts/whatsapp_setup.py
2. Scan QR code in the browser window
3. This watcher then runs headlessly in background
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from watchers.base_watcher import BaseWatcher

logger = logging.getLogger("WhatsAppWatcher")


class WhatsAppWatcher(BaseWatcher):
    """Watches WhatsApp Web for new messages with important keywords."""

    def __init__(self, vault_path: str, session_path: str | None = None):
        super().__init__(vault_path, check_interval=30)
        self.vault_path = Path(vault_path)
        self.session_path = Path(
            session_path or self.vault_path / ".whatsapp_session"
        )
        self.session_path.mkdir(exist_ok=True)
        self.keywords = [
            "urgent", "asap", "invoice", "payment", "help", "bank",
            "account", "iban", "transfer", "detail", "send", "receive",
            "rupee", "rs.", "pkr",
        ]
        self._seen_file = self.vault_path / ".whatsapp_seen.json"
        self._seen: set = self._load_seen()

        # Long-running browser state
        self._pw = None
        self._browser = None
        self._page = None
        self._chrome_proc = None

    def _load_seen(self) -> set:
        if self._seen_file.exists():
            try:
                return set(json.loads(self._seen_file.read_text(encoding="utf-8")))
            except Exception:
                return set()
        return set()

    def _save_seen(self):
        self._seen_file.write_text(json.dumps(list(self._seen)), encoding="utf-8")

    def _make_key(self, sender: str, preview: str) -> str:
        return f"{sender}::{preview[:60].strip()}"

    def _kill_existing_chrome(self):
        """Kill any Chrome process using our whatsapp session dir."""
        import subprocess
        try:
            session_str = str(self.session_path).replace("\\", "\\\\")
            result = subprocess.run(
                ["wmic", "process", "where",
                 f'name="chrome.exe" and CommandLine like "%{self.session_path.name}%"',
                 "get", "ProcessId", "/format:value"],
                capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.splitlines():
                if line.startswith("ProcessId=") and line.strip() != "ProcessId=":
                    pid = line.split("=")[1].strip()
                    if pid:
                        subprocess.run(["taskkill", "/F", "/PID", pid],
                                       capture_output=True, timeout=5)
                        logger.info(f"Killed Chrome PID {pid} holding WhatsApp session")
        except Exception as e:
            logger.debug(f"Chrome kill attempt: {e}")

        # Also remove stale lock files
        import time
        time.sleep(1)
        for lock_file in [
            self.session_path / "Default" / "LOCK",
            self.session_path / "Default" / "SingletonLock",
            self.session_path / "SingletonLock",
            self.session_path / "lockfile",
        ]:
            if lock_file.exists():
                try:
                    lock_file.unlink()
                except Exception:
                    pass

    def _start_browser(self) -> bool:
        """Start Chrome with persistent session. Returns True on success."""
        # Kill any stale Chrome holding our session
        self._kill_existing_chrome()

        try:
            from playwright.sync_api import sync_playwright

            logger.info("Starting WhatsApp browser session...")
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch_persistent_context(
                str(self.session_path),
                channel="chrome",
                headless=False,
                slow_mo=100,
                # Remove flags that crash system Chrome
                ignore_default_args=["--enable-unsafe-swiftshader", "--no-sandbox"],
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--window-size=800,600",
                ],
            )
            self._page = self._browser.pages[0] if self._browser.pages else self._browser.new_page()
            self._page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )

            logger.info("Navigating to WhatsApp Web...")
            self._page.goto(
                "https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000
            )
            self._page.wait_for_selector(
                '[data-testid="chat-list"], [aria-label="Chat list"]',
                timeout=60000,
            )
            logger.info("WhatsApp Web loaded. Monitoring started.")
            return True

        except Exception as e:
            logger.error(f"Failed to start WhatsApp browser: {e}")
            self._cleanup_browser()
            return False

    def _cleanup_browser(self):
        """Close browser and reset state."""
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        try:
            if self._chrome_proc:
                self._chrome_proc.terminate()
        except Exception:
            pass
        self._browser = None
        self._page = None
        self._pw = None
        self._chrome_proc = None

    def _is_browser_alive(self) -> bool:
        """Check if browser is still running."""
        try:
            if not self._page:
                return False
            _ = self._page.url  # Will throw if browser is closed
            return True
        except Exception:
            return False

    def check_for_updates(self) -> list:
        """Check WhatsApp Web for unread messages with important keywords."""
        messages = []

        # Start browser if not running
        if not self._is_browser_alive():
            if not self._start_browser():
                return []

        try:
            # Reload page to get fresh messages
            self._page.reload(wait_until="domcontentloaded", timeout=30000)
            self._page.wait_for_selector(
                '[data-testid="chat-list"], [aria-label="Chat list"]',
                timeout=30000,
            )
            self._page.wait_for_timeout(2000)

            # Get all chat rows from sidebar
            chat_rows = self._page.query_selector_all("#pane-side > div > div > div")

            for row in chat_rows:
                try:
                    unread_badge = row.query_selector('[aria-label*="unread"]')
                    if not unread_badge:
                        continue
                    full_text = row.inner_text()
                    if any(kw in full_text.lower() for kw in self.keywords):
                        lines = [l.strip() for l in full_text.splitlines() if l.strip()]
                        sender = lines[0] if lines else "Unknown"
                        msg_lines = [
                            l for l in lines[1:]
                            if not l.replace(":", "").replace(" ", "").replace("am", "").replace("pm", "").isdigit()
                            and len(l) > 3
                        ]
                        preview = msg_lines[0] if msg_lines else full_text[:100]
                        key = self._make_key(sender, preview)
                        if key in self._seen:
                            logger.debug(f"Skipping already-seen message from {sender}")
                            continue
                        messages.append({"text": full_text, "sender": sender, "preview": preview, "key": key})
                except Exception:
                    continue

        except Exception as e:
            logger.error(f"Error checking WhatsApp messages: {e}")
            # Browser might have died, reset so it restarts next cycle
            self._cleanup_browser()

        if messages:
            logger.info(f"Found {len(messages)} important WhatsApp messages")

        return messages

    def create_action_file(self, item) -> Path:
        """Create an action .md file in Needs_Action for a WhatsApp message."""
        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        text = item.get("text", "")
        sender = item.get("sender", "Unknown")
        preview = item.get("preview", text[:200])
        matched_keywords = [kw for kw in self.keywords if kw in text.lower()]

        content = f"""---
type: whatsapp
sender: {sender}
keywords: {', '.join(matched_keywords)}
detected: {now.isoformat()}
priority: high
status: pending
---

## WhatsApp Message Detected

**Sender:** {sender}
**Message:** {preview}
**Keywords Matched:** {', '.join(matched_keywords)}
**Detected:** {now.strftime('%Y-%m-%d %H:%M')}

### Suggested Actions
- [ ] Reply to sender on WhatsApp
- [ ] Create follow-up task if needed
- [ ] Forward to relevant party
"""

        filepath = self.inbox / f"WHATSAPP_{timestamp}.md"
        filepath.write_text(content, encoding="utf-8")

        key = item.get("key") or self._make_key(sender, preview)
        self._seen.add(key)
        self._save_seen()

        self._log_action("whatsapp_message_received", text[:60])
        logger.info(f"Inbox file created: {filepath.name}")
        return filepath

    def stop(self):
        """Stop the watcher and close browser."""
        self._cleanup_browser()
        super().stop()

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
    watcher = WhatsAppWatcher(vault)
    watcher.run()
