# Implementation Plan: Claude Connect

## Milestone 1: Basic Communication

**Goal**: Send prompt from phone, see response in browser

### 1.1 Project Setup
- [ ] Create directory structure
- [ ] Initialize `requirements.txt` with dependencies:
  - fastapi
  - uvicorn[standard]
  - websockets
  - ptyprocess
  - watchdog
  - aiosqlite
- [ ] Create `config.py` with settings class

### 1.2 PTY Session Manager
- [ ] Create `claude_session.py`
- [ ] Implement `ClaudeSession` class:
  - `start()`: Spawn Claude CLI via PTY
  - `write(data)`: Send bytes to stdin
  - `read()`: Async generator yielding stdout chunks
  - `is_alive()`: Check process status
  - `restart()`: Kill and respawn
- [ ] Handle ANSI escape sequences (pass through for now)
- [ ] Buffer partial output between reads

### 1.3 WebSocket Handler
- [ ] Create `websocket_handler.py`
- [ ] Implement message routing by type
- [ ] Handle `prompt` messages → write to PTY
- [ ] Handle `key` messages → write raw bytes to PTY
- [ ] Stream PTY output → send `chunk` messages
- [ ] Implement `ping`/`pong` for keepalive

### 1.4 FastAPI Server
- [ ] Create `main.py`
- [ ] WebSocket endpoint at `/ws`
- [ ] Static file serving for frontend at `/`
- [ ] Bind to Tailscale interface only
- [ ] Graceful shutdown (cleanup PTY)

### 1.5 Minimal Frontend
- [ ] Create `index.html` with viewport meta tags
- [ ] Basic CSS with dvh, safe areas
- [ ] WebSocket connection with auto-reconnect
- [ ] Input bar with send button
- [ ] Output area showing raw chunks
- [ ] Control strip with ESC, TAB, ⇧TAB, ↑, ↓, ⏎

### 1.6 Test on iPhone
- [ ] Verify WebSocket connects over Tailscale
- [ ] Verify keyboard doesn't break layout
- [ ] Verify control strip buttons work
- [ ] Verify reconnect on backgrounding app

---

## Milestone 2: File Browser

**Goal**: Browse files, preview, inject or reference

### 2.1 File Browser Backend
- [ ] Create `file_browser.py`
- [ ] `get_tree(path)`: Return directory structure as JSON
- [ ] `get_content(path)`: Return file content
- [ ] Path validation (prevent traversal outside working dir)
- [ ] Filter hidden files, node_modules, .git, etc.

### 2.2 File Watcher
- [ ] Create `file_watcher.py`
- [ ] Use watchdog to monitor working directory
- [ ] Track recently modified files (last 5 minutes)
- [ ] Broadcast changes via WebSocket

### 2.3 WebSocket File Messages
- [ ] Handle `get_files` → respond with `file_tree`
- [ ] Handle `get_file_content` → respond with `file_content`
- [ ] Broadcast `file_change` events

### 2.4 File Browser UI
- [ ] Full-screen modal overlay
- [ ] Collapsible tree view
- [ ] File preview pane (scrollable)
- [ ] Change indicator (● dot) on modified files
- [ ] "Paste Content" button → inject into input
- [ ] "Reference Path" button → insert path into input
- [ ] Search/filter files

### 2.5 Quick Attach
- [ ] [📎] button shows recent files bottom sheet
- [ ] Tap file to insert reference

---

## Milestone 3: Streaming & Markdown

**Goal**: Smooth streaming, readable output

### 3.1 Improved Streaming
- [ ] Buffer chunks intelligently (word boundaries)
- [ ] Detect Claude "thinking" vs output
- [ ] Show typing indicator during response

### 3.2 Markdown Rendering
- [ ] Integrate marked.js (vendored, no CDN)
- [ ] Configure for GFM (tables, task lists)
- [ ] Render incrementally as chunks arrive

### 3.3 Syntax Highlighting
- [ ] Integrate highlight.js (vendored)
- [ ] Auto-detect language
- [ ] Horizontal scroll for code blocks

### 3.4 Message UI
- [ ] Distinguish user vs Claude messages
- [ ] Timestamps
- [ ] Copy button on code blocks
- [ ] Copy full response button

---

## Milestone 4: Persistence

**Goal**: History survives restarts, reconnects work

### 4.1 SQLite Storage
- [ ] Create `storage.py`
- [ ] Schema: sessions, messages tables
- [ ] Async operations with aiosqlite
- [ ] Log all messages with timestamps

### 4.2 Session Management
- [ ] Create session on Claude start
- [ ] End session on Claude exit/restart
- [ ] Track session metadata

### 4.3 History API
- [ ] WebSocket: `get_history` → paginated messages
- [ ] Include session boundaries

### 4.4 Reconnection Logic
- [ ] Server buffers recent messages in memory
- [ ] Client sends `sync` with last message ID
- [ ] Server replays missed messages

### 4.5 History UI
- [ ] Bottom sheet or screen showing history
- [ ] Grouped by session
- [ ] "Load more" pagination
- [ ] Search within history

---

## Milestone 5: History Management

**Goal**: History doesn't grow forever

### 5.1 Retention Policy
- [ ] Config: `HISTORY_RETENTION_DAYS`
- [ ] Cleanup job on server startup
- [ ] Delete messages older than retention

### 5.2 Export
- [ ] Export session as markdown
- [ ] Download via browser

### 5.3 Manual Cleanup
- [ ] "Clear history" option in settings
- [ ] Confirmation before delete

---

## Milestone 6: Polish

**Goal**: Daily-driver quality

### 6.1 Status Indicators
- [ ] Connection status (connected/reconnecting/offline)
- [ ] Claude status (running/idle/dead)
- [ ] Visual feedback on control strip taps

### 6.2 Error Handling
- [ ] Display errors gracefully
- [ ] Retry mechanisms
- [ ] "Restart Claude" button

### 6.3 Settings Screen
- [ ] Working directory path
- [ ] History retention
- [ ] Theme (dark/light)

### 6.4 PWA
- [ ] Manifest with icons
- [ ] Service worker (offline page)
- [ ] "Add to Home Screen" prompt

### 6.5 Dark Mode
- [ ] CSS custom properties for theming
- [ ] Respect system preference
- [ ] Manual toggle

### 6.6 Haptics
- [ ] Vibration on control strip taps (where supported)

---

## Implementation Order

```
Week 1: Milestone 1 (core communication)
        ├── 1.1 Setup
        ├── 1.2 PTY Session
        ├── 1.3 WebSocket
        ├── 1.4 Server
        ├── 1.5 Frontend
        └── 1.6 iPhone Test

Week 2: Milestone 2 (files)
        ├── 2.1-2.3 Backend
        └── 2.4-2.5 Frontend

Week 3: Milestone 3 (streaming/markdown)
        └── All tasks

Week 4: Milestone 4 (persistence)
        └── All tasks

Week 5: Milestone 5-6 (management/polish)
        └── All tasks
```

---

## Technical Decisions

### Why PTY over subprocess?
- Claude CLI expects terminal behavior
- Proper handling of escape sequences
- Correct line buffering

### Why Vanilla JS?
- No build step = faster iteration
- Small payload
- Full control over behavior
- Easier to debug on phone

### Why SQLite?
- Zero configuration
- Single file backup
- Sufficient for single-user
- aiosqlite for async

### Why Watchdog?
- Cross-platform file watching
- Well-maintained
- Simple API

### Why not use Claude's API directly?
- This wraps the CLI for local usage
- Preserves CLI features (tools, context, etc.)
- No API key management

---

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| PTY complexity on Windows/WSL | Test early, use ptyprocess abstractions |
| iOS WebSocket drops | Aggressive reconnect, visibility listeners |
| Large file handling | Lazy loading, pagination, size limits |
| ANSI escape pollution | Strip or convert to styled spans |
| Claude output parsing | Treat as opaque stream, minimal parsing |

---

## Open Items

- [ ] Determine exact Tailscale IP binding method
- [ ] Decide on working directory default
- [ ] Choose syntax highlighting theme
- [ ] Design app icon

---

## Success Criteria

Milestone 1 is complete when:
1. Can type prompt on iPhone
2. See Claude's response stream in real-time
3. Control strip keys work (ESC, arrows, etc.)
4. Survives backgrounding and reconnects
5. Works over Tailscale from outside local network
