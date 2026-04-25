"""Approval Watcher - Monitors /Approvals/Approved folder for approved action requests.

When a file is moved from /Approvals/Pending to /Approvals/Approved, this watcher
detects it and triggers the corresponding action via the orchestrator.

Human-in-the-Loop (HITL) Pattern:
1. Claude detects sensitive action needed
2. Creates approval request file in /Approvals/Pending/
3. Human reviews and moves file to /Approvals/Approved/ or /Approvals/Rejected/
4. This watcher detects approved files and triggers execution
"""

import logging
from datetime import datetime
from pathlib import Path

from watchers.base_watcher import BaseWatcher

logger = logging.getLogger("ApprovalWatcher")


class ApprovalWatcher(BaseWatcher):
    """Watches /Approved folder for approved action requests."""

    def __init__(self, vault_path: str):
        super().__init__(vault_path, check_interval=30)
        self.vault_path = Path(vault_path)
        self.approvals_dir = self.vault_path / "Approvals"
        self.pending_dir = self.approvals_dir / "Pending"
        self.approved_dir = self.approvals_dir / "Approved"
        self.rejected_dir = self.approvals_dir / "Rejected"
        self.done_dir = self.vault_path / "Done"

        # Ensure folders exist
        for d in [self.approvals_dir, self.pending_dir, self.approved_dir, self.rejected_dir, self.done_dir]:
            d.mkdir(exist_ok=True)

        self.processed_approvals: set[str] = set()

    def check_for_updates(self) -> list:
        """Check /Approved folder for newly approved files."""
        approved_files = []

        for f in self.approved_dir.glob("*.md"):
            if f.name.startswith(".") or f.name in self.processed_approvals:
                continue
            approved_files.append(f)

        if approved_files:
            logger.info(f"Found {len(approved_files)} approved action(s)")

        return approved_files

    def create_action_file(self, approved_file: Path) -> Path:
        """Process an approved action file.

        Reads the approval file, extracts the action details,
        and creates a task-ready file for the orchestrator.
        """
        content = approved_file.read_text(encoding="utf-8")
        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")

        # Parse frontmatter to get action type
        action_type = "unknown"
        if "action:" in content:
            for line in content.split("\n"):
                if line.strip().startswith("action:"):
                    action_type = line.split(":", 1)[1].strip()
                    break

        # Create execution record in Needs_Action
        exec_content = f"""---
type: approved_action
original_file: {approved_file.name}
action_type: {action_type}
approved_at: {now.isoformat()}
status: ready_to_execute
---

## Approved Action: {action_type}

This action has been **approved by human** and is ready for execution.

### Original Request
{content}

### Execution Status
- [x] Created approval request
- [x] Human reviewed and approved
- [ ] Execute action
- [ ] Log result
- [ ] Move to Done
"""

        exec_file = self.needs_action / f"APPROVED_{timestamp}_{approved_file.stem}.md"
        exec_file.write_text(exec_content, encoding="utf-8")

        # Move approved file to Done
        done_dest = self.done_dir / f"DONE_{timestamp}_{approved_file.name}"
        approved_file.rename(done_dest)

        self.processed_approvals.add(approved_file.name)
        self._log_action("action_approved", f"{action_type}: {approved_file.name}")

        logger.info(f"Approved action processed: {action_type} -> {exec_file.name}")
        return exec_file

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


def create_approval_request(
    vault_path: str,
    action_type: str,
    details: dict,
    reason: str = "",
) -> Path:
    """Helper function to create an approval request file.

    Use this whenever a sensitive action needs human approval.

    Args:
        vault_path: Path to the vault root
        action_type: Type of action (e.g., "send_email", "payment", "linkedin_post")
        details: Dict with action details (to, amount, content, etc.)
        reason: Why this action is being requested

    Returns:
        Path to the created approval file
    """
    vault = Path(vault_path)
    pending_dir = vault / "Approvals" / "Pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    # Build frontmatter from details
    frontmatter_lines = [
        f"type: approval_request",
        f"action: {action_type}",
        f"created: {now.isoformat()}",
        f"expires: {now.strftime('%Y-%m-%d')}T23:59:59Z",
        f"status: pending",
    ]
    for key, value in details.items():
        frontmatter_lines.append(f"{key}: {value}")

    frontmatter = "\n".join(frontmatter_lines)

    # Build details section
    details_md = "\n".join(f"- **{k}**: {v}" for k, v in details.items())

    content = f"""---
{frontmatter}
---

## Approval Request: {action_type.replace('_', ' ').title()}

{reason}

### Details
{details_md}

### Instructions
**To Approve:** Move this file to the `/Approvals/Approved` folder.
**To Reject:** Move this file to the `/Approvals/Rejected` folder.

*This request expires at end of day. Created by AI Employee.*
"""

    safe_type = action_type.replace(" ", "_")
    filepath = pending_dir / f"{safe_type.upper()}_{timestamp}.md"
    filepath.write_text(content, encoding="utf-8")

    logger.info(f"Approval request created: {filepath.name}")
    return filepath


if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    vault = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent.parent)
    watcher = ApprovalWatcher(vault)
    watcher.run()
