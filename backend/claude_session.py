"""Claude Code session manager using print mode with streaming JSON.

Uses Claude Code's programmatic interface (`-p` flag) instead of PTY.
Compatible with both Unix and Windows.
"""

import asyncio
import logging
import subprocess
import json
from typing import AsyncGenerator, Optional
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)

# Seconds to wait for the rest of stderr after a timed-out process was killed
STDERR_GRACE = 5


class ClaudeSession:
    """Manages Claude Code sessions using print mode with streaming JSON."""

    def __init__(self):
        self.session_id: Optional[str] = None
        self.process: Optional[subprocess.Popen] = None
        self._message_id = 0

    async def send_prompt(self, text: str) -> AsyncGenerator[dict, None]:
        """
        Send a prompt to Claude and yield streaming responses.

        Args:
            text: The prompt text to send

        Yields:
            Dictionaries with:
            - {"type": "status", "text": "status message", "id": message_id}
            - {"type": "text", "text": "response text", "id": message_id}
        """
        # Build command
        cmd = [
            config.claude_command,
            "-p",  # Prompt is read from stdin
            "--output-format", "stream-json",
            "--verbose",  # Required for stream-json
            "--dangerously-skip-permissions",  # Full access from phone
        ]

        # Continue previous session if exists
        if self.session_id:
            cmd.extend(["--resume", self.session_id])
            logger.debug(f"Resuming session: {self.session_id}")
            self._message_id += 1
            yield {"type": "status", "text": f"→ Resuming session {self.session_id[:8]}...", "id": self._message_id}
        else:
            self._message_id += 1
            yield {"type": "status", "text": "→ Starting new Claude session...", "id": self._message_id}

        logger.info(f"Starting Claude process: {' '.join(cmd)}")
        self._message_id += 1
        yield {"type": "status", "text": f"→ Spawning process: claude -p '{text[:30]}...'", "id": self._message_id}

        try:
            # Spawn Claude process
            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(config.working_dir),
                text=True,  # Text mode with line buffering
                bufsize=1,  # Line buffered for real-time output
                encoding='utf-8',
                errors='replace',
            )

            # Read streaming JSON output line-by-line
            loop = asyncio.get_event_loop()
            deadline = loop.time() + config.claude_timeout
            timed_out = False

            # Written off the event loop: a prompt larger than the pipe blocks
            # until the child reads it
            prompt_writer = loop.run_in_executor(
                None, self._write_prompt, self.process, text
            )

            # Drain stderr while stdout is being read: a child that fills the
            # stderr pipe would otherwise block and never finish its stdout
            stderr_reader = None
            if self.process.stderr:
                stderr_reader = loop.run_in_executor(None, self.process.stderr.read)

            if self.process.stdout:
                logger.debug("Starting to read Claude output...")
                self._message_id += 1
                yield {"type": "status", "text": "→ Reading Claude output stream...", "id": self._message_id}

                first_response = True
                while True:
                    # Read line in executor to avoid blocking
                    try:
                        line = await asyncio.wait_for(
                            loop.run_in_executor(None, self.process.stdout.readline),
                            timeout=max(deadline - loop.time(), 0)
                        )
                    except asyncio.TimeoutError:
                        timed_out = True
                        logger.error(f"Claude exceeded {config.claude_timeout} s, killing it")
                        self.process.kill()
                        self._message_id += 1
                        yield {
                            "type": "text",
                            "text": f"\n[Error: Claude did not finish within "
                                    f"{config.claude_timeout} s and was stopped]\n",
                            "id": self._message_id
                        }
                        break

                    if not line:
                        logger.debug("EOF reached on stdout")
                        self._message_id += 1
                        yield {"type": "status", "text": "→ Stream complete", "id": self._message_id}
                        break  # EOF

                    try:
                        # Parse JSON (already a string in text mode)
                        line = line.strip()
                        if not line:
                            continue

                        logger.debug(f"Received JSON line: {line[:100]}...")
                        data = json.loads(line)
                        msg_type = data.get("type")
                        logger.debug(f"Message type: {msg_type}")

                        # Process different message types
                        if msg_type == "assistant":
                            if first_response:
                                self._message_id += 1
                                yield {"type": "status", "text": "✓ Claude responding...", "id": self._message_id}
                                first_response = False

                            # Extract text from content blocks
                            message = data.get("message", {})
                            for block in message.get("content", []):
                                if block.get("type") == "text":
                                    text_content = block.get("text", "")
                                    if text_content:
                                        self._message_id += 1
                                        logger.debug(f"Yielding text chunk (id={self._message_id}): {text_content[:50]}...")
                                        yield {"type": "text", "text": text_content, "id": self._message_id}

                        elif msg_type == "result":
                            # Capture session ID for continuity
                            new_session_id = data.get("session_id")
                            if new_session_id:
                                self.session_id = new_session_id
                                logger.info(f"Session ID: {self.session_id}")
                                self._message_id += 1
                                yield {"type": "status", "text": f"✓ Session saved: {self.session_id[:8]}", "id": self._message_id}

                        elif msg_type == "error":
                            error_msg = data.get("error", "Unknown error")
                            logger.error(f"Claude error: {error_msg}")
                            self._message_id += 1
                            yield {"type": "text", "text": f"\n[Error: {error_msg}]\n", "id": self._message_id}

                    except json.JSONDecodeError as e:
                        logger.warning(f"Failed to parse JSON line: {line[:100]}: {e}")
                        continue
                    except Exception as e:
                        logger.error(f"Error processing Claude output: {e}")
                        continue

            # Wait for process to complete
            await loop.run_in_executor(None, self.process.wait)
            await prompt_writer

            # Check for errors in stderr
            if stderr_reader is not None:
                try:
                    # Descendants of a killed process can keep the pipe open
                    stderr_text = await asyncio.wait_for(
                        stderr_reader, timeout=STDERR_GRACE if timed_out else None
                    )
                except asyncio.TimeoutError:
                    stderr_text = ""
                if stderr_text and stderr_text.strip():
                    logger.warning(f"Claude stderr: {stderr_text}")

        except Exception as e:
            logger.error(f"Error in send_prompt: {e}")
            self._message_id += 1
            yield {"type": "text", "text": f"\n[System Error: {e}]\n", "id": self._message_id}

        finally:
            self.process = None

    @staticmethod
    def _write_prompt(process: subprocess.Popen, text: str):
        """Send the prompt to the process and close its stdin.

        On the command line, a prompt starting with "-" would be parsed as an
        option, and a long one would exceed the argument length limit.
        """
        try:
            # Bytes, so that newlines are not translated on Windows
            process.stdin.buffer.write(text.encode('utf-8', errors='replace'))
            process.stdin.close()
        except OSError as e:
            logger.warning(f"Claude did not read the whole prompt: {e}")

    def is_alive(self) -> bool:
        """Check if Claude process is currently running."""
        return self.process is not None and self.process.poll() is None

    def stop(self):
        """Stop the current Claude process if running."""
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
                logger.info("Claude process terminated")
            except subprocess.TimeoutExpired:
                self.process.kill()
                logger.warning("Claude process killed (timeout)")
            except Exception as e:
                logger.error(f"Error stopping Claude: {e}")
            finally:
                self.process = None

    def restart(self):
        """
        Restart the session by clearing session ID.
        Next prompt will start a fresh conversation.
        """
        self.stop()
        self.session_id = None
        logger.info("Session restarted (session ID cleared)")


# Singleton instance
claude_session = ClaudeSession()
