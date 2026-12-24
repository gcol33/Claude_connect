"""Launcher for the process that runs in a PTY.

Usage: pty_child.py WORKING_DIR COMMAND [ARG...], with the PTY as stdin and in
a session of its own. Makes the PTY the controlling terminal, which job control
and Ctrl+C need, and then replaces itself with the command.
"""

import fcntl
import os
import sys
import termios


def main():
    working_dir, *argv = sys.argv[1:]
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    try:
        os.chdir(working_dir)
        os.execvp(argv[0], argv)
    except OSError as e:
        # stderr is the PTY, so the message appears in the terminal
        sys.exit(f"Cannot run {argv[0]} in {working_dir}: {e.strerror}")


if __name__ == "__main__":
    main()
