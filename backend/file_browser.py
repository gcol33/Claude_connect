"""File browser for Claude Connect."""

import os
import fnmatch
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict

from config import config

logger = logging.getLogger(__name__)


@dataclass
class FileNode:
    """Represents a file or directory in the tree."""
    name: str
    path: str  # Relative path from working_dir
    is_dir: bool
    size: Optional[int] = None
    children: Optional[List['FileNode']] = None
    modified: bool = False  # Recently modified flag

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {
            'name': self.name,
            'path': self.path,
            'is_dir': self.is_dir,
            'modified': self.modified,
        }
        if self.size is not None:
            result['size'] = self.size
        if self.children is not None:
            result['children'] = [c.to_dict() for c in self.children]
        return result


class FileBrowser:
    """Handles file browsing with security constraints."""

    def __init__(self):
        self.working_dir = config.working_dir
        self.ignored_patterns = config.ignored_patterns
        self.max_file_size = config.max_file_size
        self._recently_modified: Dict[str, float] = {}  # path -> timestamp

    def _is_safe_path(self, path: str) -> bool:
        """Check if path is within working directory (prevent traversal)."""
        try:
            # Resolve to absolute path
            if os.path.isabs(path):
                resolved = Path(path).resolve()
            else:
                resolved = (self.working_dir / path).resolve()

            # Check if it's within working_dir
            resolved.relative_to(self.working_dir.resolve())
            return True
        except ValueError:
            return False

    def _is_ignored(self, name: str) -> bool:
        """Check if file/directory should be ignored."""
        for pattern in self.ignored_patterns:
            if fnmatch.fnmatch(name, pattern):
                return True
        return False

    def _get_absolute_path(self, relative_path: str) -> Optional[Path]:
        """Convert relative path to absolute, with safety check."""
        if not self._is_safe_path(relative_path):
            logger.warning(f"Path traversal attempt: {relative_path}")
            return None

        abs_path = (self.working_dir / relative_path).resolve()
        return abs_path

    def get_tree(self, path: str = "", depth: int = 3) -> Optional[FileNode]:
        """Get directory tree starting from path."""
        abs_path = self._get_absolute_path(path)
        if abs_path is None or not abs_path.exists():
            return None

        if not abs_path.is_dir():
            return None

        return self._build_tree(abs_path, path, depth)

    def _build_tree(self, abs_path: Path, rel_path: str, depth: int) -> FileNode:
        """Recursively build directory tree."""
        children = []

        if depth > 0:
            try:
                entries = sorted(abs_path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))

                for entry in entries:
                    if self._is_ignored(entry.name):
                        continue

                    child_rel_path = os.path.join(rel_path, entry.name) if rel_path else entry.name

                    if entry.is_dir():
                        child = self._build_tree(entry, child_rel_path, depth - 1)
                    else:
                        try:
                            size = entry.stat().st_size
                        except OSError:
                            # Dangling symlink or entry removed mid-listing
                            size = None
                        child = FileNode(
                            name=entry.name,
                            path=child_rel_path,
                            is_dir=False,
                            size=size,
                            modified=child_rel_path in self._recently_modified
                        )

                    children.append(child)

            except PermissionError:
                logger.warning(f"Permission denied: {abs_path}")
            except Exception as e:
                logger.error(f"Error reading directory {abs_path}: {e}")

        return FileNode(
            name=abs_path.name or str(self.working_dir),
            path=rel_path,
            is_dir=True,
            children=children,
            modified=rel_path in self._recently_modified
        )

    def get_content(self, path: str) -> Optional[Dict[str, Any]]:
        """Get file content with metadata."""
        abs_path = self._get_absolute_path(path)
        if abs_path is None:
            return {'error': 'Invalid path'}

        if not abs_path.exists():
            return {'error': 'File not found'}

        if abs_path.is_dir():
            return {'error': 'Path is a directory'}

        # Check file size
        size = abs_path.stat().st_size
        if size > self.max_file_size:
            return {
                'error': f'File too large ({size} bytes, max {self.max_file_size})',
                'path': path,
                'size': size
            }

        # Read content
        try:
            content = abs_path.read_text(encoding='utf-8', errors='replace')
            return {
                'path': path,
                'name': abs_path.name,
                'content': content,
                'size': size,
                'extension': abs_path.suffix.lstrip('.'),
            }
        except Exception as e:
            logger.error(f"Error reading file {path}: {e}")
            return {'error': str(e)}

    def search(self, query: str, path: str = "", max_results: int = 50) -> List[Dict[str, Any]]:
        """Search for files by name."""
        abs_path = self._get_absolute_path(path)
        if abs_path is None or not abs_path.is_dir():
            return []

        results = []
        query_lower = query.lower()

        def search_dir(dir_path: Path, rel_path: str):
            if len(results) >= max_results:
                return

            try:
                for entry in dir_path.iterdir():
                    if len(results) >= max_results:
                        break

                    if self._is_ignored(entry.name):
                        continue

                    child_rel_path = os.path.join(rel_path, entry.name) if rel_path else entry.name

                    # Check if name matches
                    if query_lower in entry.name.lower():
                        results.append({
                            'name': entry.name,
                            'path': child_rel_path,
                            'is_dir': entry.is_dir(),
                        })

                    # Recurse into directories
                    if entry.is_dir():
                        search_dir(entry, child_rel_path)

            except PermissionError:
                pass
            except Exception as e:
                logger.error(f"Error searching {dir_path}: {e}")

        search_dir(abs_path, path)
        return results

    def mark_modified(self, path: str, timestamp: float):
        """Mark a file as recently modified."""
        self._recently_modified[path] = timestamp

    def clear_modified(self, path: str):
        """Clear the modified flag for a file."""
        self._recently_modified.pop(path, None)

    def get_recently_modified(self) -> List[str]:
        """Get list of recently modified file paths."""
        return list(self._recently_modified.keys())


# Singleton instance
file_browser = FileBrowser()
