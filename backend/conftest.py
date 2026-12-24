"""Pytest configuration and shared fixtures."""

import asyncio
import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_config(tmp_path):
    """Mock configuration for tests."""
    from config import Config

    config = Config()
    config.working_dir = tmp_path
    config.terminal_command = "/bin/bash"
    config.db_path = tmp_path / "test.db"
    config.host = "127.0.0.1"
    config.port = 8080
    config.ignored_patterns = [".git", "__pycache__"]
    config.max_file_size = 1024 * 1024

    return config


@pytest.fixture
def mock_terminal_session():
    """Mock terminal session for tests."""
    with patch('terminal_session.terminal_session') as mock:
        mock.is_alive = Mock(return_value=False)
        mock.start = AsyncMock()
        mock.stop = AsyncMock()
        mock.write = AsyncMock()
        mock.resize = AsyncMock()
        mock.master_fd = None
        mock.pid = None
        mock.rows = 24
        mock.cols = 80
        yield mock


@pytest.fixture
def mock_websocket():
    """Mock WebSocket for tests."""
    ws = AsyncMock()
    ws.accept = AsyncMock()
    ws.send_json = AsyncMock()
    ws.receive_text = AsyncMock()
    ws.close = AsyncMock()
    ws.sent_messages = []

    async def capture_send_json(data):
        ws.sent_messages.append(data)

    ws.send_json.side_effect = capture_send_json

    return ws


@pytest.fixture
def mock_file_browser():
    """Mock file browser for tests."""
    with patch('file_browser.file_browser') as mock:
        mock_tree = Mock()
        mock_tree.to_dict = Mock(return_value={
            "name": "root",
            "path": "/",
            "is_dir": True,
            "children": []
        })

        mock.get_tree = Mock(return_value=mock_tree)
        mock.get_content = Mock(return_value={
            "path": "test.txt",
            "name": "test.txt",
            "content": "test content"
        })
        mock.search = Mock(return_value=[])

        yield mock


@pytest.fixture
def sample_files(tmp_path):
    """Create sample file structure for testing."""
    # Create directories
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "docs").mkdir()

    # Create files
    (tmp_path / "README.md").write_text("# Test Project")
    (tmp_path / "src" / "main.py").write_text("print('hello')")
    (tmp_path / "src" / "utils.py").write_text("def helper(): pass")
    (tmp_path / "tests" / "test_main.py").write_text("def test_something(): pass")
    (tmp_path / "docs" / "guide.md").write_text("# Guide")

    return tmp_path


@pytest.fixture
def output_collector():
    """Fixture to collect terminal output."""
    collected = []

    def collector(data: bytes):
        collected.append(data)

    collector.collected = collected
    collector.get_text = lambda: b''.join(collected).decode('utf-8', errors='replace')
    collector.clear = lambda: collected.clear()

    return collector


@pytest.fixture
async def running_terminal_session(mock_terminal_session, output_collector):
    """Fixture for a running terminal session."""
    from terminal_session import TerminalSession

    session = TerminalSession()

    # Mock the session as running
    session.master_fd = 1234
    session.pid = 5678
    session._output_callback = output_collector

    yield session

    # Cleanup
    if session.is_alive():
        await session.stop()


@pytest.fixture
def connection_manager():
    """Create a ConnectionManager instance."""
    from websocket_handler_terminal import ConnectionManager

    return ConnectionManager()


@pytest.fixture
async def connected_websocket(connection_manager, mock_websocket, mock_terminal_session):
    """Fixture for a connected WebSocket."""
    await connection_manager.connect(mock_websocket)
    yield mock_websocket
    connection_manager.disconnect(mock_websocket)


@pytest.fixture
def ansi_test_data():
    """Sample ANSI escape sequences for testing."""
    return {
        "red_text": "\x1b[31mRed\x1b[0m",
        "green_text": "\x1b[32mGreen\x1b[0m",
        "bold_text": "\x1b[1mBold\x1b[0m",
        "combined": "\x1b[1;31mBold Red\x1b[0m",
        "cursor_move": "\x1b[2J\x1b[H",  # Clear screen, move to home
    }


@pytest.fixture
def markdown_test_data():
    """Sample markdown content for testing."""
    return {
        "simple": "# Header\n\nSome text.",
        "with_code": "```python\ndef hello():\n    print('hi')\n```",
        "with_list": "- Item 1\n- Item 2\n- Item 3",
        "complex": """# Title

## Subtitle

This is **bold** and *italic*.

```javascript
console.log('test');
```

- List item
- Another item

> Quote

| Header | Cell |
|--------|------|
| Data   | More |
""",
    }


@pytest.fixture
def claude_output_samples():
    """Sample Claude output for testing detection."""
    return {
        "typical_response": """I'll help you with that. Here's a Python function:

```python
def factorial(n):
    if n <= 1:
        return 1
    return n * factorial(n - 1)
```

This implements a recursive factorial calculation.
""",
        "with_thinking": """Let me think about this problem.

The approach should be:
1. Parse the input
2. Process the data
3. Return results

Here's the implementation:

```python
def process(data):
    return data.strip().upper()
```
""",
        "plain_text": "This is a simple response without formatting.",
    }


@pytest.fixture
def terminal_output_samples():
    """Sample terminal output for testing."""
    return {
        "ls_output": """total 16
drwxr-xr-x  4 user group  128 Jan  1 12:00 .
drwxr-xr-x 10 user group  320 Jan  1 12:00 ..
-rw-r--r--  1 user group 1234 Jan  1 12:00 file.txt
drwxr-xr-x  2 user group   64 Jan  1 12:00 subdir
""",
        "grep_output": """file1.txt:matching line
file2.txt:another match
file3.txt:yet another
""",
        "git_status": """On branch main
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean
""",
    }


# Pytest markers
def pytest_configure(config):
    """Configure custom pytest markers."""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests"
    )
    config.addinivalue_line(
        "markers", "unit: marks tests as unit tests"
    )


# Cleanup helpers
@pytest.fixture(autouse=True)
async def cleanup_async_tasks():
    """Ensure all async tasks are cleaned up after tests."""
    yield

    # Cancel any pending tasks
    tasks = [t for t in asyncio.all_tasks() if not t.done()]
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


@pytest.fixture(autouse=True)
def reset_singletons():
    """Reset singleton instances between tests."""
    # Reset terminal_session singleton
    from terminal_session import terminal_session

    if terminal_session.is_alive():
        # Can't await here, so just mark for cleanup
        terminal_session.pid = None
        terminal_session._process = None
        terminal_session.master_fd = None

    yield

    # Cleanup after test
    if terminal_session.is_alive():
        terminal_session.pid = None
        terminal_session._process = None
        terminal_session.master_fd = None
