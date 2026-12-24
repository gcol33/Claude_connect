"""File watcher for Claude Connect using watchdog."""

import asyncio
import logging
import time
from pathlib import Path
from typing import Callable, Optional, Set
from collections import deque

from watchdog.observers import Observer
from watchdog.events import (
    FileSystemEventHandler,
    FileCreatedEvent,
    FileModifiedEvent,
    FileDeletedEvent,
    FileMovedEvent,
    DirCreatedEvent,
    DirDeletedEvent,
    DirMovedEvent,
)

from config import config
from file_browser import file_browser

logger = logging.getLogger(__name__)

# How long to consider a file "recently modified" (seconds)
MODIFIED_WINDOW = 300  # 5 minutes


class FileChangeHandler(FileSystemEventHandler):
    """Handle file system events."""

    def __init__(self, callback: Callable[[str, str, str], None]):
        """
        Initialize handler.

        Args:
            callback: Function called with (path, change_type, abs_path)
                     change_type is one of: created, modified, deleted, moved
        """
        super().__init__()
        self.callback = callback
        self.working_dir = config.working_dir.resolve()
        self.ignored_patterns = set(config.ignored_patterns)
        self._debounce: dict = {}  # (path, change_type) -> last_event_time
        self._debounce_delay = 0.5  # seconds

    def _get_relative_path(self, abs_path: str) -> Optional[str]:
        """Convert absolute path to relative path from working_dir."""
        try:
            path = Path(abs_path).resolve()
            return str(path.relative_to(self.working_dir))
        except ValueError:
            return None

    def _is_ignored(self, path: str) -> bool:
        """Check if path should be ignored."""
        parts = Path(path).parts
        for part in parts:
            for pattern in self.ignored_patterns:
                if part == pattern or (pattern.startswith('*') and part.endswith(pattern[1:])):
                    return True
        return False

    def _should_process(self, path: str, change_type: str) -> bool:
        """Check if event should be processed (debouncing).

        Only repeats of the same change on the same path are dropped: a
        deletion right after a write is a different change and must go through.
        """
        now = time.time()
        key = (path, change_type)
        last_time = self._debounce.get(key, 0)

        if now - last_time < self._debounce_delay:
            return False

        self._debounce[key] = now
        return True

    def _handle_event(self, event, change_type: str):
        """Process a file system event."""
        # Get path
        src_path = event.src_path

        # Skip directories for modified events (too noisy)
        if change_type == 'modified' and event.is_directory:
            return

        # Get relative path
        rel_path = self._get_relative_path(src_path)
        if rel_path is None:
            return

        # Check if ignored
        if self._is_ignored(rel_path):
            return

        # Debounce
        if not self._should_process(rel_path, change_type):
            return

        # Mark as modified in file browser
        if change_type in ('created', 'modified'):
            file_browser.mark_modified(rel_path, time.time())
        elif change_type == 'deleted':
            file_browser.clear_modified(rel_path)

        # Call callback
        logger.debug(f"File {change_type}: {rel_path}")
        self.callback(rel_path, change_type, src_path)

    def on_created(self, event):
        self._handle_event(event, 'created')

    def on_modified(self, event):
        self._handle_event(event, 'modified')

    def on_deleted(self, event):
        self._handle_event(event, 'deleted')

    def on_moved(self, event):
        # Handle as delete + create
        self._handle_event(FileDeletedEvent(event.src_path), 'deleted')
        self._handle_event(FileCreatedEvent(event.dest_path), 'created')


class FileWatcher:
    """Watch working directory for file changes."""

    def __init__(self):
        self.observer: Optional[Observer] = None
        self._callback: Optional[Callable] = None
        self._running = False
        self._recent_changes: deque = deque(maxlen=100)

    def start(self, callback: Callable[[str, str, str], None]):
        """
        Start watching for file changes.

        Args:
            callback: Called with (rel_path, change_type, abs_path)
        """
        if self._running:
            logger.warning("File watcher already running")
            return

        self._callback = callback
        handler = FileChangeHandler(self._on_change)

        self.observer = Observer()
        self.observer.schedule(
            handler,
            str(config.working_dir),
            recursive=True
        )
        self.observer.start()
        self._running = True

        logger.info(f"File watcher started: {config.working_dir}")

    def _on_change(self, rel_path: str, change_type: str, abs_path: str):
        """Internal change handler."""
        # Track recent changes
        self._recent_changes.append({
            'path': rel_path,
            'type': change_type,
            'time': time.time()
        })

        # Call external callback
        if self._callback:
            self._callback(rel_path, change_type, abs_path)

    def stop(self):
        """Stop watching."""
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.observer = None

        self._running = False
        logger.info("File watcher stopped")

    def get_recent_changes(self, since: float = 0) -> list:
        """Get recent changes since timestamp."""
        return [c for c in self._recent_changes if c['time'] > since]

    @property
    def is_running(self) -> bool:
        return self._running


# Singleton instance
file_watcher = FileWatcher()
