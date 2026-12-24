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

    @pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
    def test_get_tree_lists_entries_around_dangling_symlink(self):
        """A dangling symlink must not hide the rest of the directory."""
        (Path(self.temp_dir) / "a.txt").write_text("a")
        (Path(self.temp_dir) / "z.txt").write_text("z")
        os.symlink(Path(self.temp_dir) / "missing", Path(self.temp_dir) / "m_dangling")

        tree = self.browser.get_tree("", depth=1)

        assert [c.name for c in tree.children] == ["a.txt", "m_dangling", "z.txt"]
        dangling = tree.children[1]
        assert dangling.size is None
        assert "size" not in dangling.to_dict()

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

    @pytest.fixture(autouse=True)
    async def temp_storage(self, tmp_path):
        """Connect a Storage to a throwaway database."""
        self.storage = Storage()
        self.storage.db_path = tmp_path / "test.db"
        await self.storage.connect()
        yield
        await self.storage.close()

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


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
