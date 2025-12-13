# Terminal Mode for Claude Connect

## Overview

I've created a terminal emulator version of Claude Connect that works like Terminus - it connects to a real terminal session via PTY while preserving all the Claude-specific rendering features.

## What Changed

### New Files Created

1. **backend/terminal_session.py**
   - PTY-based terminal session manager
   - Supports any shell command (bash, zsh, etc.)
   - Real-time bidirectional I/O
   - Terminal resizing support

2. **backend/websocket_handler_terminal.py**
   - WebSocket handler for terminal mode
   - Handles raw input/output
   - Keeps file browser functionality
   - Supports special keys (ESC, TAB, arrows, etc.)

3. **frontend/app_terminal.js**
   - Hybrid terminal/Claude UI
   - Auto-detects Claude output and renders markdown
   - Supports ANSI color codes for terminal output
   - Preserves all Claude features (thinking indicators, code highlighting, etc.)

### Modified Files

1. **backend/config.py**
   - Added `terminal_command` setting (defaults to `/bin/bash`)
   - Keeps `claude_command` for legacy mode

## Key Features

### Terminal Mode
- Full PTY terminal connection
- ANSI color support
- Raw terminal I/O
- Keyboard control (ESC, TAB, arrows)
- Terminal resizing

### Claude Detection
- Automatically detects Claude output
- Switches to markdown rendering when Claude responds
- Falls back to raw terminal for other commands
- Preserves code highlighting, thinking indicators

### File Browser
- Still works in terminal mode
- Browse files, inject content, reference paths
- Live file change detection

## How to Use

### Switch to Terminal Mode

1. **Update main.py** to use terminal mode:
   ```python
   # Replace this import:
   from websocket_handler import websocket_endpoint, manager

   # With this:
   from websocket_handler_terminal import websocket_endpoint, manager

   # And replace this import:
   from claude_session import claude_session

   # With this:
   from terminal_session import terminal_session
   ```

2. **Update frontend** to use terminal mode:
   ```html
   <!-- In frontend/index.html, replace: -->
   <script src="/static/app.js"></script>

   <!-- With: -->
   <script src="/static/app_terminal.js"></script>
   ```

3. **Configure terminal** (optional):
   ```bash
   export TERMINAL_COMMAND="/bin/zsh"  # or any shell
   ```

### Running

Start the server as usual:
```bash
cd backend
python main.py
```

Access from your phone or browser - now you have a full terminal with Claude rendering!

## How It Works

### Architecture

```
Phone/Browser ←→ WebSocket ←→ FastAPI ←→ PTY ←→ Any Command
                                  ↓
                            File Watcher
```

### Claude Detection Algorithm

The frontend uses heuristics to detect Claude output:
1. Checks for markdown patterns (headers, code blocks, lists, etc.)
2. Counts markdown-like chunks (threshold: 3)
3. Switches to markdown rendering mode
4. Falls back to raw terminal for non-Claude output

### Message Flow

**User types command:**
1. Frontend sends `{type: "prompt", payload: {text: "..."} }`
2. Backend writes to PTY: `command\n`
3. PTY executes command
4. Output streams back via WebSocket
5. Frontend renders (markdown if Claude, ANSI if terminal)

**Special keys:**
1. Frontend sends `{type: "key", payload: {key: "TAB"} }`
2. Backend translates to ANSI sequence
3. PTY receives raw key
4. Works like real terminal

## Running Claude in Terminal Mode

To use Claude within the terminal:

```bash
# Just run claude like normal
claude

# Or with flags
claude --dangerously-skip-permissions

# The UI will auto-detect Claude output and render markdown!
```

## Benefits Over Original

### Original (Print Mode)
- ✅ Cross-platform (Windows native)
- ✅ Structured JSON output
- ❌ One command at a time
- ❌ No shell features
- ❌ Can't run other commands

### Terminal Mode
- ✅ Full terminal access
- ✅ Run any command
- ✅ Shell features (pipes, redirects, etc.)
- ✅ Auto-detects and renders Claude
- ✅ ANSI colors for other tools
- ❌ Requires Unix/WSL (PTY needed)

## Platform Requirements

**⚠️ Unix/WSL Only**

Terminal mode uses PTY which requires Unix. On Windows, you must run in WSL2.

- **Windows**: Must use WSL2
- **Mac/Linux**: Native support

The original Claude print mode still works on Windows natively.

## Configuration Options

```bash
# Terminal command (default: /bin/bash)
export TERMINAL_COMMAND="/bin/zsh"

# Working directory (for file browser and terminal cwd)
export CLAUDE_WORKING_DIR="/your/projects"

# Server binding
export CLAUDE_CONNECT_HOST="0.0.0.0"
export CLAUDE_CONNECT_PORT="8080"
```

## Troubleshooting

### Terminal not starting
- Check PTY support: `python -c "import pty; print('OK')"`
- Ensure bash exists: `which bash`
- Check permissions in WSL

### Claude detection not working
- Ensure Claude outputs markdown
- Check detection threshold (currently 3 chunks)
- Manually trigger with markdown in any command

### ANSI colors not showing
- Check terminal supports ANSI: `echo -e "\x1b[31mRed\x1b[0m"`
- Update `ansiToHtml()` function for more codes

## Next Steps

### Quick Wins
- [ ] Add more ANSI escape code support
- [ ] Configurable Claude detection threshold
- [ ] Terminal color themes

### Future Enhancements
- [ ] Multiple terminal tabs
- [ ] Terminal scrollback search
- [ ] Session recording/playback
- [ ] Split panes

## Implementation Details

### PTY Session

**terminal_session.py:**
- Uses `pty.fork()` to create pseudo-terminal
- Child process runs shell
- Parent reads/writes via PTY file descriptor
- Async I/O with asyncio executor

### WebSocket Protocol

**Terminal mode messages:**
```json
// Input
{"type": "prompt", "payload": {"text": "command"}}
{"type": "input", "payload": {"text": "raw"}}
{"type": "key", "payload": {"key": "TAB"}}
{"type": "resize", "payload": {"rows": 24, "cols": 80}}

// Output
{"type": "chunk", "payload": {"text": "...", "done": false}, "id": 123}
{"type": "status", "payload": {"terminal": "running"}}
```

### Frontend Rendering

**app_terminal.js:**
1. Receives chunks via WebSocket
2. Buffers output (debounced rendering)
3. Detects Claude vs terminal output
4. Renders markdown (Claude) or ANSI (terminal)
5. Adds timestamps and copy buttons

## Summary

You now have a full-featured terminal emulator that:
- Runs in your browser
- Works from your phone (mobile-optimized)
- Supports any command
- Auto-detects and beautifies Claude output
- Preserves all original features (file browser, etc.)

It's the best of both worlds: Terminus-like terminal access with Claude-specific enhancements.
