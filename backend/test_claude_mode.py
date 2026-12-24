"""Tests for the print-mode backend: Claude session, its WebSocket handler, file watcher."""

import asyncio
import json
import subprocess
import sys

import pytest
from unittest.mock import AsyncMock, patch
from watchdog.events import FileDeletedEvent, FileModifiedEvent

from claude_session import ClaudeSession
from config import config
from file_browser import file_browser
from file_watcher import FileChangeHandler


class TestClaudeSession:
    """Test the print-mode Claude process wrapper."""

    @pytest.mark.asyncio
    async def test_large_stderr_does_not_block_stdout(self, tmp_path):
        """A child that writes more stderr than a pipe holds still delivers its reply."""
        fake = tmp_path / "fake_claude.py"
        fake.write_text(
            "import sys, json\n"
            "sys.stderr.write('x' * 300000)\n"
            "sys.stderr.flush()\n"
            "print(json.dumps({'type': 'assistant', 'message': "
            "{'content': [{'type': 'text', 'text': 'hi'}]}}))\n"
        )
        session = ClaudeSession()

        async def collect():
            return [m async for m in session.send_prompt("x")]

        real_popen = subprocess.Popen

        def fake_popen(cmd, **kwargs):
            return real_popen([sys.executable, str(fake)], **kwargs)

        with patch.object(config, "working_dir", tmp_path), \
                patch("claude_session.subprocess.Popen", side_effect=fake_popen):
            try:
                messages = await asyncio.wait_for(collect(), timeout=20)
            finally:
                if session.process is not None:
                    session.process.kill()

        assert [m["text"] for m in messages if m["type"] == "text"] == ["hi"]


class TestClaudeHandlerRestart:
    """Test the restart message in print mode."""

    @pytest.mark.asyncio
    async def test_restart_clears_session_and_reports_running(self):
        import websocket_handler as handler

        ws = AsyncMock()
        handler.manager.active_connections.add(ws)
        handler.claude_session.session_id = "abcdef123456"
        try:
            await handler.handle_message(ws, json.dumps({"type": "restart"}))
        finally:
            handler.manager.active_connections.discard(ws)
            handler.claude_session.session_id = None

        statuses = [
            call.args[0]["payload"]["claude"]
            for call in ws.send_json.call_args_list
            if call.args[0]["type"] == "status"
        ]
        assert statuses == ["restarting", "running"]
        assert handler.claude_session.session_id is None


class TestFileChangeHandler:
    """Test file watcher event filtering."""

    def test_delete_right_after_modify_is_reported(self, tmp_path):
        events = []
        with patch.object(config, "working_dir", tmp_path):
            handler = FileChangeHandler(lambda path, change, abs_path: events.append((path, change)))
        target = str(tmp_path / "a.txt")

        try:
            handler.on_modified(FileModifiedEvent(target))
            handler.on_modified(FileModifiedEvent(target))
            handler.on_deleted(FileDeletedEvent(target))

            assert events == [("a.txt", "modified"), ("a.txt", "deleted")]
            assert "a.txt" not in file_browser.get_recently_modified()
        finally:
            file_browser.clear_modified("a.txt")
