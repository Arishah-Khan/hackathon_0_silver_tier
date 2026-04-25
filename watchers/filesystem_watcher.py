"""File System Watcher - Monitors a drop folder for new files and creates inbox items.

Uses polling-based observer for reliable Windows file detection (copy-paste, drag-drop).

Flow:
  File dropped in /Drop_Folder → raw .md created in /Inbox
  /process-inbox skill → analyzes, moves to /Needs_Action
"""

import logging
import shutil
from datetime import datetime
from pathlib import Path

from watchdog.observers.polling import PollingObserver
from watchdog.events import FileSystemEventHandler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("FileSystemWatcher")


class DropFolderHandler(FileSystemEventHandler):
    """Handles new files dropped into the watch folder."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.inbox = self.vault_path / "Inbox"
        self.inbox.mkdir(exist_ok=True)
        self.logs_dir = self.vault_path / "Logs"
        self.logs_dir.mkdir(exist_ok=True)
        # Track files we've already processed (name -> size) to avoid duplicates
        # and to re-copy when file content changes
        self._processed = {}

    def on_created(self, event):
        if event.is_directory:
            return
        self._handle_file(event.src_path, "created")

    def on_modified(self, event):
        if event.is_directory:
            return
        self._handle_file(event.src_path, "modified")

    def _handle_file(self, src_path: str, event_type: str):
        source = Path(src_path)

        # Skip hidden files and .gitkeep
        if source.name.startswith("."):
            return

        if not source.exists():
            return

        try:
            file_size = source.stat().st_size
        except OSError:
            return

        # Skip empty files — wait for content to be written
        if file_size == 0:
            logger.info(f"Skipping {source.name} ({event_type}) — file is empty, waiting for content...")
            return

        # Skip if we already processed this file with the same size
        if source.name in self._processed and self._processed[source.name] == file_size:
            return

        logger.info(f"Processing file: {source.name} ({file_size} bytes, {event_type})")
        self._processed[source.name] = file_size

        # Copy file to Inbox
        dest = self.inbox / f"FILE_{source.name}"
        try:
            shutil.copy2(source, dest)
        except Exception as e:
            logger.error(f"Failed to copy {source.name}: {e}")
            return

        # Create metadata .md file in Inbox
        self._create_metadata(source, file_size)
        self._log_action("file_received", source.name)

    def _create_metadata(self, source: Path, file_size: int):
        now = datetime.now().isoformat()

        meta_path = self.inbox / f"FILE_{source.stem}.md"
        meta_path.write_text(
            f"""---
type: file_drop
original_name: {source.name}
size: {file_size}
detected: {now}
priority: medium
status: inbox
---

## New File Received

A new file `{source.name}` was detected in the drop folder.

**Size:** {file_size} bytes
**Detected:** {now}

*Awaiting processing by /process-inbox skill.*
""",
            encoding="utf-8",
        )
        logger.info(f"Inbox metadata file created: {meta_path.name}")

    def _log_action(self, action_type: str, target: str):
        today = datetime.now().strftime("%Y-%m-%d")
        log_file = self.logs_dir / f"{today}.md"

        log_entry = (
            f"- [{datetime.now().strftime('%H:%M:%S')}] "
            f"**{action_type}**: {target}\n"
        )

        with open(log_file, "a", encoding="utf-8") as f:
            if log_file.stat().st_size == 0:
                f.write(f"# Activity Log - {today}\n\n")
            f.write(log_entry)


class FileSystemWatcher:
    """Watches a drop folder for new files using polling (reliable on Windows)."""

    def __init__(self, vault_path: str, watch_folder: str | None = None):
        self.vault_path = Path(vault_path)
        self.watch_folder = Path(watch_folder) if watch_folder else self.vault_path / "Drop_Folder"
        self.watch_folder.mkdir(exist_ok=True)

        self.handler = DropFolderHandler(vault_path)
        # PollingObserver scans the folder every N seconds — works reliably on Windows
        self.observer = PollingObserver(timeout=2)

    def start(self):
        logger.info(f"Watching folder: {self.watch_folder}")
        self.observer.schedule(self.handler, str(self.watch_folder), recursive=False)
        self.observer.start()

    def stop(self):
        self.observer.stop()
        self.observer.join()
        logger.info("File System Watcher stopped.")

    def run(self):
        """Run the watcher (blocking)."""
        self.start()
        logger.info("File System Watcher is running (polling every 2s). Press Ctrl+C to stop.")
        try:
            while self.observer.is_alive():
                self.observer.join(timeout=1)
        except KeyboardInterrupt:
            self.stop()


if __name__ == "__main__":
    import sys

    vault = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent.parent)
    watcher = FileSystemWatcher(vault)
    watcher.run()
