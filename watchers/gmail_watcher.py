"""Gmail Watcher - Monitors Gmail for unread important emails.

Creates raw .md files in /Inbox when new emails are detected.
/process-inbox skill then analyzes and moves them to /Needs_Action.
Requires Gmail API credentials (OAuth2).

Setup:
1. Go to Google Cloud Console -> Enable Gmail API
2. Create OAuth2 credentials (Desktop App)
3. Download credentials.json to vault root
4. Run this script once to authenticate (opens browser)
5. token.json will be saved for future use
"""

import logging
from datetime import datetime
from pathlib import Path
from base64 import urlsafe_b64decode

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from watchers.base_watcher import BaseWatcher

logger = logging.getLogger("GmailWatcher")

# Gmail API scopes - read-only for watching, send for MCP
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]


class GmailWatcher(BaseWatcher):
    """Watches Gmail for unread important emails and creates action files."""

    def __init__(self, vault_path: str, credentials_path: str | None = None):
        super().__init__(vault_path, check_interval=120)
        self.vault_path = Path(vault_path)
        self.credentials_path = Path(credentials_path or self.vault_path / "credentials.json")
        self.token_path = self.vault_path / "token.json"
        self.processed_ids: set[str] = set()
        self.service = None
        self._authenticate()

    def _authenticate(self):
        """Authenticate with Gmail API using OAuth2."""
        creds = None

        # Load existing token
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)

        # Refresh or create new credentials
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not self.credentials_path.exists():
                    logger.error(
                        f"credentials.json not found at {self.credentials_path}. "
                        "Download it from Google Cloud Console."
                    )
                    raise FileNotFoundError(
                        f"Gmail credentials not found: {self.credentials_path}"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_path), SCOPES
                )
                creds = flow.run_local_server(port=0)

            # Save token for next run
            self.token_path.write_text(creds.to_json())
            logger.info("Gmail authentication successful, token saved.")

        self.service = build("gmail", "v1", credentials=creds)
        logger.info("Gmail API service initialized.")

    def check_for_updates(self) -> list:
        """Check for unread important emails."""
        if not self.service:
            logger.error("Gmail service not initialized")
            return []

        try:
            results = (
                self.service.users()
                .messages()
                .list(userId="me", q="is:unread is:important", maxResults=10)
                .execute()
            )
            messages = results.get("messages", [])
            new_messages = [m for m in messages if m["id"] not in self.processed_ids]

            if new_messages:
                logger.info(f"Found {len(new_messages)} new unread important emails")

            return new_messages
        except Exception as e:
            logger.error(f"Error checking Gmail: {e}")
            return []

    def create_action_file(self, message) -> Path:
        """Create an action .md file for an email."""
        msg_id = message["id"]

        try:
            msg = (
                self.service.users()
                .messages()
                .get(userId="me", id=msg_id, format="full")
                .execute()
            )
        except Exception as e:
            logger.error(f"Error fetching message {msg_id}: {e}")
            return None

        # Extract headers
        headers = {}
        for h in msg.get("payload", {}).get("headers", []):
            headers[h["name"].lower()] = h["value"]

        sender = headers.get("from", "Unknown")
        subject = headers.get("subject", "No Subject")
        date = headers.get("date", "Unknown")
        snippet = msg.get("snippet", "")

        # Extract body text
        body = self._extract_body(msg.get("payload", {}))

        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")

        # Determine priority based on labels
        labels = msg.get("labelIds", [])
        priority = "high" if "IMPORTANT" in labels else "medium"

        content = f"""---
type: email
from: {sender}
subject: {subject}
received: {date}
gmail_id: {msg_id}
priority: {priority}
status: pending
detected: {now.isoformat()}
---

## Email: {subject}

**From:** {sender}
**Date:** {date}
**Priority:** {priority}

### Content
{snippet}

{body[:2000] if body else ""}

### Suggested Actions
- [ ] Reply to sender
- [ ] Forward to relevant party
- [ ] Archive after processing
"""
        # Sanitize subject for filename
        safe_subject = "".join(c if c.isalnum() or c in "- _" else "_" for c in subject[:40])
        filepath = self.inbox / f"EMAIL_{timestamp}_{safe_subject}.md"
        filepath.write_text(content, encoding="utf-8")

        self.processed_ids.add(msg_id)
        self._log_action("email_received", f"{sender} - {subject}")

        logger.info(f"Inbox file created: {filepath.name}")
        return filepath

    def _extract_body(self, payload: dict) -> str:
        """Extract plain text body from email payload."""
        body = ""

        if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
            body = urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")
        elif payload.get("parts"):
            for part in payload["parts"]:
                if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                    body = urlsafe_b64decode(part["body"]["data"]).decode(
                        "utf-8", errors="replace"
                    )
                    break

        return body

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
    watcher = GmailWatcher(vault)
    watcher.run()
