# Claude Connect

Mobile-first web interface for controlling Claude CLI from a phone over Tailscale.

## Installation

**⚠️ Unix/Linux Required**

This project uses Unix PTY (pseudo-terminal) functionality which is **not available on Windows**.

**Windows users:** Must use WSL (Windows Subsystem for Linux)
**Mac/Linux users:** Run directly

### Why WSL?

Terminal emulation libraries like `ptyprocess` claim cross-platform support but actually depend on Unix modules (`fcntl`, `termios`, etc.). WSL provides a genuine Linux environment, ensuring:
- Proper PTY behavior for Claude CLI
- Correct handling of ANSI escape sequences
- Stable terminal I/O

### Prerequisites

- **Windows:** WSL2 installed and configured
- **Mac/Linux:** Native environment
- Python 3.8+
- Claude CLI installed and authenticated
- Tailscale (optional, for remote access)

### Setup

#### Easy Method (Windows)

**Just double-click** `start.bat` in the project folder!

Or from Command Prompt:
```cmd
cd "C:\Users\Gilles Colling\Documents\dev\claude_connect"
start.bat
```

#### Manual Method (WSL)

1. Open WSL terminal and navigate to the project:
```bash
cd "/mnt/c/Users/Gilles Colling/Documents/dev/claude_connect"
```

2. Run the startup script:
```bash
bash run.sh
```

The script will:
- Create a virtual environment if needed
- Install dependencies from requirements.txt
- Start the FastAPI server on port 8080

### Access

- **Local**: http://localhost:8080
- **Tailscale**: http://[your-tailscale-ip]:8080
- **iPhone**: Add to Home Screen for PWA experience

### Configuration

Set environment variables to customize:

```bash
export CLAUDE_CONNECT_HOST="0.0.0.0"  # Bind address
export CLAUDE_CONNECT_PORT="8080"      # Port
export CLAUDE_WORKING_DIR="$HOME/projects"  # File browser root
export HISTORY_RETENTION_DAYS="30"     # Message history retention
export CLAUDE_CONNECT_MODE="claude"    # "claude" (print mode) or "terminal" (PTY shell)
export CLAUDE_TIMEOUT="300"            # Seconds before a Claude request is stopped
```

## Architecture

```
Phone (Safari) ←→ WebSocket ←→ FastAPI ←→ PTY ←→ Claude CLI
                                  ↓
                               SQLite
```

### Components

**Backend** (`backend/`)
- `main.py` - FastAPI server with WebSocket endpoint
- `claude_session.py` - PTY-based Claude CLI process manager
- `websocket_handler.py` - Message routing and broadcasting
- `storage.py` - SQLite conversation history
- `file_browser.py` - Secure file browsing
- `file_watcher.py` - Watchdog-based file change monitoring
- `config.py` - Configuration management

**Frontend** (`frontend/`)
- `index.html` - Mobile-first single-page app
- `app.js` - WebSocket client, markdown rendering, file browser
- `style.css` - iOS-optimized styles with safe areas
- `manifest.json` - PWA configuration

**Data** (`data/`)
- `claude.db` - SQLite database (created automatically)

## Features

### ✅ Implemented (Milestones 1-6)

- ✅ Real-time streaming Claude CLI output via WebSocket
- ✅ Control strip (ESC, TAB, arrows, Enter) for terminal control
- ✅ Markdown rendering with syntax highlighting
- ✅ File browser with search and preview
- ✅ Live file change monitoring
- ✅ Persistent conversation history (SQLite)
- ✅ Reconnection handling with message sync
- ✅ iOS keyboard and safe area handling
- ✅ PWA support (installable on iPhone)
- ✅ Dark mode
- ✅ Copy buttons for code and responses

### Mobile Optimizations

- Single-column layout, no sidebars
- 44pt minimum tap targets
- Control strip for terminal keys
- `dvh` units for proper viewport height
- Safe area insets for notch/home indicator
- Visual Viewport API for keyboard handling
- Aggressive WebSocket reconnection on app backgrounding
- Haptic feedback on control taps

## WebSocket Protocol

### Client → Server

```json
{ "type": "prompt", "payload": { "text": "..." } }
{ "type": "key", "payload": { "key": "ESC|TAB|STAB|UP|DOWN|ENTER|CTRL_C" } }
{ "type": "sync", "payload": { "since": <message_id> } }
{ "type": "get_files", "payload": { "path": "..." } }
{ "type": "get_file_content", "payload": { "path": "..." } }
{ "type": "restart" }
{ "type": "ping" }
```

### Server → Client

```json
{ "type": "chunk", "payload": { "text": "...", "done": false }, "id": 123 }
{ "type": "status", "payload": { "claude": "running|idle|dead" } }
{ "type": "file_tree", "payload": { "tree": [...] } }
{ "type": "file_content", "payload": { "path": "...", "content": "..." } }
{ "type": "file_change", "payload": { "path": "...", "change": "modified|created|deleted" } }
{ "type": "pong" }
```

## Security

- Binds only to specified host (use Tailscale IP for remote access)
- Path traversal protection in file browser
- No authentication (relies on Tailscale network isolation)
- File browser filtered (excludes .git, node_modules, .env, etc.)
- 1MB file size limit for preview

## Development

### Manual Start

```bash
# In WSL
cd backend
source ../venv/bin/activate
python main.py
```

### Watch Logs

```bash
# Server logs to stdout
python backend/main.py
```

### Edit & Reload

- Backend: Restart server to pick up changes
- Frontend: Refresh browser (no build step needed)

## Troubleshooting

### "Module 'termios' not found"

This means you're running on Windows directly. The app requires WSL or Linux because it uses Unix PTY functionality.

### WebSocket won't connect

- Check firewall settings
- Verify the server is binding to the correct interface
- For Tailscale access, ensure host is set to `0.0.0.0` or your Tailscale IP

### Claude won't start

- Verify Claude CLI is installed: `which claude`
- Check Claude is authenticated: `claude --help`
- Check working directory exists and is accessible

### File browser shows nothing

- Verify `CLAUDE_WORKING_DIR` is set correctly
- Check directory permissions
- Look for errors in server logs

## Project Status

All planned features (Milestones 1-6) are implemented:

- **Milestone 1**: ✅ Basic Communication
- **Milestone 2**: ✅ File Browser
- **Milestone 3**: ✅ Streaming & Markdown
- **Milestone 4**: ✅ Persistence
- **Milestone 5**: ✅ History Management
- **Milestone 6**: ✅ Polish

## Testing Priority

1. iPhone Safari (primary target)
2. Android Chrome (secondary)
3. Desktop browsers (not optimized)

## Files

```
claude_connect/
├── backend/           # Python FastAPI backend
├── frontend/          # Vanilla JS frontend
├── data/              # SQLite database
├── requirements.txt   # Python dependencies
├── run.sh            # WSL startup script
└── README.md         # This file
```

## License

Personal project - not licensed for distribution.
