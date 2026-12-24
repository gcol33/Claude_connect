"""Tests for websocket_handler_terminal.py"""

import asyncio
import json
import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from fastapi import WebSocket
from websocket_handler_terminal import (
    ConnectionManager,
    handle_message,
    KEY_SEQUENCES,
)


class MockWebSocket:
    """Mock WebSocket for testing."""

    def __init__(self):
        self.accepted = False
        self.closed = False
        self.sent_messages = []
        self.receive_queue = asyncio.Queue()

    async def accept(self):
        self.accepted = True

    async def send_json(self, data):
        self.sent_messages.append(data)

    async def receive_text(self):
        return await self.receive_queue.get()

    async def close(self):
        self.closed = True


class SlowStopTerminal:
    """Terminal stand-in whose stop takes time, like the SIGTERM grace period."""

    def __init__(self):
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.stopping = asyncio.Event()

    def is_alive(self):
        return self.alive

    async def start(self, output_callback):
        self.starts += 1
        self.alive = True

    async def stop(self):
        self.stops += 1
        self.stopping.set()
        await asyncio.sleep(0.2)
        self.alive = False


class TestConnectionManager:
    """Test suite for ConnectionManager."""

    @pytest.fixture
    def manager(self):
        """Create a ConnectionManager instance."""
        return ConnectionManager()

    @pytest.fixture
    def mock_websocket(self):
        """Create a mock WebSocket."""
        return MockWebSocket()

    @pytest.mark.asyncio
    async def test_connect(self, manager, mock_websocket):
        """Test connecting a WebSocket client."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()

            await manager.connect(mock_websocket)

            assert mock_websocket.accepted
            assert mock_websocket in manager.active_connections
            assert len(mock_websocket.sent_messages) > 0

            # Should send status message
            status_msg = mock_websocket.sent_messages[0]
            assert status_msg["type"] == "status"

    @pytest.mark.asyncio
    async def test_connect_starts_terminal(self, manager, mock_websocket):
        """Test that connect starts terminal if not running."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = False
            mock_terminal.start = AsyncMock()

            await manager.connect(mock_websocket)

            # Should start terminal
            mock_terminal.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_reuses_terminal(self, manager, mock_websocket):
        """Test that connect reuses existing terminal."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = True
            mock_terminal.start = AsyncMock()

            await manager.connect(mock_websocket)

            # Should NOT start new terminal
            mock_terminal.start.assert_not_called()

    def test_disconnect(self, manager, mock_websocket):
        """Test disconnecting a WebSocket client."""
        manager.active_connections.add(mock_websocket)

        manager.disconnect(mock_websocket)

        assert mock_websocket not in manager.active_connections

    @pytest.mark.asyncio
    async def test_disconnect_stops_terminal(self, manager, mock_websocket):
        """Test that disconnect stops terminal when no clients left."""
        manager.active_connections.add(mock_websocket)

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.is_alive.return_value = True
            mock_terminal.stop = AsyncMock()

            manager.disconnect(mock_websocket)

            # Wait for async stop task
            await asyncio.sleep(0.1)

            # Should stop terminal
            mock_terminal.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_reconnect_while_terminal_is_stopping(self, manager):
        """A client that connects during the stop gets a new terminal."""
        terminal = SlowStopTerminal()
        first, second = MockWebSocket(), MockWebSocket()

        with patch('websocket_handler_terminal.terminal_session', terminal):
            await manager.connect(first)
            manager.disconnect(first)
            await terminal.stopping.wait()

            await manager.connect(second)

            assert terminal.is_alive()
            assert (terminal.starts, terminal.stops) == (2, 1)
            assert second.sent_messages[-1] == {
                "type": "status",
                "payload": {"terminal": "running"},
            }

    @pytest.mark.asyncio
    async def test_reconnect_before_stop_keeps_terminal(self, manager):
        """A client that connects before the stop begins keeps the terminal."""
        terminal = SlowStopTerminal()
        first, second = MockWebSocket(), MockWebSocket()

        with patch('websocket_handler_terminal.terminal_session', terminal):
            await manager.connect(first)
            manager.disconnect(first)
            await manager.connect(second)
            await asyncio.sleep(0.5)

            assert terminal.is_alive()
            assert (terminal.starts, terminal.stops) == (1, 0)

    @pytest.mark.asyncio
    async def test_send_personal(self, manager, mock_websocket):
        """Test sending personal message to specific client."""
        message = {"type": "test", "data": "hello"}

        await manager.send_personal(mock_websocket, message)

        assert message in mock_websocket.sent_messages

    @pytest.mark.asyncio
    async def test_send_personal_error_handling(self, manager):
        """Test send_personal handles errors gracefully."""
        bad_websocket = Mock()
        bad_websocket.send_json = AsyncMock(side_effect=Exception("Send failed"))

        # Should not raise exception
        await manager.send_personal(bad_websocket, {"type": "test"})

    @pytest.mark.asyncio
    async def test_broadcast(self, manager):
        """Test broadcasting message to all clients."""
        ws1 = MockWebSocket()
        ws2 = MockWebSocket()
        manager.active_connections.add(ws1)
        manager.active_connections.add(ws2)

        message = {"type": "broadcast", "data": "hello all"}

        await manager.broadcast(message)

        assert message in ws1.sent_messages
        assert message in ws2.sent_messages

    @pytest.mark.asyncio
    async def test_broadcast_removes_disconnected(self, manager):
        """Test broadcast removes disconnected clients."""
        good_ws = MockWebSocket()
        bad_ws = Mock()
        bad_ws.send_json = AsyncMock(side_effect=Exception("Disconnected"))

        manager.active_connections.add(good_ws)
        manager.active_connections.add(bad_ws)

        await manager.broadcast({"type": "test"})

        # Bad client should be removed
        assert good_ws in manager.active_connections
        assert bad_ws not in manager.active_connections

    @pytest.mark.asyncio
    async def test_broadcast_output(self, manager, mock_websocket):
        """Test broadcasting terminal output."""
        manager.active_connections.add(mock_websocket)

        await manager.broadcast_output("test output", done=False)

        assert len(mock_websocket.sent_messages) > 0
        msg = mock_websocket.sent_messages[-1]

        assert msg["type"] == "chunk"
        assert msg["payload"]["text"] == "test output"
        assert msg["payload"]["done"] is False
        assert "id" in msg

    @pytest.mark.asyncio
    async def test_broadcast_file_change(self, manager, mock_websocket):
        """Test broadcasting file change event."""
        manager.active_connections.add(mock_websocket)

        await manager.broadcast_file_change("/path/to/file.txt", "modified")

        msg = mock_websocket.sent_messages[-1]
        assert msg["type"] == "file_change"
        assert msg["payload"]["path"] == "/path/to/file.txt"
        assert msg["payload"]["change"] == "modified"

    def test_on_terminal_output(self, manager, mock_websocket):
        """Test terminal output callback."""
        manager.active_connections.add(mock_websocket)

        # Call callback with test data
        manager.on_terminal_output(b"test output")

        # Give async task time to run
        # (In real async test, we'd await the created task)

    def test_on_terminal_output_unicode(self, manager, mock_websocket):
        """Test terminal output callback with unicode."""
        manager.active_connections.add(mock_websocket)

        # Unicode bytes
        manager.on_terminal_output("Hello 世界".encode('utf-8'))

        # Should not crash with unicode

    def test_on_terminal_output_invalid_utf8(self, manager, mock_websocket):
        """Test terminal output callback with invalid UTF-8."""
        manager.active_connections.add(mock_websocket)

        # Invalid UTF-8 sequence
        manager.on_terminal_output(b'\xff\xfe')

        # Should handle gracefully with replacement chars


    @pytest.mark.asyncio
    async def test_on_terminal_output_multibyte_split_across_reads(self, manager, mock_websocket):
        """A character cut in two by the PTY read boundary arrives intact."""
        manager.active_connections.add(mock_websocket)

        data = "é世".encode('utf-8')
        manager.on_terminal_output(data[:1])
        manager.on_terminal_output(data[1:3])
        manager.on_terminal_output(data[3:])
        await asyncio.sleep(0.05)

        text = "".join(m["payload"]["text"] for m in mock_websocket.sent_messages)
        assert text == "é世"


class TestHandleMessage:
    """Test suite for message handling."""

    @pytest.fixture
    def mock_websocket(self):
        """Create a mock WebSocket."""
        return MockWebSocket()

    @pytest.mark.asyncio
    async def test_handle_prompt_message(self, mock_websocket):
        """Test handling prompt message."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            message = json.dumps({
                "type": "prompt",
                "payload": {"text": "echo hello"}
            })

            await handle_message(mock_websocket, message)

            # Should write to terminal with newline
            mock_terminal.write.assert_called_once_with("echo hello\n")

    @pytest.mark.asyncio
    async def test_handle_input_message(self, mock_websocket):
        """Test handling raw input message."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            message = json.dumps({
                "type": "input",
                "payload": {"text": "raw text"}
            })

            await handle_message(mock_websocket, message)

            # Should write without newline
            mock_terminal.write.assert_called_once_with("raw text")

    @pytest.mark.asyncio
    async def test_handle_key_message(self, mock_websocket):
        """Test handling key sequence message."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            for key, sequence in KEY_SEQUENCES.items():
                mock_terminal.write.reset_mock()

                message = json.dumps({
                    "type": "key",
                    "payload": {"key": key}
                })

                await handle_message(mock_websocket, message)

                # Should write key sequence
                mock_terminal.write.assert_called_once()
                call_arg = mock_terminal.write.call_args[0][0]
                assert call_arg == sequence.decode('latin1')

    @pytest.mark.asyncio
    async def test_handle_unknown_key(self, mock_websocket):
        """Test handling unknown key sequence."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            message = json.dumps({
                "type": "key",
                "payload": {"key": "UNKNOWN_KEY"}
            })

            await handle_message(mock_websocket, message)

            # Should not crash, should not write
            mock_terminal.write.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_resize_message(self, mock_websocket):
        """Test handling resize message."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.resize = AsyncMock()

            message = json.dumps({
                "type": "resize",
                "payload": {"rows": 50, "cols": 120}
            })

            await handle_message(mock_websocket, message)

            # Should resize terminal
            mock_terminal.resize.assert_called_once_with(50, 120)

    @pytest.mark.asyncio
    async def test_handle_ping_message(self, mock_websocket):
        """Test handling ping message."""
        message = json.dumps({"type": "ping"})

        await handle_message(mock_websocket, message)

        # Should respond with pong
        assert len(mock_websocket.sent_messages) > 0
        pong_msg = mock_websocket.sent_messages[-1]
        assert pong_msg["type"] == "pong"

    @pytest.mark.asyncio
    async def test_handle_restart_message(self, mock_websocket):
        """Test handling restart message."""
        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.stop = AsyncMock()
            mock_terminal.start = AsyncMock()

            message = json.dumps({"type": "restart"})

            manager = ConnectionManager()
            manager.broadcast = AsyncMock()

            with patch('websocket_handler_terminal.manager', manager):
                await handle_message(mock_websocket, message)

                # Should stop and start terminal
                mock_terminal.stop.assert_called_once()
                mock_terminal.start.assert_called_once_with(manager.on_terminal_output)

    @pytest.mark.asyncio
    async def test_handle_get_files_message(self, mock_websocket):
        """Test handling get_files message."""
        with patch('websocket_handler_terminal.file_browser') as mock_browser:
            mock_tree = Mock()
            mock_tree.to_dict.return_value = {"name": "root", "children": []}
            mock_browser.get_tree.return_value = mock_tree

            message = json.dumps({
                "type": "get_files",
                "payload": {"path": "/test", "depth": 3}
            })

            await handle_message(mock_websocket, message)

            # Should request file tree
            mock_browser.get_tree.assert_called_once_with("/test", 3)

            # Should send response
            assert len(mock_websocket.sent_messages) > 0
            response = mock_websocket.sent_messages[-1]
            assert response["type"] == "file_tree"

    @pytest.mark.asyncio
    async def test_handle_get_file_content_message(self, mock_websocket):
        """Test handling get_file_content message."""
        with patch('websocket_handler_terminal.file_browser') as mock_browser:
            mock_browser.get_content.return_value = {
                "content": "file content",
                "name": "test.txt"
            }

            message = json.dumps({
                "type": "get_file_content",
                "payload": {"path": "/test/file.txt"}
            })

            await handle_message(mock_websocket, message)

            # Should get file content
            mock_browser.get_content.assert_called_once_with("/test/file.txt")

            # Should send response
            response = mock_websocket.sent_messages[-1]
            assert response["type"] == "file_content"

    @pytest.mark.asyncio
    async def test_handle_search_files_message(self, mock_websocket):
        """Test handling search_files message."""
        with patch('websocket_handler_terminal.file_browser') as mock_browser:
            mock_browser.search.return_value = [
                {"path": "/test/file1.txt"},
                {"path": "/test/file2.txt"}
            ]

            message = json.dumps({
                "type": "search_files",
                "payload": {"query": "test", "path": "/"}
            })

            await handle_message(mock_websocket, message)

            # Should search files
            mock_browser.search.assert_called_once_with("test", "/")

            # Should send results
            response = mock_websocket.sent_messages[-1]
            assert response["type"] == "search_results"

    @pytest.mark.asyncio
    async def test_handle_unknown_message_type(self, mock_websocket):
        """Test handling unknown message type."""
        message = json.dumps({
            "type": "unknown_type",
            "payload": {}
        })

        # Should not crash
        await handle_message(mock_websocket, message)

    @pytest.mark.asyncio
    async def test_handle_invalid_json(self, mock_websocket):
        """Test handling invalid JSON."""
        message = "{ invalid json }"

        # Should not crash
        await handle_message(mock_websocket, message)

    @pytest.mark.asyncio
    async def test_handle_empty_message(self, mock_websocket):
        """Test handling empty message."""
        message = "{}"

        # Should not crash
        await handle_message(mock_websocket, message)

    @pytest.mark.asyncio
    async def test_handle_message_missing_payload(self, mock_websocket):
        """Test handling message without payload."""
        message = json.dumps({"type": "prompt"})

        with patch('websocket_handler_terminal.terminal_session') as mock_terminal:
            mock_terminal.write = AsyncMock()

            # Should handle gracefully
            await handle_message(mock_websocket, message)


class TestKeySequences:
    """Test suite for key sequence mappings."""

    def test_all_keys_have_sequences(self):
        """Test that all expected keys are mapped."""
        expected_keys = [
            "ESC", "TAB", "STAB", "UP", "DOWN", "LEFT", "RIGHT",
            "ENTER", "CTRL_C", "CTRL_D", "CTRL_Z", "DEL"
        ]

        for key in expected_keys:
            assert key in KEY_SEQUENCES
            assert isinstance(KEY_SEQUENCES[key], bytes)

    def test_key_sequences_are_valid(self):
        """Test that key sequences are valid escape codes."""
        # ESC should be \x1b
        assert KEY_SEQUENCES["ESC"] == b"\x1b"

        # TAB should be \t
        assert KEY_SEQUENCES["TAB"] == b"\t"

        # ENTER should be \r
        assert KEY_SEQUENCES["ENTER"] == b"\r"

        # CTRL_C should be \x03
        assert KEY_SEQUENCES["CTRL_C"] == b"\x03"

        # Arrow keys should start with ESC[
        assert KEY_SEQUENCES["UP"].startswith(b"\x1b[")
        assert KEY_SEQUENCES["DOWN"].startswith(b"\x1b[")
        assert KEY_SEQUENCES["LEFT"].startswith(b"\x1b[")
        assert KEY_SEQUENCES["RIGHT"].startswith(b"\x1b[")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
