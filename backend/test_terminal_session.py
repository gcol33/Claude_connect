"""Tests for terminal_session.py"""

import asyncio
import os
import sys
import threading
import warnings

import pytest
from terminal_session import TerminalSession

# A login shell reads the user's profile before it accepts input, which takes
# seconds on a loaded machine, so every wait is bounded by this limit and ends
# as soon as its condition holds
WAIT_LIMIT = 120.0


async def wait_until(condition, timeout: float = WAIT_LIMIT) -> bool:
    """Poll condition until it holds; return whether it did within timeout."""
    deadline = asyncio.get_event_loop().time() + timeout
    while not condition():
        if asyncio.get_event_loop().time() >= deadline:
            return False
        await asyncio.sleep(0.05)
    return True


def text_of(collector) -> str:
    """Terminal output collected so far, decoded."""
    return b''.join(collector.collected).decode('utf-8', errors='replace')


async def wait_for_text(collector, *texts: str, timeout: float = WAIT_LIMIT) -> str:
    """Wait until every text occurs in the collected output; return the output."""
    await wait_until(lambda: all(t in text_of(collector) for t in texts), timeout)
    return text_of(collector)


async def start_shell(session, collector):
    """Start the default shell and return once it executes commands."""
    await session.start(collector)
    # The terminal echoes the typed line with the arithmetic unexpanded, so
    # the sum only appears once the shell has run the command
    await session.write("echo ready-$((40+2))\n")
    output = await wait_for_text(collector, "ready-42")
    assert "ready-42" in output, "shell did not become ready"
    collector.collected.clear()


class TestTerminalSession:
    """Test suite for TerminalSession class."""

    @pytest.fixture
    async def session(self):
        """Create a terminal session for testing."""
        session = TerminalSession()
        yield session
        # Cleanup
        if session.is_alive():
            await session.stop()

    @pytest.fixture
    def output_collector(self):
        """Fixture to collect terminal output."""
        collected = []

        def collector(data: bytes):
            collected.append(data)

        collector.collected = collected
        return collector

    @pytest.mark.asyncio
    async def test_session_start(self, session, output_collector):
        """Test starting a terminal session."""
        await start_shell(session, output_collector)

        assert session.is_alive()
        assert session.master_fd is not None
        assert session.pid is not None

    @pytest.mark.asyncio
    async def test_session_write_read(self, session, output_collector):
        """Test writing to and reading from terminal."""
        await start_shell(session, output_collector)

        await session.write("echo 'Hello Terminal'\n")
        output = await wait_for_text(output_collector, "Hello Terminal")

        assert 'Hello Terminal' in output

    @pytest.mark.asyncio
    async def test_session_multiple_commands(self, session, output_collector):
        """Test running multiple commands."""
        await start_shell(session, output_collector)

        for i in (1, 2, 3):
            output_collector.collected.clear()
            await session.write(f"echo Command $(({i}*11))\n")
            output = await wait_for_text(output_collector, f"Command {i * 11}")

            assert f"Command {i * 11}" in output

    @pytest.mark.asyncio
    async def test_session_resize(self, session, output_collector):
        """Test terminal resize functionality."""
        await start_shell(session, output_collector)

        # Test resize
        await session.resize(50, 120)

        assert session.rows == 50
        assert session.cols == 120

        # The shell reports the new size
        await session.write("stty size\n")
        output = await wait_for_text(output_collector, "50 120")

        assert '50 120' in output

    @pytest.mark.asyncio
    async def test_session_stop(self, session, output_collector):
        """Test stopping a terminal session."""
        await start_shell(session, output_collector)

        assert session.is_alive()

        # Stop the session
        await session.stop()

        assert not session.is_alive()
        assert session.master_fd is None
        assert session.pid is None

    @pytest.mark.asyncio
    async def test_session_working_directory(self, session, output_collector, tmp_path):
        """Test that session starts in correct working directory."""
        from config import config

        # Save original working dir
        original_dir = config.working_dir

        try:
            # Set temporary working directory
            config.working_dir = tmp_path

            await start_shell(session, output_collector)

            await session.write("pwd\n")
            output = await wait_for_text(output_collector, str(tmp_path))

            # Should show our temp directory
            assert str(tmp_path) in output

        finally:
            # Restore original
            config.working_dir = original_dir

    @pytest.mark.asyncio
    async def test_session_environment(self, session, output_collector):
        """Test that terminal has correct environment variables."""
        await start_shell(session, output_collector)

        await session.write("echo term=$TERM\n")
        output = await wait_for_text(output_collector, "term=xterm")

        assert 'term=xterm' in output

    @pytest.mark.asyncio
    async def test_session_multiline_output(self, session, output_collector):
        """Test handling multiline output."""
        await start_shell(session, output_collector)

        # Command that produces multiline output
        await session.write("for i in 1 2 3; do echo Line $i; done\n")
        output = await wait_for_text(output_collector, "Line 1", "Line 2", "Line 3")

        assert 'Line 1' in output
        assert 'Line 2' in output
        assert 'Line 3' in output

    @pytest.mark.asyncio
    async def test_session_special_characters(self, session, output_collector):
        """Test handling special characters."""
        await start_shell(session, output_collector)

        special_chars = "!@#$%^&*(){}[]"

        await session.write(f"echo '<{special_chars}>'; echo done-$((1+1))\n")
        output = await wait_for_text(output_collector, "done-2")

        # The quoted string comes back unchanged
        assert f"<{special_chars}>\r\n" in output

    @pytest.mark.asyncio
    async def test_session_ctrl_c(self, session, output_collector):
        """Test sending Ctrl+C to interrupt command."""
        await start_shell(session, output_collector)

        # Start a long-running command
        await session.write("sleep 30\n")
        await wait_for_text(output_collector, "sleep 30")

        # Ctrl+C ends the sleep, and the shell runs the next command
        await session.write("\x03")
        await session.write("echo after-$((1+1))\n")
        output = await wait_for_text(output_collector, "after-2", timeout=20)

        assert 'after-2' in output
        assert session.is_alive()

    @pytest.mark.asyncio
    async def test_session_cleanup_on_error(self, session, output_collector):
        """Test that session cleans up properly on errors."""
        await start_shell(session, output_collector)

        # Kill the process externally
        os.kill(session.pid, 9)

        # Should detect process is dead
        assert await wait_until(lambda: not session.is_alive())

    @pytest.mark.asyncio
    async def test_session_concurrent_writes(self, session, output_collector):
        """Test handling concurrent writes."""
        await start_shell(session, output_collector)

        # Send multiple writes concurrently
        tasks = [
            session.write(f"echo 'Write {i}'\n")
            for i in range(5)
        ]

        await asyncio.gather(*tasks)
        expected = [f"Write {i}" for i in range(5)]
        output = await wait_for_text(output_collector, *expected)

        # All writes should appear
        for text in expected:
            assert text in output

    @pytest.mark.asyncio
    async def test_session_large_output(self, session, output_collector):
        """Test handling large output."""
        await start_shell(session, output_collector)

        # Generate large output
        await session.write("seq 1 1000; echo done-$((1+1))\n")
        output = await wait_for_text(output_collector, "done-2")

        # Every number arrives, in order
        numbers = "".join(f"{n}\r\n" for n in range(1, 1001))
        assert numbers in output

    @pytest.mark.asyncio
    async def test_session_unicode(self, session, output_collector):
        """Test handling Unicode characters."""
        await start_shell(session, output_collector)

        unicode_text = "Hello 世界 🌍 émoji"

        await session.write(f"echo '<{unicode_text}>'; echo done-$((1+1))\n")
        output = await wait_for_text(output_collector, "done-2")

        assert f"<{unicode_text}>\r\n" in output

    @pytest.mark.asyncio
    async def test_session_exit_command(self, session, output_collector):
        """Test that exit command terminates session."""
        await start_shell(session, output_collector)

        assert session.is_alive()

        # Send exit command
        await session.write("exit\n")

        # Session should have terminated
        assert await wait_until(lambda: not session.is_alive())

    @pytest.mark.asyncio
    async def test_session_custom_command(self, output_collector):
        """Test starting session with custom command."""
        session = TerminalSession()

        try:
            # Start with a simple command that exits immediately
            await session.start(output_collector, command="/bin/echo Hello")
            output = await wait_for_text(output_collector, "Hello")

            assert 'Hello' in output

        finally:
            if session.is_alive():
                await session.stop()

    @pytest.mark.asyncio
    async def test_session_compound_command(self, output_collector):
        """A command string with shell syntax runs as the shell would run it."""
        session = TerminalSession()

        try:
            await session.start(
                output_collector,
                command="cd / && MARK=ok /bin/sh -c 'echo \"$MARK:$PWD\"'",
            )
            output = await wait_for_text(output_collector, "ok:/")

            assert "ok:/" in output

        finally:
            if session.is_alive():
                await session.stop()

    @pytest.mark.asyncio
    async def test_start_with_other_threads_running(self, output_collector):
        """Forking to run Python code beside other threads can deadlock the child."""
        release = threading.Event()
        thread = threading.Thread(target=release.wait)
        thread.start()
        session = TerminalSession()

        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                await session.start(output_collector, command=["/bin/echo", "started"])
            # Python 3.12 and later warn about such a fork
            assert [str(w.message) for w in caught if "fork" in str(w.message)] == []

            output = await wait_for_text(output_collector, "started")

            assert "started" in output

        finally:
            release.set()
            thread.join()
            if session.is_alive():
                await session.stop()

    @pytest.mark.asyncio
    async def test_session_has_controlling_terminal(self, output_collector):
        """/dev/tty is the PTY, and the command leads the foreground group."""
        session = TerminalSession()

        try:
            await session.start(output_collector, command=[
                sys.executable, "-c",
                "import os; tty = os.open('/dev/tty', os.O_RDWR); "
                "print('controlling', os.tcgetpgrp(tty) == os.getpid())",
            ])
            output = await wait_for_text(output_collector, "controlling True", timeout=30)

            assert "controlling True" in output

        finally:
            if session.is_alive():
                await session.stop()

    @pytest.mark.asyncio
    async def test_missing_command_is_reported_in_terminal(self, output_collector):
        """A command that cannot run leaves a message and a dead session."""
        session = TerminalSession()

        await session.start(output_collector, command=["/no/such/command"])
        output = await wait_for_text(output_collector, "No such file", timeout=30)

        assert "Cannot run /no/such/command" in output
        assert await wait_until(lambda: not session.is_alive())
        await session.stop()

    @pytest.mark.asyncio
    async def test_start_again_after_process_ended(self, output_collector):
        """A session can be started again as soon as its process is gone."""
        session = TerminalSession()

        try:
            for text in ("first", "second"):
                await session.start(output_collector, command=["/bin/echo", text])
                assert text in await wait_for_text(output_collector, text, timeout=30)
                assert await wait_until(lambda: not session.is_alive())
        finally:
            await session.stop()

        assert session.master_fd is None
        assert session.pid is None

    def test_is_alive_no_session(self):
        """Test is_alive returns False when no session."""
        session = TerminalSession()
        assert not session.is_alive()

    @pytest.mark.asyncio
    async def test_write_no_session(self, session):
        """Test writing to non-existent session doesn't crash."""
        # Should not raise exception
        await session.write("test\n")
        # Nothing should happen
        assert not session.is_alive()

    @pytest.mark.asyncio
    async def test_resize_no_session(self, session):
        """Test resizing non-existent session doesn't crash."""
        # Should not raise exception
        await session.resize(24, 80)
        # Nothing should happen
        assert session.rows == 24
        assert session.cols == 80


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
