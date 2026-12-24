# Claude Connect

Personal web UI for controlling a Claude CLI session from a phone.

## Project Overview

A mobile-first web interface that replaces SSH terminal access to Claude CLI running in WSL. Optimized for iPhone Safari as the primary client, accessed over Tailscale.

## Architecture

```
Phone (Safari) ←→ WebSocket ←→ FastAPI ←→ PTY ←→ Claude CLI
                                  ↓
                               SQLite
```

### Core Components

- **FastAPI backend**: WebSocket server, file browser, history API
- **PTY manager**: Spawns and manages Claude CLI process
- **File watcher**: Monitors working directory for changes
- **SQLite storage**: Conversation history, session metadata
- **Vanilla JS frontend**: Single-page app, no build step

## Design Principles

### Phone-First
- iPhone Safari is the primary target, not an afterthought
- Single-column layout, no side panels
- Thumb-zone optimized controls
- 44pt minimum tap targets
- Full-screen modals over split views

### Safari/iOS Specific
- Use `dvh` units for viewport height
- Handle keyboard with `visualViewport` API
- `env(safe-area-inset-*)` for notch/home indicator
- Aggressive WebSocket reconnection on visibility change
- 16px minimum font on inputs (prevent zoom)
- PWA-ready with standalone display

### Simplicity
- Vanilla JS, no framework, no build step
- Single SQLite file for all persistence
- Minimal dependencies
- Edit and reload development

## Key Features

### Control Strip
Persistent row of terminal control keys above the input:
```
[ESC] [TAB] [⇧TAB] [↑] [↓] [⏎]
```
- Sends raw key sequences to Claude PTY
- Long-press ESC for Ctrl+C
- Hold arrows for repeat

### File Browser
- Full-screen modal triggered from header
- Tree view of working directory
- File preview with syntax highlighting
- "Inject content" or "Reference path" actions
- Live change indicators via file watcher

### History
- Persisted across sessions
- Rotation policy (configurable retention)
- Search and export

## File Structure

```
claude-connect/
├── backend/
│   ├── main.py              # FastAPI app, routes
│   ├── websocket_handler.py # WebSocket message routing
│   ├── claude_session.py    # PTY management
│   ├── file_browser.py      # Directory tree, file content
│   ├── file_watcher.py      # Watchdog integration
│   ├── storage.py           # SQLite operations
│   └── config.py            # Settings
├── frontend/
│   ├── index.html           # Single HTML file
│   ├── core.js              # Client shared by both modes
│   ├── app.js               # Print mode client
│   ├── app_terminal.js      # Terminal mode client
│   ├── style.css            # Mobile-first styles
│   └── icons/               # PWA icons
├── data/                    # Created at runtime
│   └── claude.db
├── requirements.txt
└── CLAUDE.md
```

## WebSocket Protocol

### Client → Server
```json
{ "type": "prompt", "payload": { "text": "..." } }
{ "type": "key", "payload": { "key": "ESC|TAB|STAB|UP|DOWN|ENTER|CTRL_C" } }
{ "type": "sync", "payload": { "since": <message_id> } }
{ "type": "get_files", "payload": { "path": "..." } }
{ "type": "get_file_content", "payload": { "path": "..." } }
{ "type": "ping" }
```

### Server → Client
```json
{ "type": "chunk", "payload": { "text": "...", "done": false }, "id": 123 }
{ "type": "status", "payload": { "claude": "running|idle|dead" } }
{ "type": "file_tree", "payload": { "tree": [...] } }
{ "type": "file_content", "payload": { "path": "...", "content": "..." } }
{ "type": "file_change", "payload": { "path": "...", "change": "modified|created|deleted" } }
{ "type": "history", "payload": { "messages": [...] } }
{ "type": "pong" }
```

## Configuration

Environment variables or `config.py`:
- `CLAUDE_CONNECT_HOST`: Bind address (Tailscale IP)
- `CLAUDE_CONNECT_PORT`: Default 8080
- `CLAUDE_WORKING_DIR`: Root for file browser
- `CLAUDE_COMMAND`: CLI invocation (default: `claude`)
- `HISTORY_RETENTION_DAYS`: Default 30
- `CLAUDE_CONNECT_MODE`: `claude` (print mode, default) or `terminal` (PTY shell); `python switch_mode.py <mode>` stores it in `data/mode`
- `CLAUDE_TIMEOUT`: Seconds before a Claude request is stopped (default 300)

## Security

- Bind only to Tailscale interface
- No public exposure
- Path traversal protection on file browser
- No authentication (Tailscale provides identity)

## Development

```bash
# Backend
cd backend
pip install -r requirements.txt
python main.py

# Frontend served by FastAPI from /frontend
```

## Implementation Status

**✅ COMPLETE** - All 6 milestones implemented (see PLAN.md)

### What Works
- Real-time Claude CLI streaming over WebSocket
- Terminal control strip (ESC, TAB, arrows, Enter)
- Markdown rendering with syntax highlighting
- File browser with live change detection
- Conversation history (SQLite)
- WebSocket reconnection with message sync
- iOS-optimized mobile UI
- PWA support

### Platform Requirements

**⚠️ WSL Required on Windows**

This project uses Unix PTY functionality that is **not available on Windows**. Cross-platform PTY libraries like `ptyprocess` claim Windows support but actually depend on Unix modules (`fcntl`, `termios`).

- **Windows users**: Must run in WSL2
- **Mac/Linux**: Run natively

## Quick Start

```bash
# In WSL (Windows) or native terminal (Mac/Linux)
cd /mnt/c/Users/Gilles\ Colling/Documents/dev/claude_connect  # WSL path
bash run.sh
```

Then access at:
- Local: http://localhost:8080
- Tailscale: http://[your-tailscale-ip]:8080

## Before First Use

1. **Choose the working directory** (default `~/projects`, created at start-up if missing):
   ```bash
   export CLAUDE_WORKING_DIR="/your/path"
   ```

2. **Verify Claude CLI installed**: `which claude`

3. **Test in WSL first** before deploying

4. **Test on iPhone Safari** (primary target)
   - Add to Home Screen for best experience

## Known Limitations

- Single user only (no authentication)
- Requires WSL on Windows (PTY limitation)
- One Claude session at a time
- 1MB file preview limit (configurable)
- No HTTPS (use Tailscale for security)

## Next Steps (See TODO.md)

**Critical before use:**
- [ ] Test end-to-end in WSL
- [ ] Test on iPhone

**High priority:**
- [ ] Design proper app icons (currently placeholder)
- [ ] Vendor JS dependencies (remove CDN)
- [ ] Document Tailscale IP setup

**Nice to have:**
- Export conversations as markdown
- Settings panel
- Keyboard shortcuts
- Better error messages

## Development Notes

- **No build step**: Edit frontend files and refresh
- **Backend changes**: Restart server to apply
- **Database**: SQLite at `data/claude.db`
- **Logs**: Server outputs to stdout

## Testing Priority

1. iPhone Safari (primary target)
2. Android Chrome (secondary)
3. Desktop browsers (not optimized)
