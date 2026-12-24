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


    @pytest.mark.asyncio
    @pytest.mark.parametrize("prompt", [
        "--version",
        "- first item\n- second item",
        "grüße \U0001f30d",
        "x" * 300000,
    ], ids=["option", "list", "unicode", "long"])
    async def test_prompt_reaches_claude_unchanged(self, tmp_path, prompt):
        """The prompt is data: it never becomes an argument of the command."""
        fake = tmp_path / "echo_claude.py"
        fake.write_text(
            "import sys, json\n"
            "text = sys.stdin.buffer.read().decode('utf-8')\n"
            "print(json.dumps({'type': 'assistant', 'message': {'content': [\n"
            "    {'type': 'text', 'text': json.dumps([sys.argv[1:], text])}]}}))\n"
        )
        session = ClaudeSession()

        async def collect():
            return [m async for m in session.send_prompt(prompt)]

        real_popen = subprocess.Popen

        def fake_popen(cmd, **kwargs):
            return real_popen([sys.executable, str(fake), *cmd[1:]], **kwargs)

        with patch.object(config, "working_dir", tmp_path), \
                patch("claude_session.subprocess.Popen", side_effect=fake_popen):
            messages = await asyncio.wait_for(collect(), timeout=60)

        replies = [m["text"] for m in messages if m["type"] == "text"]
        assert len(replies) == 1
        args, received = json.loads(replies[0])
        assert received == prompt
        assert prompt not in args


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


class TestClaudeTimeout:
    """Test the per-request time limit of the Claude process."""

    @pytest.mark.asyncio
    async def test_hung_process_is_stopped_after_timeout(self, tmp_path):
        fake = tmp_path / "hung_claude.py"
        fake.write_text("import time\ntime.sleep(60)\n")
        session = ClaudeSession()
        spawned = []

        async def collect():
            return [m async for m in session.send_prompt("x")]

        real_popen = subprocess.Popen

        def fake_popen(cmd, **kwargs):
            spawned.append(real_popen([sys.executable, str(fake)], **kwargs))
            return spawned[-1]

        with patch.object(config, "working_dir", tmp_path), \
                patch.object(config, "claude_timeout", 1), \
                patch("claude_session.subprocess.Popen", side_effect=fake_popen):
            try:
                messages = await asyncio.wait_for(collect(), timeout=30)
            finally:
                for process in spawned:
                    process.kill()

        texts = [m["text"] for m in messages if m["type"] == "text"]
        assert len(texts) == 1
        assert "did not finish within 1 s" in texts[0]
        assert spawned[0].poll() is not None
        assert session.process is None


class TestClaudeHistory:
    """Test that print-mode conversations reach the history."""

    @pytest.fixture
    async def history(self, tmp_path):
        """The handler module backed by a database in tmp_path."""
        import websocket_handler as handler
        from storage import Storage

        store = Storage()
        store.db_path = tmp_path / "history.db"
        await store.connect()
        await store.start_session()
        with patch.object(handler, "storage", store):
            yield handler
        await store.close()

    @staticmethod
    async def ask(handler, ws, message):
        """Send one client message and return what the client received."""
        ws.send_json.reset_mock()
        await handler.handle_message(ws, json.dumps(message))
        return [call.args[0] for call in ws.send_json.call_args_list]

    @pytest.mark.asyncio
    async def test_prompt_and_reply_are_logged(self, history):
        async def fake_send_prompt(text):
            yield {"type": "status", "text": "starting", "id": 1}
            yield {"type": "text", "text": "The answer is 42", "id": 2}
            yield {"type": "text", "text": "and nothing else", "id": 3}

        ws = AsyncMock()
        history.manager.active_connections.add(ws)
        try:
            with patch.object(history.claude_session, "send_prompt", fake_send_prompt):
                sent = await self.ask(
                    history, ws, {"type": "prompt", "payload": {"text": "what is it?"}}
                )
            chunks = [m for m in sent if m["type"] == "chunk"]
            assert [(m["payload"]["text"], m["payload"]["done"]) for m in chunks] == [
                ("The answer is 42", False), ("and nothing else", False), ("", True)
            ]

            sent = await self.ask(history, ws, {"type": "get_history", "payload": {}})
            logged = {
                (m["message_type"], m["direction"], m["content"], m["message_id"])
                for m in sent[0]["payload"]["messages"]
            }
            assert logged == {
                ("prompt", "in", "what is it?", None),
                ("chunk", "out", "The answer is 42", 2),
                ("chunk", "out", "and nothing else", 3),
            }

            sent = await self.ask(
                history, ws, {"type": "search_history", "payload": {"query": "answer"}}
            )
            assert [m["content"] for m in sent[0]["payload"]["results"]] == [
                "The answer is 42"
            ]
        finally:
            history.manager.active_connections.discard(ws)

    @pytest.mark.asyncio
    async def test_storage_failure_does_not_interrupt_reply(self, history):
        async def fake_send_prompt(text):
            yield {"type": "text", "text": "still delivered", "id": 1}

        ws = AsyncMock()
        history.manager.active_connections.add(ws)
        try:
            with patch.object(history.claude_session, "send_prompt", fake_send_prompt), \
                    patch.object(history.storage, "log_message",
                                 AsyncMock(side_effect=RuntimeError("disk full"))):
                sent = await self.ask(
                    history, ws, {"type": "prompt", "payload": {"text": "hello"}}
                )
        finally:
            history.manager.active_connections.discard(ws)

        assert [m["type"] for m in sent] == ["chunk", "chunk"]
        assert sent[0]["payload"]["text"] == "still delivered"
