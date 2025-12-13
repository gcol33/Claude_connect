#!/usr/bin/env python3
"""
Switch between Claude print mode and terminal mode.
Usage: python switch_mode.py [terminal|claude]
"""

import sys
from pathlib import Path
import shutil

def switch_mode(mode: str):
    """Switch between terminal and claude mode."""
    backend_dir = Path(__file__).parent / "backend"
    frontend_dir = Path(__file__).parent / "frontend"

    main_py = backend_dir / "main.py"
    index_html = frontend_dir / "index.html"

    if mode == "terminal":
        print("🔄 Switching to TERMINAL mode...")
        print("   - Using PTY-based terminal session")
        print("   - Full terminal access with Claude rendering\n")

        # Backup original files
        if not (backend_dir / "main.py.claude").exists():
            shutil.copy(main_py, backend_dir / "main.py.claude")
        if not (frontend_dir / "index.html.claude").exists():
            shutil.copy(index_html, frontend_dir / "index.html.claude")

        # Update main.py imports
        with open(main_py, 'r') as f:
            content = f.read()

        content = content.replace(
            'from claude_session import claude_session',
            'from terminal_session import terminal_session'
        )
        content = content.replace(
            'from websocket_handler import websocket_endpoint, manager',
            'from websocket_handler_terminal import websocket_endpoint, manager'
        )

        with open(main_py, 'w') as f:
            f.write(content)

        # Update index.html script
        with open(index_html, 'r') as f:
            html_content = f.read()

        html_content = html_content.replace(
            '<script src="/static/app.js"></script>',
            '<script src="/static/app_terminal.js"></script>'
        )

        with open(index_html, 'w') as f:
            f.write(html_content)

        print("✅ Switched to terminal mode!")
        print("   Restart the server: python backend/main.py\n")

    elif mode == "claude":
        print("🔄 Switching to CLAUDE mode...")
        print("   - Using Claude print mode (cross-platform)")
        print("   - Structured JSON output\n")

        # Restore from backups if they exist
        if (backend_dir / "main.py.claude").exists():
            shutil.copy(backend_dir / "main.py.claude", main_py)
        if (frontend_dir / "index.html.claude").exists():
            shutil.copy(frontend_dir / "index.html.claude", index_html)

        print("✅ Switched to Claude mode!")
        print("   Restart the server: python backend/main.py\n")

    else:
        print("❌ Unknown mode. Use 'terminal' or 'claude'")
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python switch_mode.py [terminal|claude]")
        print()
        print("Modes:")
        print("  terminal - PTY-based terminal with Claude rendering")
        print("  claude   - Claude print mode (original)")
        sys.exit(1)

    mode = sys.argv[1].lower()
    switch_mode(mode)
