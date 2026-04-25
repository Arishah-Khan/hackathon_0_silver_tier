"""AI Employee Orchestrator - Master process for Silver Tier.

Manages all watchers, scheduling, and process lifecycle.
Runs as the main entry point for the AI Employee system.

Features:
- Starts and manages all watcher processes
- Handles scheduled tasks (daily briefing, LinkedIn posts)
- Monitors /Approvals/Approved folder for HITL actions
- Graceful shutdown and restart
"""

import logging
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import schedule

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("orchestrator.log"),
    ],
)
logger = logging.getLogger("Orchestrator")

VAULT_PATH = Path(__file__).parent


class Orchestrator:
    """Master orchestrator for the AI Employee system."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.watchers: dict[str, threading.Thread] = {}
        self.running = True

    def start_filesystem_watcher(self):
        """Start the file system watcher in a thread."""
        from watchers.filesystem_watcher import FileSystemWatcher

        def run_watcher():
            try:
                watcher = FileSystemWatcher(str(self.vault_path))
                watcher.run()
            except Exception as e:
                logger.error(f"FileSystem Watcher error: {e}")

        thread = threading.Thread(target=run_watcher, name="FileSystemWatcher", daemon=True)
        thread.start()
        self.watchers["filesystem"] = thread
        logger.info("FileSystem Watcher started")

    def start_gmail_watcher(self):
        """Start the Gmail watcher in a thread."""
        credentials = self.vault_path / "credentials.json"
        if not credentials.exists():
            logger.warning(
                "Gmail Watcher skipped - credentials.json not found. "
                "Download from Google Cloud Console to enable."
            )
            return

        from watchers.gmail_watcher import GmailWatcher

        def run_watcher():
            try:
                watcher = GmailWatcher(str(self.vault_path))
                watcher.run()
            except Exception as e:
                logger.error(f"Gmail Watcher error: {e}")

        thread = threading.Thread(target=run_watcher, name="GmailWatcher", daemon=True)
        thread.start()
        self.watchers["gmail"] = thread
        logger.info("Gmail Watcher started")

    def start_approval_watcher(self):
        """Start the approval watcher in a thread."""
        from watchers.approval_watcher import ApprovalWatcher

        def run_watcher():
            try:
                watcher = ApprovalWatcher(str(self.vault_path))
                watcher.run()
            except Exception as e:
                logger.error(f"Approval Watcher error: {e}")

        thread = threading.Thread(target=run_watcher, name="ApprovalWatcher", daemon=True)
        thread.start()
        self.watchers["approval"] = thread
        logger.info("Approval Watcher started")

    def start_whatsapp_watcher(self):
        """Start the WhatsApp watcher in a thread."""
        session_path = self.vault_path / ".whatsapp_session"
        if not session_path.exists():
            logger.warning(
                "WhatsApp Watcher skipped - .whatsapp_session/ not found. "
                "Run 'python watchers/whatsapp_watcher.py' first to scan QR code."
            )
            return

        from watchers.whatsapp_watcher import WhatsAppWatcher

        def run_watcher():
            try:
                watcher = WhatsAppWatcher(str(self.vault_path))
                watcher.run()
            except Exception as e:
                logger.error(f"WhatsApp Watcher error: {e}")

        thread = threading.Thread(target=run_watcher, name="WhatsAppWatcher", daemon=True)
        thread.start()
        self.watchers["whatsapp"] = thread
        logger.info("WhatsApp Watcher started")

    def start_linkedin_watcher(self):
        """Start the LinkedIn watcher in a thread."""
        session_path = self.vault_path / ".linkedin_session"
        cookies_file = self.vault_path / ".linkedin_cookies.json"
        if not session_path.exists() and not cookies_file.exists():
            logger.warning(
                "LinkedIn Watcher skipped - no session found. "
                "Run 'uv run python scripts/linkedin_setup.py' first to log in."
            )
            return

        from watchers.linkedin_watcher import LinkedInWatcher

        def run_watcher():
            try:
                watcher = LinkedInWatcher(str(self.vault_path))
                watcher.run()
            except Exception as e:
                logger.error(f"LinkedIn Watcher error: {e}")

        thread = threading.Thread(target=run_watcher, name="LinkedInWatcher", daemon=True)
        thread.start()
        self.watchers["linkedin"] = thread
        logger.info("LinkedIn Watcher started")

    def setup_schedules(self):
        """Setup scheduled tasks."""
        # Daily morning briefing at 8:00 AM
        schedule.every().day.at("08:00").do(self.generate_daily_briefing)

        # Weekly LinkedIn post on Monday and Thursday
        schedule.every().monday.at("10:00").do(self.trigger_linkedin_post)
        schedule.every().thursday.at("14:00").do(self.trigger_linkedin_post)

        # Weekly audit on Sunday night
        schedule.every().sunday.at("21:00").do(self.generate_weekly_audit)

        # Health check every 5 minutes
        schedule.every(5).minutes.do(self.health_check)

        logger.info("Scheduled tasks configured")

    def generate_daily_briefing(self):
        """Generate a daily briefing in the vault."""
        now = datetime.now()
        briefing_dir = self.vault_path / "Briefings"
        briefing_dir.mkdir(exist_ok=True)

        # Count items in each folder
        needs_action_count = len(list((self.vault_path / "Needs_Action").glob("*.md")))
        plans_count = len(list((self.vault_path / "Plans").glob("*.md")))
        done_count = len(list((self.vault_path / "Done").glob("*")))
        pending_approval_count = len(list((self.vault_path / "Approvals" / "Pending").glob("*.md")))

        briefing = f"""---
generated: {now.isoformat()}
type: daily_briefing
---

# Daily Briefing - {now.strftime('%A, %B %d, %Y')}

## System Status
- File Watcher: {'Running' if self.watchers.get('filesystem', None) and self.watchers['filesystem'].is_alive() else 'Stopped'}
- Gmail Watcher: {'Running' if self.watchers.get('gmail', None) and self.watchers['gmail'].is_alive() else 'Not Active'}
- Approval Watcher: {'Running' if self.watchers.get('approval', None) and self.watchers['approval'].is_alive() else 'Stopped'}
- WhatsApp Watcher: {'Running' if self.watchers.get('whatsapp', None) and self.watchers['whatsapp'].is_alive() else 'Not Active'}
- LinkedIn Watcher: {'Running' if self.watchers.get('linkedin', None) and self.watchers['linkedin'].is_alive() else 'Not Active'}

## Queue Status
| Queue | Count |
|-------|-------|
| Needs Action | {needs_action_count} |
| Active Plans | {plans_count} |
| Pending Approval | {pending_approval_count} |
| Completed (Done) | {done_count} |

## Action Items
{'- No items need attention' if needs_action_count == 0 else f'- {needs_action_count} item(s) need your attention in /Needs_Action'}
{'- No pending approvals' if pending_approval_count == 0 else f'- {pending_approval_count} item(s) awaiting approval in /Approvals/Pending'}

---
*Generated by AI Employee Orchestrator*
"""
        filepath = briefing_dir / f"{now.strftime('%Y-%m-%d')}_Daily_Briefing.md"
        filepath.write_text(briefing, encoding="utf-8")
        logger.info(f"Daily briefing generated: {filepath.name}")
        self._log_action("daily_briefing", filepath.name)

    def trigger_linkedin_post(self):
        """Create a trigger file for LinkedIn posting (Claude handles content generation)."""
        now = datetime.now()
        trigger = f"""---
type: linkedin_post_trigger
created: {now.isoformat()}
status: pending
---

## LinkedIn Post Needed

A scheduled LinkedIn post is due. Please generate business content and create a post.

### Instructions for Claude
1. Read /Business_Goals.md for context (if exists)
2. Generate relevant business content
3. Create approval request in /Approvals/Pending/
4. Wait for human approval before posting
"""
        filepath = self.vault_path / "Needs_Action" / f"LINKEDIN_TRIGGER_{now.strftime('%Y%m%d_%H%M%S')}.md"
        filepath.write_text(trigger, encoding="utf-8")
        logger.info("LinkedIn post trigger created")
        self._log_action("linkedin_trigger", "Scheduled post trigger created")

    def generate_weekly_audit(self):
        """Generate a weekly audit summary."""
        now = datetime.now()
        briefing_dir = self.vault_path / "Briefings"
        briefing_dir.mkdir(exist_ok=True)

        done_files = list((self.vault_path / "Done").glob("*"))
        done_count = len(done_files)

        audit = f"""---
generated: {now.isoformat()}
type: weekly_audit
---

# Weekly Audit - Week of {now.strftime('%B %d, %Y')}

## Summary
- Total items processed this week: {done_count}
- System uptime: Active

## Recommendations
- Review /Approvals/Pending for any stale approvals
- Check /Logs for any errors
- Update Business_Goals.md if needed

---
*Generated by AI Employee Orchestrator*
"""
        filepath = briefing_dir / f"{now.strftime('%Y-%m-%d')}_Weekly_Audit.md"
        filepath.write_text(audit, encoding="utf-8")
        logger.info(f"Weekly audit generated: {filepath.name}")

    def health_check(self):
        """Check health of all watchers and restart if needed."""
        for name, thread in self.watchers.items():
            if not thread.is_alive():
                logger.warning(f"{name} watcher died, restarting...")
                if name == "filesystem":
                    self.start_filesystem_watcher()
                elif name == "gmail":
                    self.start_gmail_watcher()
                elif name == "approval":
                    self.start_approval_watcher()
                elif name == "whatsapp":
                    self.start_whatsapp_watcher()
                elif name == "linkedin":
                    self.start_linkedin_watcher()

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

    def run(self):
        """Start all components and run the orchestrator loop."""
        logger.info("=" * 50)
        logger.info("AI Employee Orchestrator - Silver Tier")
        logger.info(f"Vault: {self.vault_path}")
        logger.info("=" * 50)

        # Ensure all folders exist
        for folder in [
            "Inbox", "Needs_Action", "Done", "Plans", "Logs",
            "Drop_Folder", "Approvals",
            "Briefings", "LinkedIn_Posts",
        ]:
            (self.vault_path / folder).mkdir(exist_ok=True)

        # Start watchers
        self.start_filesystem_watcher()
        self.start_gmail_watcher()
        self.start_approval_watcher()
        self.start_whatsapp_watcher()
        self.start_linkedin_watcher()

        # Setup scheduled tasks
        self.setup_schedules()

        # Generate initial briefing
        self.generate_daily_briefing()

        logger.info("All systems online. Press Ctrl+C to stop.")

        # Handle graceful shutdown
        def signal_handler(sig, frame):
            logger.info("Shutdown signal received...")
            self.running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # Main loop - run scheduled tasks
        while self.running:
            schedule.run_pending()
            time.sleep(1)

        logger.info("Orchestrator stopped.")


if __name__ == "__main__":
    vault = sys.argv[1] if len(sys.argv) > 1 else str(VAULT_PATH)
    orchestrator = Orchestrator(vault)
    orchestrator.run()
