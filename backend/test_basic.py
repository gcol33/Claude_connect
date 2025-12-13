"""Basic tests for Claude Connect backend."""

import asyncio
import pytest
from pathlib import Path
import tempfile
import os

# Test imports
from config import Config
from file_browser import FileBrowser, FileNode
from storage import Storage


class TestConfig:
    """Test configuration management."""

    def test_default_config(self):
        """Test default configuration values."""
        config = Config()
        assert config.port == 8080
        assert config.host == "0.0.0.0"
        assert config.claude_command == "claude"
        assert config.history_retention_days == 30

    def test_env_override(self):
        """Test environment variable overrides."""
        os.environ["CLAUDE_CONNECT_PORT"] = "9000"
        os.environ["CLAUDE_CONNECT_HOST"] = "127.0.0.1"

        config = Config()
        assert config.port == 9000
        assert config.host == "127.0.0.1"

        # Cleanup
        del os.environ["CLAUDE_CONNECT_PORT"]
        del os.environ["CLAUDE_CONNECT_HOST"]


class TestFileBrowser:
    """Test file browser functionality."""

    def setup_method(self):
        """Setup test directory."""
        self.temp_dir = tempfile.mkdtemp()
        self.browser = FileBrowser()
        self.browser.working_dir = Path(self.temp_dir)

    def teardown_method(self):
        """Cleanup test directory."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_safe_path_validation(self):
        """Test path traversal protection."""
        # Should reject path traversal
        assert not self.browser._is_safe_path("../../etc/passwd")
        assert not self.browser._is_safe_path("/etc/passwd")

        # Should accept relative paths within working dir
        assert self.browser._is_safe_path("test.txt")
        assert self.browser._is_safe_path("subdir/test.txt")

    def test_ignored_patterns(self):
        """Test file/directory ignore patterns."""
        assert self.browser._is_ignored(".git")
        assert self.browser._is_ignored("node_modules")
        assert self.browser._is_ignored("__pycache__")
        assert self.browser._is_ignored("test.pyc")
        assert not self.browser._is_ignored("test.py")

    def test_get_tree(self):
        """Test directory tree generation."""
        # Create test structure
        (Path(self.temp_dir) / "file1.txt").write_text("test")
        (Path(self.temp_dir) / "subdir").mkdir()
        (Path(self.temp_dir) / "subdir" / "file2.txt").write_text("test")

        tree = self.browser.get_tree("", depth=2)

        assert tree is not None
        assert tree.is_dir
        assert tree.children is not None
        assert len(tree.children) == 2  # file1.txt and subdir

    def test_get_content(self):
        """Test file content retrieval."""
        test_file = Path(self.temp_dir) / "test.txt"
        test_content = "Hello, world!"
        test_file.write_text(test_content)

        result = self.browser.get_content("test.txt")

        assert "content" in result
        assert result["content"] == test_content
        assert result["name"] == "test.txt"

    def test_get_content_too_large(self):
        """Test file size limit."""
        test_file = Path(self.temp_dir) / "large.txt"
        # Create file larger than max_file_size
        test_file.write_text("x" * (self.browser.max_file_size + 1))

        result = self.browser.get_content("large.txt")

        assert "error" in result
        assert "too large" in result["error"].lower()


@pytest.mark.asyncio
class TestStorage:
    """Test database storage."""

    async def setup_method(self):
        """Setup test database."""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.storage = Storage()
        self.storage.db_path = Path(self.temp_db.name)
        await self.storage.connect()

    async def teardown_method(self):
        """Cleanup test database."""
        await self.storage.close()
        os.unlink(self.temp_db.name)

    async def test_create_session(self):
        """Test session creation."""
        session_id = await self.storage.start_session({"test": "metadata"})

        assert session_id is not None
        assert session_id > 0
        assert self.storage.current_session_id == session_id

    async def test_log_message(self):
        """Test message logging."""
        session_id = await self.storage.start_session()

        await self.storage.log_message(
            "prompt",
            "in",
            "Hello, Claude!",
            session_id=session_id
        )

        history = await self.storage.get_history(session_id)

        assert len(history) == 1
        assert history[0]["content"] == "Hello, Claude!"
        assert history[0]["direction"] == "in"

    async def test_search_messages(self):
        """Test message search."""
        session_id = await self.storage.start_session()

        await self.storage.log_message("prompt", "in", "Find this needle", session_id=session_id)
        await self.storage.log_message("prompt", "in", "Ignore this haystack", session_id=session_id)

        results = await self.storage.search_messages("needle")

        assert len(results) == 1
        assert "needle" in results[0]["content"].lower()


def test_ansi_escape_pattern():
    """Test ANSI escape code regex pattern."""
    import re
    from claude_session import ANSI_ESCAPE

    # Test cases with ANSI codes
    test_cases = [
        ("\x1b[31mRed text\x1b[0m", "Red text"),
        ("\x1b[1;32mBold green\x1b[0m", "Bold green"),
        ("\x1b[?25lHide cursor", "Hide cursor"),
        ("╭───\x1b[0m───╮", "╭──────╮"),
    ]

    for input_text, expected in test_cases:
        result = ANSI_ESCAPE.sub('', input_text)
        assert result == expected, f"Failed for input: {input_text}"


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
