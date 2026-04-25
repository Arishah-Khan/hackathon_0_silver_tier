"""AI Employee - Silver Tier: Functional Assistant

Entry points:
  python main.py          - Run file system watcher only (basic mode)
  python orchestrator.py  - Run full orchestrator with all watchers + scheduling

All AI functionality is handled by Claude Code Agent Skills:
  /process-inbox    - Process items in /Needs_Action
  /update-dashboard - Update Dashboard.md with current stats
  /move-to-done     - Move processed items to /Done
  /create-approval  - Create HITL approval request
  /linkedin-post    - Generate LinkedIn business post
  /daily-briefing   - Generate daily briefing
  /check-approvals  - Check and process approvals
"""

from pathlib import Path

from watchers.filesystem_watcher import FileSystemWatcher

VAULT_PATH = Path(__file__).parent


def main():
    print("AI Employee - Silver Tier: Functional Assistant")
    print("=" * 50)
    print(f"Vault: {VAULT_PATH}")
    print(f"Watching: {VAULT_PATH / 'Drop_Folder'}")
    print()
    print("For FULL system (all watchers + scheduling):")
    print("  python orchestrator.py")
    print()
    print("Drop any file into /Drop_Folder to trigger processing.")
    print("Then use Claude Code skills to process:")
    print("  /process-inbox    - Triage & create plans")
    print("  /update-dashboard - Refresh Dashboard.md")
    print("  /move-to-done     - Move completed items")
    print("  /create-approval  - Create approval request")
    print("  /linkedin-post    - Generate LinkedIn post")
    print("  /daily-briefing   - Generate daily briefing")
    print("  /check-approvals  - Check approval queue")
    print()

    watcher = FileSystemWatcher(str(VAULT_PATH))
    watcher.run()


if __name__ == "__main__":
    main()
