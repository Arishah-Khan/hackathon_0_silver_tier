"""Base Watcher - Template for all watchers in the AI Employee system.

Flow:
  Watcher detects event → writes raw .md to /Inbox
  /process-inbox skill → reads /Inbox, analyzes, moves to /Needs_Action
"""

import time
import logging
from pathlib import Path
from abc import ABC, abstractmethod


class BaseWatcher(ABC):
    def __init__(self, vault_path: str, check_interval: int = 60):
        self.vault_path = Path(vault_path)
        self.inbox = self.vault_path / "Inbox"
        self.inbox.mkdir(exist_ok=True)
        # Needs_Action is populated by /process-inbox skill after analysis
        self.needs_action = self.vault_path / "Needs_Action"
        self.needs_action.mkdir(exist_ok=True)
        self.check_interval = check_interval
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    def check_for_updates(self) -> list:
        """Return list of new items to process."""
        pass

    @abstractmethod
    def create_action_file(self, item) -> Path:
        """Create raw .md file in /Inbox folder (unprocessed)."""
        pass

    def run(self):
        self.logger.info(f"Starting {self.__class__.__name__}")
        while True:
            try:
                items = self.check_for_updates()
                for item in items:
                    action_file = self.create_action_file(item)
                    self.logger.info(f"Created inbox file: {action_file}")
            except Exception as e:
                self.logger.error(f"Error: {e}")
            time.sleep(self.check_interval)
