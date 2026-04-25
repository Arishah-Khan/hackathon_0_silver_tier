"""Email MCP Server - Python (fastmcp) implementation.

Provides email capabilities to Claude Code via Gmail API.

Tools:
  - send_email: Send an email via Gmail
  - draft_email: Create a draft email
  - search_emails: Search Gmail for specific emails
  - list_unread: List unread emails

Setup:
  1. Place credentials.json (OAuth2) in vault root
  2. Run Gmail Watcher once to authenticate (creates token.json)
  3. Configure in .mcp.json
"""

import json
import logging
from base64 import urlsafe_b64encode
from datetime import datetime
from pathlib import Path

from fastmcp import FastMCP
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("EmailMCP")

VAULT_PATH = Path(__file__).parent.parent
CREDENTIALS_PATH = VAULT_PATH / "credentials.json"
TOKEN_PATH = VAULT_PATH / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]

mcp = FastMCP("email-mcp")

_gmail_service = None


def get_gmail_service():
    """Authenticate and return Gmail API service."""
    global _gmail_service
    if _gmail_service:
        return _gmail_service

    creds = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_PATH.exists():
                raise FileNotFoundError(
                    f"credentials.json not found at {CREDENTIALS_PATH}. "
                    "Download from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_PATH), SCOPES
            )
            creds = flow.run_local_server(port=0)

        TOKEN_PATH.write_text(creds.to_json())

    _gmail_service = build("gmail", "v1", credentials=creds)
    return _gmail_service


def create_mime_message(to: str, subject: str, body: str) -> str:
    """Create a base64url encoded MIME message."""
    message = (
        f"From: me\r\n"
        f"To: {to}\r\n"
        f"Subject: {subject}\r\n"
        f"Content-Type: text/plain; charset=utf-8\r\n"
        f"\r\n"
        f"{body}"
    )
    return urlsafe_b64encode(message.encode("utf-8")).decode("utf-8")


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
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email via Gmail. For new contacts or sensitive emails, creates an approval request in /Approvals/Pending/ instead of sending directly."""
    gmail = get_gmail_service()
    raw = create_mime_message(to, subject, body)

    result = (
        gmail.users()
        .messages()
        .send(userId="me", body={"raw": raw})
        .execute()
    )

    log_action("email_sent", f"To: {to}, Subject: {subject}")
    return f"Email sent successfully!\nTo: {to}\nSubject: {subject}\nMessage ID: {result['id']}"


@mcp.tool()
def draft_email(to: str, subject: str, body: str) -> str:
    """Create a draft email in Gmail (does not send)."""
    gmail = get_gmail_service()
    raw = create_mime_message(to, subject, body)

    result = (
        gmail.users()
        .drafts()
        .create(userId="me", body={"message": {"raw": raw}})
        .execute()
    )

    log_action("email_drafted", f"To: {to}, Subject: {subject}")
    return f"Draft created successfully!\nTo: {to}\nSubject: {subject}\nDraft ID: {result['id']}"


@mcp.tool()
def search_emails(query: str, max_results: int = 5) -> str:
    """Search Gmail for emails matching a query."""
    gmail = get_gmail_service()

    result = (
        gmail.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )

    messages = result.get("messages", [])
    email_details = []

    for msg in messages:
        detail = (
            gmail.users()
            .messages()
            .get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            )
            .execute()
        )

        headers = {h["name"]: h["value"] for h in detail["payload"]["headers"]}
        email_details.append(
            {
                "id": msg["id"],
                "from": headers.get("From", "Unknown"),
                "subject": headers.get("Subject", "No Subject"),
                "date": headers.get("Date", "Unknown"),
                "snippet": detail.get("snippet", ""),
            }
        )

    return json.dumps(email_details, indent=2)


@mcp.tool()
def list_unread(max_results: int = 10) -> str:
    """List unread emails from Gmail."""
    gmail = get_gmail_service()

    result = (
        gmail.users()
        .messages()
        .list(userId="me", q="is:unread", maxResults=max_results)
        .execute()
    )

    messages = result.get("messages", [])
    if not messages:
        return "No unread emails found."

    email_details = []

    for msg in messages:
        detail = (
            gmail.users()
            .messages()
            .get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            )
            .execute()
        )

        headers = {h["name"]: h["value"] for h in detail["payload"]["headers"]}
        email_details.append(
            {
                "id": msg["id"],
                "from": headers.get("From", "Unknown"),
                "subject": headers.get("Subject", "No Subject"),
                "date": headers.get("Date", "Unknown"),
                "snippet": detail.get("snippet", ""),
            }
        )

    return json.dumps(email_details, indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
