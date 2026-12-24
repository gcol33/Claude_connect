#!/usr/bin/env python3
"""
Switch between Claude print mode and terminal mode.
Usage: python switch_mode.py [terminal|claude]

The choice is stored in the mode file that the server reads at start-up.
The CLAUDE_CONNECT_MODE environment variable takes precedence over it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from config import MODE_FILE  # noqa: E402
from modes import MODES  # noqa: E402


def switch_mode(mode: str, mode_file: Path = MODE_FILE):
    """Store the mode the server starts in."""
    if mode not in MODES:
        print(f"Unknown mode '{mode}'. Use one of: {', '.join(MODES)}")
        sys.exit(1)

    mode_file.parent.mkdir(parents=True, exist_ok=True)
    mode_file.write_text(mode + "\n", encoding="utf-8")

    print(f"Switched to {mode} mode: {MODES[mode].description}")
    print("Restart the server: python backend/main.py")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python switch_mode.py [terminal|claude]")
        print()
        print("Modes:")
        for name, mode in MODES.items():
            print(f"  {name:<8} - {mode.description}")
        sys.exit(1)

    switch_mode(sys.argv[1].lower())
