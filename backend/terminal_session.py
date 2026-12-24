"""Terminal session manager using PTY.

Provides a general-purpose terminal connection that can run any command.
Compatible with Unix/WSL (requires PTY support).
"""

import asyncio
import fcntl
import logging
import os
import pty
import select
import struct
import termios
from typing import AsyncGenerator, Optional, Callable
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)


class TerminalSession:
    """Manages a PTY-based terminal session."""

    def __init__(self):
        self.master_fd: Optional[int] = None
        self.pid: Optional[int] = None
        self._read_task: Optional[asyncio.Task] = None
        self._output_callback: Optional[Callable[[bytes], None]] = None
        self.rows: int = 24
        self.cols: int = 80

    async def start(self, output_callback: Callable[[bytes], None], command: Optional[str] = None):
        """
        Start a new terminal session.

        Args:
            output_callback: Function to call with terminal output (bytes)
            command: Command to run (defaults to shell from config)
        """
        if self.is_alive():
            logger.warning("Terminal already running")
            return

        self._output_callback = output_callback
        cmd = command or config.terminal_command

        logger.info(f"Starting terminal: {cmd}")

        # Fork a child process with PTY
        pid, master_fd = pty.fork()

        if pid == 0:
            # Child process - exec the shell/command
            try:
                # Set working directory
                os.chdir(str(config.working_dir))

                # Set environment
                env = os.environ.copy()
                env['TERM'] = 'xterm-256color'
                env['LANG'] = 'en_US.UTF-8'

                # Execute command
                if isinstance(cmd, str):
                    # Shell string, run from a login shell so the profile
                    # (PATH etc.) applies to whatever command is configured.
                    # bash replaces itself with a single simple command, and
                    # stays as the parent for compound ones (cd x && tool,
                    # VAR=1 tool), which an explicit exec would reject.
                    argv = ['/bin/bash', '-l', '-c', cmd]
                    if cmd.strip() == '/bin/bash':
                        argv = ['/bin/bash', '-l']
                    os.execvpe('/bin/bash', argv, env)
                else:
                    # Command array
                    os.execvpe(cmd[0], cmd, env)
            except Exception as e:
                logger.error(f"Failed to exec: {e}")
                os._exit(1)
        else:
            # Parent process
            self.pid = pid
            self.master_fd = master_fd

            # Set terminal size
            self._set_terminal_size(self.rows, self.cols)

            # Start reading output
            self._read_task = asyncio.create_task(self._read_output())

            logger.info(f"Terminal started (pid={pid}, fd={master_fd})")

    def _set_terminal_size(self, rows: int, cols: int):
        """Set the terminal window size."""
        if self.master_fd is not None:
            try:
                size = struct.pack('HHHH', rows, cols, 0, 0)
                fcntl.ioctl(self.master_fd, termios.TIOCSWINSZ, size)
                self.rows = rows
                self.cols = cols
                logger.debug(f"Terminal size set to {rows}x{cols}")
            except Exception as e:
                logger.error(f"Failed to set terminal size: {e}")

    async def _read_output(self):
        """Continuously read output from PTY and call callback."""
        loop = asyncio.get_event_loop()

        while self.master_fd is not None:
            try:
                # Check if there's data to read (non-blocking)
                readable, _, _ = await loop.run_in_executor(
                    None,
                    select.select,
                    [self.master_fd], [], [], 0.1
                )

                if readable:
                    # Read available data
                    data = await loop.run_in_executor(
                        None,
                        os.read,
                        self.master_fd,
                        4096
                    )

                    if not data:
                        # EOF - process died
                        logger.info("Terminal EOF")
                        break

                    # Send to callback
                    if self._output_callback:
                        try:
                            self._output_callback(data)
                        except Exception as e:
                            logger.error(f"Error in output callback: {e}")

            except OSError as e:
                logger.error(f"PTY read error: {e}")
                break
            except Exception as e:
                logger.error(f"Unexpected error reading PTY: {e}")
                break

        logger.info("Terminal read loop ended")
        await self.cleanup()

    async def write(self, data: str):
        """Write data to the terminal."""
        if self.master_fd is None:
            logger.warning("Cannot write - terminal not running")
            return

        try:
            # Convert string to bytes
            data_bytes = data.encode('utf-8')

            # Write to PTY
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                os.write,
                self.master_fd,
                data_bytes
            )

            logger.debug(f"Wrote {len(data_bytes)} bytes to terminal")
        except Exception as e:
            logger.error(f"Failed to write to terminal: {e}")

    async def resize(self, rows: int, cols: int):
        """Resize the terminal."""
        if self.master_fd is not None:
            self._set_terminal_size(rows, cols)

    def is_alive(self) -> bool:
        """Check if terminal process is running."""
        if self.pid is None:
            return False

        try:
            # Check if process exists (doesn't kill it)
            os.kill(self.pid, 0)
            return True
        except OSError:
            return False

    async def cleanup(self):
        """Clean up resources."""
        # Cancel read task
        if self._read_task and not self._read_task.done():
            self._read_task.cancel()
            try:
                await self._read_task
            except asyncio.CancelledError:
                pass

        # Close file descriptor
        if self.master_fd is not None:
            try:
                os.close(self.master_fd)
                logger.debug("PTY closed")
            except Exception as e:
                logger.error(f"Error closing PTY: {e}")
            finally:
                self.master_fd = None

        # Wait for child process
        if self.pid is not None:
            try:
                os.waitpid(self.pid, 0)
                logger.info(f"Process {self.pid} reaped")
            except Exception as e:
                logger.debug(f"Waitpid error (process may be gone): {e}")
            finally:
                self.pid = None

    async def stop(self):
        """Stop the terminal session."""
        if self.pid is not None:
            try:
                # Try graceful termination first
                os.kill(self.pid, 15)  # SIGTERM
                await asyncio.sleep(0.5)

                # Force kill if still alive
                if self.is_alive():
                    os.kill(self.pid, 9)  # SIGKILL
                    logger.warning("Terminal killed (SIGKILL)")
                else:
                    logger.info("Terminal terminated gracefully")
            except Exception as e:
                logger.error(f"Error stopping terminal: {e}")

        await self.cleanup()


# Singleton instance
terminal_session = TerminalSession()
