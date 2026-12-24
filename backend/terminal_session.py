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
import subprocess
import sys
import termios
from typing import AsyncGenerator, Optional, Callable
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)

PTY_CHILD = Path(__file__).parent / "pty_child.py"


class TerminalSession:
    """Manages a PTY-based terminal session."""

    def __init__(self):
        self.master_fd: Optional[int] = None
        self.pid: Optional[int] = None
        self._process: Optional[subprocess.Popen] = None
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

        # Release what a process that ended by itself left behind, so that its
        # read loop does not continue on the new PTY
        await self.cleanup()

        if isinstance(cmd, str):
            # Shell string, run from a login shell so the profile
            # (PATH etc.) applies to whatever command is configured.
            # bash replaces itself with a single simple command, and
            # stays as the parent for compound ones (cd x && tool,
            # VAR=1 tool), which an explicit exec would reject.
            argv = ['/bin/bash', '-l', '-c', cmd]
            if cmd.strip() == '/bin/bash':
                argv = ['/bin/bash', '-l']
        else:
            # Command array
            argv = list(cmd)

        env = {**os.environ, 'TERM': 'xterm-256color', 'LANG': 'en_US.UTF-8'}

        master_fd, slave_fd = pty.openpty()
        try:
            # The server has threads (asyncio executor, file watcher), so the
            # child may run no Python code between fork and exec: a lock held
            # by another thread at the fork would never be released there.
            # subprocess forks and execs in C; pty_child.py does the setup
            # that has to happen inside the new session.
            self._process = subprocess.Popen(
                [sys.executable, '-I', '-S', str(PTY_CHILD), str(config.working_dir), *argv],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                env=env,
                start_new_session=True,
            )
        except Exception:
            os.close(master_fd)
            raise
        finally:
            os.close(slave_fd)

        self.pid = self._process.pid
        self.master_fd = master_fd

        # Set terminal size
        self._set_terminal_size(self.rows, self.cols)

        # Start reading output
        self._read_task = asyncio.create_task(self._read_output())

        logger.info(f"Terminal started (pid={self.pid}, fd={master_fd})")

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
        return self._process is not None and self._process.poll() is None

    async def cleanup(self):
        """Clean up resources."""
        # Cancel read task, unless it is the one cleaning up after itself
        if (
            self._read_task
            and self._read_task is not asyncio.current_task()
            and not self._read_task.done()
        ):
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
        if self._process is not None:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._process.wait)
            logger.info(f"Process {self.pid} reaped")
            self._process = None
            self.pid = None

    async def stop(self):
        """Stop the terminal session."""
        process = self._process
        if process is not None:
            try:
                # Try graceful termination first
                process.terminate()
                await asyncio.sleep(0.5)

                # Force kill if still alive
                if process.poll() is None:
                    process.kill()
                    logger.warning("Terminal killed (SIGKILL)")
                else:
                    logger.info("Terminal terminated gracefully")
            except Exception as e:
                logger.error(f"Error stopping terminal: {e}")

        await self.cleanup()


# Singleton instance
terminal_session = TerminalSession()
