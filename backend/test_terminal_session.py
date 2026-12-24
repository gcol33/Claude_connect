"""Tests for terminal_session.py"""

import asyncio
import os
import pytest
import time
from pathlib import Path
from terminal_session import TerminalSession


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
        await session.start(output_collector)

        # Wait a bit for session to initialize
        await asyncio.sleep(0.5)

        assert session.is_alive()
        assert session.master_fd is not None
        assert session.pid is not None

    @pytest.mark.asyncio
    async def test_session_write_read(self, session, output_collector):
        """Test writing to and reading from terminal."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        # Clear any initial output
        output_collector.collected.clear()

        # Write a simple command
        await session.write("echo 'Hello Terminal'\n")

        # Wait for output
        await asyncio.sleep(0.5)

        # Check we received output
        assert len(output_collector.collected) > 0

        # Combine all output
        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # Should contain our echo
        assert 'Hello Terminal' in output

    @pytest.mark.asyncio
    async def test_session_multiple_commands(self, session, output_collector):
        """Test running multiple commands."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        commands = [
            "echo 'Command 1'\n",
            "echo 'Command 2'\n",
            "echo 'Command 3'\n",
        ]

        for cmd in commands:
            output_collector.collected.clear()
            await session.write(cmd)
            await asyncio.sleep(0.3)

            output = b''.join(output_collector.collected).decode('utf-8', errors='replace')
            assert 'Command' in output

    @pytest.mark.asyncio
    async def test_session_resize(self, session, output_collector):
        """Test terminal resize functionality."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        # Test resize
        await session.resize(50, 120)

        assert session.rows == 50
        assert session.cols == 120

        # Verify terminal still works after resize
        output_collector.collected.clear()
        await session.write("echo 'After resize'\n")
        await asyncio.sleep(0.3)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')
        assert 'After resize' in output

    @pytest.mark.asyncio
    async def test_session_stop(self, session, output_collector):
        """Test stopping a terminal session."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        assert session.is_alive()

        # Stop the session
        await session.stop()
        await asyncio.sleep(0.3)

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

            await session.start(output_collector)
            await asyncio.sleep(0.3)

            output_collector.collected.clear()
            await session.write("pwd\n")
            await asyncio.sleep(0.3)

            output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

            # Should show our temp directory
            assert str(tmp_path) in output

        finally:
            # Restore original
            config.working_dir = original_dir

    @pytest.mark.asyncio
    async def test_session_environment(self, session, output_collector):
        """Test that terminal has correct environment variables."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        output_collector.collected.clear()
        await session.write("echo $TERM\n")
        await asyncio.sleep(0.3)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # Should have TERM set
        assert 'xterm' in output or 'TERM' in output

    @pytest.mark.asyncio
    async def test_session_multiline_output(self, session, output_collector):
        """Test handling multiline output."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        output_collector.collected.clear()

        # Command that produces multiline output
        await session.write("for i in 1 2 3; do echo Line $i; done\n")
        await asyncio.sleep(0.5)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        assert 'Line 1' in output
        assert 'Line 2' in output
        assert 'Line 3' in output

    @pytest.mark.asyncio
    async def test_session_special_characters(self, session, output_collector):
        """Test handling special characters."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        special_chars = "!@#$%^&*(){}[]"

        output_collector.collected.clear()
        await session.write(f"echo '{special_chars}'\n")
        await asyncio.sleep(0.3)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # Most special chars should appear in output
        assert any(char in output for char in special_chars)

    @pytest.mark.asyncio
    async def test_session_ctrl_c(self, session, output_collector):
        """Test sending Ctrl+C to interrupt command."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        # Start a long-running command
        await session.write("sleep 10\n")
        await asyncio.sleep(0.2)

        # Send Ctrl+C
        await session.write("\x03")  # Ctrl+C
        await asyncio.sleep(0.3)

        # Terminal should still be alive
        assert session.is_alive()

    @pytest.mark.asyncio
    async def test_session_cleanup_on_error(self, session, output_collector):
        """Test that session cleans up properly on errors."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        # Kill the process externally
        if session.pid:
            os.kill(session.pid, 9)

        # Wait for cleanup
        await asyncio.sleep(1.0)

        # Should detect process is dead
        assert not session.is_alive()

    @pytest.mark.asyncio
    async def test_session_concurrent_writes(self, session, output_collector):
        """Test handling concurrent writes."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        # Send multiple writes concurrently
        tasks = [
            session.write(f"echo 'Write {i}'\n")
            for i in range(5)
        ]

        await asyncio.gather(*tasks)
        await asyncio.sleep(0.5)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # All writes should appear
        for i in range(5):
            assert f'Write {i}' in output

    @pytest.mark.asyncio
    async def test_session_large_output(self, session, output_collector):
        """Test handling large output."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        output_collector.collected.clear()

        # Generate large output
        await session.write("seq 1 1000\n")
        await asyncio.sleep(1.0)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # Should contain first and last numbers
        assert '1' in output
        assert '1000' in output

    @pytest.mark.asyncio
    async def test_session_unicode(self, session, output_collector):
        """Test handling Unicode characters."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        unicode_text = "Hello 世界 🌍 émoji"

        output_collector.collected.clear()
        await session.write(f"echo '{unicode_text}'\n")
        await asyncio.sleep(0.3)

        output = b''.join(output_collector.collected).decode('utf-8', errors='replace')

        # Should handle unicode (though some chars might not display perfectly)
        assert 'Hello' in output

    @pytest.mark.asyncio
    async def test_session_exit_command(self, session, output_collector):
        """Test that exit command terminates session."""
        await session.start(output_collector)
        await asyncio.sleep(0.3)

        assert session.is_alive()

        # Send exit command
        await session.write("exit\n")
        await asyncio.sleep(0.5)

        # Session should have terminated
        assert not session.is_alive()

    @pytest.mark.asyncio
    async def test_session_custom_command(self, output_collector):
        """Test starting session with custom command."""
        session = TerminalSession()

        try:
            # Start with a simple command that exits immediately
            await session.start(output_collector, command="/bin/echo Hello")
            await asyncio.sleep(0.5)

            output = b''.join(output_collector.collected).decode('utf-8', errors='replace')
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
            for _ in range(50):
                await asyncio.sleep(0.1)
                output = b''.join(output_collector.collected).decode('utf-8', errors='replace')
                if "ok:/" in output:
                    break

            assert "ok:/" in output

        finally:
            if session.is_alive():
                await session.stop()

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
