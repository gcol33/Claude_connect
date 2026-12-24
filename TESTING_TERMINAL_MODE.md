# Testing Guide for Terminal Mode

Comprehensive testing documentation for Terminal Connect's terminal mode.

## Test Suite Overview

### Backend Tests (Python)
- **test_terminal_session.py** - Terminal session management (25+ tests)
- **test_websocket_handler_terminal.py** - WebSocket handlers (30+ tests)
- **test_integration.py** - End-to-end integration (15+ tests)
- **conftest.py** - Shared fixtures and test utilities

### Frontend Tests (JavaScript)
- **core.test.js**, **app.test.js**, **app_terminal.test.js** - Shared client, print mode, terminal mode

### Total Coverage
- **70+ test cases**
- **Backend target: >85% coverage**
- **Frontend target: >75% coverage**

## Quick Start

### Run All Tests

**Linux/Mac/WSL:**
```bash
./run_tests.sh
```

**Windows:**
```bash
run_tests.bat
```

### Run Backend Tests Only

```bash
cd backend
pytest -v
```

### Run Frontend Tests Only

```bash
cd frontend
npm test
```

### Run with Coverage

```bash
# Backend
cd backend
pytest --cov=. --cov-report=html

# Frontend
cd frontend
npm run test:coverage
```

## Test Files Explained

### test_terminal_session.py

Tests PTY-based terminal session management.

**Coverage:**
- ✅ Session lifecycle (start/stop)
- ✅ I/O operations (read/write)
- ✅ Terminal resize
- ✅ Working directory
- ✅ Environment variables
- ✅ Special characters & Unicode
- ✅ Ctrl+C handling
- ✅ Large output
- ✅ Concurrent writes
- ✅ Error recovery

**Example test:**
```python
@pytest.mark.asyncio
async def test_session_write_read(session, output_collector):
    """Test writing to and reading from terminal."""
    await session.start(output_collector)
    await asyncio.sleep(0.3)

    # Write command
    await session.write("echo 'Hello Terminal'\n")
    await asyncio.sleep(0.5)

    # Verify output
    output = b''.join(output_collector.collected).decode('utf-8')
    assert 'Hello Terminal' in output
```

### test_websocket_handler_terminal.py

Tests WebSocket message routing and handling.

**Coverage:**
- ✅ Connection management
- ✅ Terminal start/stop on connect/disconnect
- ✅ Message types (prompt, input, key, resize)
- ✅ Broadcasting to multiple clients
- ✅ Key sequence mapping
- ✅ File browser integration
- ✅ Error handling
- ✅ Invalid messages

**Example test:**
```python
@pytest.mark.asyncio
async def test_handle_prompt_message(mock_websocket):
    """Test handling prompt message."""
    with patch('websocket_handler_terminal.terminal_session') as mock:
        mock.write = AsyncMock()

        message = json.dumps({
            "type": "prompt",
            "payload": {"text": "echo hello"}
        })

        await handle_message(mock_websocket, message)

        # Verify terminal write called
        mock.write.assert_called_once_with("echo hello\n")
```

### test_integration.py

Tests full system integration.

**Coverage:**
- ✅ End-to-end command execution
- ✅ Terminal output broadcasting
- ✅ Multiple concurrent clients
- ✅ Client disconnect cleanup
- ✅ Reconnection scenarios
- ✅ File browser integration
- ✅ Special keys flow
- ✅ Error recovery

**Example test:**
```python
@pytest.mark.asyncio
async def test_terminal_output_broadcast():
    """Test that terminal output broadcasts to all clients."""
    manager = ConnectionManager()

    # Connect 3 clients
    clients = [AsyncMock(spec=WebSocket) for _ in range(3)]
    for client in clients:
        manager.active_connections.add(client)

    # Broadcast output
    await manager.broadcast_output("test output", done=False)

    # All clients should receive
    for client in clients:
        client.send_json.assert_called()
```

### Frontend tests

The tests load `index.html` and the real scripts into jsdom, with the versions
of marked and highlight.js that the page uses. `test/harness.js` stands in for
the server side of the WebSocket.

- `core.test.js` - what both modes share, run once per mode: connection and
  reconnection, input, control strip, output messages, menu, file browser
- `app.test.js` - print mode: sync, session state, Markdown, copy buttons
- `app_terminal.test.js` - terminal mode: ANSI styles, escape sequences,
  Claude detection

**Example test:**
```javascript
test('colors', () => {
    const client = startClient('app_terminal.js');
    client.output('\x1b[31mred\x1b[0m');
    expect(client.$('.terminal-output span').textContent).toBe('red');
});
```

## Installation

### Backend Dependencies

```bash
pip install -r requirements-test.txt
```

Includes:
- pytest (testing framework)
- pytest-asyncio (async test support)
- pytest-cov (coverage reporting)
- pytest-mock (mocking utilities)
- httpx (HTTP client for API tests)

### Frontend Dependencies

```bash
cd frontend
npm install
```

Includes:
- jest (testing framework)
- jest-environment-jsdom (DOM mocking)
- marked, highlight.js (the versions index.html loads)

## Running Tests

### All Tests with One Command

```bash
./run_tests.sh  # Linux/Mac/WSL
run_tests.bat   # Windows
```

Output shows:
- ✅ Pass/fail for each test
- Coverage percentages
- Links to HTML coverage reports

### Backend Tests

**Basic run:**
```bash
cd backend
pytest
```

**Verbose output:**
```bash
pytest -v
```

**With coverage:**
```bash
pytest --cov=. --cov-report=term-missing --cov-report=html
```

**Specific file:**
```bash
pytest test_terminal_session.py -v
```

**Specific test:**
```bash
pytest test_terminal_session.py::TestTerminalSession::test_session_start -v
```

**By marker:**
```bash
pytest -m unit           # Unit tests only
pytest -m integration    # Integration tests only
pytest -m "not slow"     # Skip slow tests
```

**Stop on first failure:**
```bash
pytest -x
```

**Drop into debugger on failure:**
```bash
pytest --pdb
```

### Frontend Tests

**Basic run:**
```bash
cd frontend
npm test
```

**Watch mode (re-run on changes):**
```bash
npm run test:watch
```

**With coverage:**
```bash
npm run test:coverage
```

**Specific test:**
```bash
npm test -- --testNamePattern="Claude detection"
```

## Test Fixtures

### Backend Fixtures (conftest.py)

**mock_config** - Test configuration
```python
@pytest.fixture
def mock_config(tmp_path):
    config = Config()
    config.working_dir = tmp_path
    config.terminal_command = "/bin/bash"
    return config
```

**mock_terminal_session** - Mocked terminal
```python
@pytest.fixture
def mock_terminal_session():
    with patch('terminal_session.terminal_session') as mock:
        mock.is_alive = Mock(return_value=False)
        mock.start = AsyncMock()
        mock.write = AsyncMock()
        yield mock
```

**output_collector** - Collect terminal output
```python
@pytest.fixture
def output_collector():
    collected = []
    def collector(data: bytes):
        collected.append(data)
    collector.collected = collected
    collector.get_text = lambda: b''.join(collected).decode('utf-8')
    return collector
```

**sample_files** - Test file structure
```python
@pytest.fixture
def sample_files(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "README.md").write_text("# Test")
    (tmp_path / "src" / "main.py").write_text("print('hello')")
    return tmp_path
```

**markdown_test_data** - Sample markdown
**ansi_test_data** - Sample ANSI codes
**claude_output_samples** - Sample Claude responses
**terminal_output_samples** - Sample terminal output

### Frontend Fixtures

**startClient(script)** (`test/harness.js`) - Starts the client of a mode and
returns handles to type input, send server messages and drop the connection

## Coverage Reports

### View Coverage

After running tests with coverage:

**Backend:**
```bash
open backend/htmlcov/index.html
```

**Frontend:**
```bash
open frontend/coverage/index.html
```

### Coverage Goals

| Component | Target | Lines | Branches |
|-----------|--------|-------|----------|
| terminal_session.py | 90% | 150+ | 40+ |
| websocket_handler_terminal.py | 85% | 200+ | 50+ |
| Integration | 80% | 100+ | 30+ |
| Frontend | 75% | 300+ | 60+ |

## Writing New Tests

### Backend Test Template

```python
import pytest
from unittest.mock import AsyncMock, patch

class TestNewFeature:
    """Test suite for new feature."""

    @pytest.fixture
    async def setup(self):
        # Setup
        yield
        # Teardown

    @pytest.mark.asyncio
    async def test_feature_works(self, setup):
        """Test that feature works correctly."""
        # Arrange
        expected = "result"

        # Act
        result = await some_function()

        # Assert
        assert result == expected
```

### Frontend Test Template

```javascript
const { startClient } = require('./harness');

describe('New Feature', () => {
    let client;
    beforeEach(() => { client = startClient('app.js'); });
    afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks(); });

    test('works correctly', () => {
        client.type('hello');
        client.output('answer');
        expect(client.messages('claude-message')).toHaveLength(1);
    });
});
```

## Common Issues

### PTY Tests Failing on Windows

**Problem:** PTY not available on Windows native
**Solution:** Run in WSL2

```bash
wsl
cd /mnt/c/Users/.../claude_connect
./run_tests.sh
```

### Async Tests Hanging

**Problem:** Event loop not properly cleaned up
**Solution:** Use `pytest-asyncio` and proper fixtures

```python
@pytest.mark.asyncio
async def test_async():
    await async_operation()
```

### Mock Not Applied

**Problem:** Import happens before patch
**Solution:** Import inside test or use `@patch` decorator

```python
def test_with_mock():
    with patch('module.thing') as mock:
        from module import function
        result = function()
        mock.assert_called()
```

### Tests Pass Locally, Fail in CI

**Problem:** Timing issues, different environments
**Solution:** Add appropriate waits, mock time-dependent code

```python
await asyncio.sleep(0.5)  # Give async operations time
```

## Debugging Tests

### Run with verbose output:
```bash
pytest -vv -s  # Show print statements
```

### Drop into debugger:
```bash
pytest --pdb  # On first failure
pytest --pdb --maxfail=1  # Stop immediately
```

### Run single test:
```bash
pytest path/to/test.py::TestClass::test_method -vv
```

### Show local variables on failure:
```bash
pytest -l
```

### Re-run failed tests:
```bash
pytest --lf  # Last failed
pytest --ff  # Failed first
```

## Continuous Integration

### GitHub Actions

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
    - uses: actions/checkout@v3

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'

    - name: Install Python dependencies
      run: pip install -r requirements-test.txt

    - name: Run backend tests
      run: |
        cd backend
        pytest --cov=. --cov-report=xml

    - name: Upload coverage
      uses: codecov/codecov-action@v3

    - name: Set up Node
      uses: actions/setup-node@v3
      with:
        node-version: '18'

    - name: Run frontend tests
      run: |
        cd frontend
        npm install
        npm test
```

## Performance Testing

### Load Testing

Test with multiple concurrent clients:

```python
@pytest.mark.asyncio
async def test_many_clients():
    """Test 100 concurrent clients."""
    clients = [create_client() for _ in range(100)]
    results = await asyncio.gather(*[
        connect_client(c) for c in clients
    ])
    assert all(results)
```

### Memory Testing

Monitor memory usage:

```python
import tracemalloc

tracemalloc.start()
# Run intensive test
current, peak = tracemalloc.get_traced_memory()
tracemalloc.stop()

assert peak < 100 * 1024 * 1024  # < 100MB
```

## Test Maintenance

### Best Practices

- ✅ Run tests before committing
- ✅ Update tests with feature changes
- ✅ Keep test data realistic
- ✅ Mock external dependencies
- ✅ Clean up resources in teardown
- ✅ Use descriptive test names
- ✅ Document complex test logic
- ✅ Keep tests fast
- ✅ Test edge cases
- ✅ Test error paths

### Code Review Checklist

- [ ] All tests pass
- [ ] Coverage didn't decrease
- [ ] New features have tests
- [ ] Tests are deterministic
- [ ] No hardcoded paths
- [ ] Proper cleanup
- [ ] Good test names

## Summary

**70+ tests covering:**
- ✅ Terminal session lifecycle
- ✅ WebSocket communication
- ✅ Message routing
- ✅ File operations
- ✅ UI rendering
- ✅ Claude detection
- ✅ ANSI colors
- ✅ Error handling
- ✅ Integration flows

**Run with:**
```bash
./run_tests.sh
```

**View coverage:**
```bash
open backend/htmlcov/index.html
open frontend/coverage/index.html
```
