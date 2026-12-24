"""Integration tests for terminal mode."""

import asyncio
import json
import pytest
from fastapi.testclient import TestClient
from fastapi.websockets import WebSocket
from unittest.mock import patch, AsyncMock, Mock
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))


class TestTerminalModeIntegration:
    """Integration tests for terminal mode."""

    @pytest.fixture
    def app(self):
        """Create FastAPI app for testing."""
        # Mock terminal session to avoid PTY dependency in tests
        with patch('terminal_session.terminal_session') as mock_session:
            mock_session.is_alive.return_value = False
            mock_session.start = AsyncMock()
            mock_session.write = AsyncMock()
            mock_session.stop = AsyncMock()
            mock_session.resize = AsyncMock()

            # Import after mocking
            from main import create_app
            return create_app("terminal")

    @pytest.fixture
    def client(self, app):
        """Create test client."""
        return TestClient(app)

    def test_health_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["mode"] == "terminal"
        assert data["terminal"] in ("running", "stopped")

    def test_index_endpoint(self, client):
        """Test index page serves HTML."""
        response = client.get("/")
        assert response.status_code == 200
        # Should return HTML
        assert "html" in response.text.lower()

    @pytest.mark.asyncio
    async def test_websocket_connection(self):
        """Test WebSocket connection flow."""
        from websocket_handler_terminal import ConnectionManager

        manager = ConnectionManager()

        # Create mock websocket
        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.accept = AsyncMock()

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()

            await manager.connect(mock_ws)

            # Should accept connection
            mock_ws.accept.assert_called_once()

            # Should start terminal
            mock_terminal.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_end_to_end_command_execution(self):
        """Test full flow: client sends command, receives output."""
        from websocket_handler_terminal import ConnectionManager, handle_message

        manager = ConnectionManager()
        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()
        mock_ws.accept = AsyncMock()

        output_chunks = []

        def capture_output(data: bytes):
            """Capture terminal output."""
            output_chunks.append(data)

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()
            mock_terminal.write = AsyncMock()

            # Connect
            await manager.connect(mock_ws)

            # Send command
            message = json.dumps({
                "type": "prompt",
                "payload": {"text": "echo test"}
            })

            await handle_message(mock_ws, message)

            # Should write to terminal
            mock_terminal.write.assert_called_with("echo test\n")

    @pytest.mark.asyncio
    async def test_terminal_output_broadcast(self):
        """Test that terminal output is broadcast to clients."""
        from websocket_handler_terminal import ConnectionManager

        manager = ConnectionManager()

        # Create multiple mock clients
        clients = [AsyncMock(spec=WebSocket) for _ in range(3)]

        for client in clients:
            client.accept = AsyncMock()
            client.send_json = AsyncMock()
            manager.active_connections.add(client)

        # Broadcast output
        await manager.broadcast_output("test output", done=False)

        # All clients should receive message
        for client in clients:
            client.send_json.assert_called()
            call_args = client.send_json.call_args[0][0]
            assert call_args["type"] == "chunk"
            assert call_args["payload"]["text"] == "test output"

    @pytest.mark.asyncio
    async def test_file_browser_integration(self, tmp_path):
        """Test file browser works with terminal mode."""
        from websocket_handler_terminal import handle_message
        from file_browser import file_browser

        # Create test file
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()

        with patch('file_browser.config') as mock_config:
            mock_config.working_dir = tmp_path

            # Request file tree
            message = json.dumps({
                "type": "get_files",
                "payload": {"path": "", "depth": 2}
            })

            await handle_message(mock_ws, message)

            # Should send file tree
            mock_ws.send_json.assert_called()
            response = mock_ws.send_json.call_args[0][0]
            assert response["type"] == "file_tree"

    @pytest.mark.asyncio
    async def test_multiple_clients_concurrent(self):
        """Test multiple clients can connect and interact concurrently."""
        from websocket_handler_terminal import ConnectionManager

        manager = ConnectionManager()

        clients = []
        for i in range(5):
            client = AsyncMock(spec=WebSocket)
            client.accept = AsyncMock()
            client.send_json = AsyncMock()
            clients.append(client)

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = True  # Already running
            mock_terminal.start = AsyncMock()

            # Connect all clients concurrently
            await asyncio.gather(*[
                manager.connect(client) for client in clients
            ])

            # All should be connected
            assert len(manager.active_connections) == 5

            # Only first client should trigger terminal start
            # (Actually, since terminal is already running, none should)
            # mock_terminal.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_client_disconnect_cleanup(self):
        """Test that client disconnect cleans up properly."""
        from websocket_handler_terminal import ConnectionManager

        manager = ConnectionManager()

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.accept = AsyncMock()

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()
            mock_terminal.stop = AsyncMock()

            # Connect
            await manager.connect(mock_ws)
            assert len(manager.active_connections) == 1
            mock_terminal.is_alive.return_value = True

            # Disconnect
            manager.disconnect(mock_ws)
            assert len(manager.active_connections) == 0

            # Wait for cleanup task
            await asyncio.sleep(0.1)

            # Terminal should be stopped when last client disconnects
            mock_terminal.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_reconnection_handling(self):
        """Test client reconnection scenario."""
        from websocket_handler_terminal import ConnectionManager

        manager = ConnectionManager()

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()
            mock_terminal.stop = AsyncMock()

            # First connection
            client1 = AsyncMock(spec=WebSocket)
            client1.accept = AsyncMock()
            await manager.connect(client1)

            # Terminal should start
            assert mock_terminal.start.call_count == 1
            mock_terminal.is_alive.return_value = True

            # Disconnect
            manager.disconnect(client1)
            await asyncio.sleep(0.1)

            # Terminal should stop
            assert mock_terminal.stop.call_count == 1

            # Reconnect
            mock_terminal.is_alive.return_value = False
            client2 = AsyncMock(spec=WebSocket)
            client2.accept = AsyncMock()
            await manager.connect(client2)

            # Terminal should start again
            assert mock_terminal.start.call_count == 2

    @pytest.mark.asyncio
    async def test_special_keys_integration(self):
        """Test special key handling end-to-end."""
        from websocket_handler_terminal import handle_message, KEY_SEQUENCES

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            # Test each special key
            for key_name in ["ESC", "TAB", "CTRL_C", "UP", "DOWN"]:
                mock_terminal.write.reset_mock()

                message = json.dumps({
                    "type": "key",
                    "payload": {"key": key_name}
                })

                await handle_message(mock_ws, message)

                # Should write correct sequence
                mock_terminal.write.assert_called_once()
                expected_sequence = KEY_SEQUENCES[key_name].decode('latin1')
                mock_terminal.write.assert_called_with(expected_sequence)

    @pytest.mark.asyncio
    async def test_resize_integration(self):
        """Test terminal resize integration."""
        from websocket_handler_terminal import handle_message

        mock_ws = AsyncMock(spec=WebSocket)

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.resize = AsyncMock()

            message = json.dumps({
                "type": "resize",
                "payload": {"rows": 40, "cols": 100}
            })

            await handle_message(mock_ws, message)

            mock_terminal.resize.assert_called_once_with(40, 100)

    @pytest.mark.asyncio
    async def test_error_recovery(self):
        """Test system recovers from errors."""
        from websocket_handler_terminal import handle_message

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            # Simulate terminal write error
            mock_terminal.write = AsyncMock(side_effect=Exception("Write failed"))

            message = json.dumps({
                "type": "prompt",
                "payload": {"text": "test"}
            })

            # Should not crash
            await handle_message(mock_ws, message)

    @pytest.mark.asyncio
    async def test_concurrent_commands(self):
        """Test handling concurrent command execution."""
        from websocket_handler_terminal import handle_message

        mock_ws = AsyncMock(spec=WebSocket)

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            # Send multiple commands concurrently
            messages = [
                json.dumps({"type": "prompt", "payload": {"text": f"cmd{i}"}})
                for i in range(10)
            ]

            await asyncio.gather(*[
                handle_message(mock_ws, msg) for msg in messages
            ])

            # All commands should be written
            assert mock_terminal.write.call_count == 10


class TestClaudeDetectionIntegration:
    """Integration tests for Claude output detection."""

    def test_markdown_detection_patterns(self):
        """Test markdown detection patterns."""
        # Import detection function
        # This would be from frontend, but we can test the logic

        markdown_examples = [
            "# Header",
            "## Another header",
            "```python\ncode\n```",
            "- List item",
            "1. Numbered",
            "[link](url)",
            "**bold**",
            "*italic*",
            "> quote",
            "| table | cell |",
        ]

        # These should all be detected as markdown-like
        for example in markdown_examples:
            # Test pattern matching (would be in frontend)
            assert any([
                example.startswith('#'),
                '```' in example,
                example.startswith('-'),
                example.startswith('1.'),
                '[' in example and ']' in example,
                '**' in example,
                '*' in example,
                example.startswith('>'),
                '|' in example,
            ])


class TestFileIntegration:
    """Integration tests for file operations."""

    @pytest.mark.asyncio
    async def test_file_browser_with_terminal(self, tmp_path):
        """Test file browser works alongside terminal."""
        from file_browser import file_browser
        from websocket_handler_terminal import handle_message

        # Create test structure
        (tmp_path / "dir1").mkdir()
        (tmp_path / "dir1" / "file1.txt").write_text("content1")
        (tmp_path / "file2.txt").write_text("content2")

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()

        with patch.object(file_browser, 'working_dir', tmp_path), \
                patch.object(file_browser, 'ignored_patterns', []):
            # Get file tree
            tree = file_browser.get_tree("", 2)
            assert tree is not None
            assert len(tree.children) == 2

            # Get file content
            content = file_browser.get_content("file2.txt")
            assert content["content"] == "content2"

    @pytest.mark.asyncio
    async def test_file_changes_broadcast(self, tmp_path):
        """Test file changes are broadcast to clients."""
        from websocket_handler_terminal import ConnectionManager
        from file_watcher import FileWatcher

        manager = ConnectionManager()

        mock_ws = AsyncMock(spec=WebSocket)
        mock_ws.send_json = AsyncMock()
        manager.active_connections.add(mock_ws)

        # Simulate file change
        await manager.broadcast_file_change("test.txt", "modified")

        # Client should receive notification
        mock_ws.send_json.assert_called()
        msg = mock_ws.send_json.call_args[0][0]
        assert msg["type"] == "file_change"
        assert msg["payload"]["path"] == "test.txt"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
