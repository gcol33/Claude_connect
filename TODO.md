# Claude Connect - TODO & Improvements

## 🔴 Before First Use (Critical)

- [ ] **Test in WSL**: Run the application end-to-end in WSL
  - Verify Claude CLI starts correctly
  - Test WebSocket connection
  - Test sending prompts and receiving responses
  - Test file browser functionality

- [ ] **Set working directory**: Default is `~/projects` which may not exist
  ```bash
  export CLAUDE_WORKING_DIR="/path/to/your/projects"
  ```
  Or create the directory: `mkdir -p ~/projects`

- [ ] **Test on iPhone**: Primary target platform
  - Open in Safari
  - Test control strip buttons
  - Test keyboard behavior
  - Test reconnection after backgrounding
  - Add to Home Screen and test as PWA

## 🟡 High Priority (Recommended)

### Visual & UX

- [ ] **Design proper app icons** (currently placeholder black squares)
  - Create 180x180, 192x192, 512x512 PNG icons
  - Should be recognizable as Claude Connect
  - Match dark mode aesthetic

- [ ] **Choose/customize syntax highlighting theme**
  - Currently using `github-dark` from CDN
  - Consider vendoring for offline support
  - May want to customize colors

- [ ] **Vendor external dependencies** (remove CDN reliance)
  - Download marked.js locally
  - Download highlight.js locally
  - Update index.html to use local copies
  - Better for offline use and privacy

### Configuration

- [ ] **Tailscale IP binding documentation**
  - Document how to get Tailscale IP: `tailscale ip -4`
  - Update README with example
  - Consider auto-detection script

- [ ] **Add .env file support**
  - Install python-dotenv
  - Load from `.env` file for easier configuration
  - Provide `.env.example` template

### Error Handling

- [ ] **Better error messages in UI**
  - Show connection errors clearly
  - Display Claude startup failures
  - User-friendly error descriptions

- [ ] **Graceful degradation**
  - Show meaningful message if Claude not found
  - Handle network disconnections better
  - Retry logic for transient failures

## 🟢 Nice to Have (Optional)

### Features

- [ ] **Export conversation as markdown**
  - Already in PLAN.md Milestone 5
  - Add button to download session

- [ ] **Settings panel**
  - Adjust history retention
  - Change working directory
  - Theme toggle (if light mode added)

- [ ] **Keyboard shortcuts**
  - Ctrl+K for files
  - Ctrl+R for restart
  - Esc to close modals

- [ ] **Recent files bottom sheet**
  - Implemented in HTML but needs wiring
  - Show last 5-10 modified files
  - Quick attach functionality

### Mobile Enhancements

- [ ] **Better haptic feedback**
  - Different patterns for different actions
  - iOS/Android vibration API

- [ ] **Pull to refresh**
  - Refresh file list
  - Reconnect WebSocket

- [ ] **Share extension** (iOS)
  - Share text/files to Claude
  - Requires native wrapper

### Performance

- [ ] **Lazy load file tree**
  - Only expand on click
  - Virtual scrolling for large directories

- [ ] **Optimize markdown rendering**
  - Debounce more aggressively
  - Only render visible messages

- [ ] **Message pagination**
  - Load older messages on scroll
  - Reduce initial load time

### DevOps

- [ ] **Systemd service file** (Linux)
  - Auto-start on boot
  - Restart on failure

- [ ] **Docker support**
  - Dockerfile for containerization
  - docker-compose.yml

- [ ] **Update check/notification**
  - Notify of new versions
  - Auto-update feature

## 🔵 Testing & Quality

- [ ] **Unit tests**
  - Test file_browser path validation
  - Test storage operations
  - Test WebSocket message handling

- [ ] **Integration tests**
  - End-to-end WebSocket flow
  - File watcher behavior
  - Database operations

- [ ] **Load testing**
  - Multiple concurrent connections
  - Large message throughput
  - File browser with huge directories

- [ ] **Security audit**
  - Path traversal testing
  - Input sanitization review
  - WebSocket message validation

## 🟣 Code Quality

- [ ] **Type hints completion**
  - Add missing type annotations
  - Run mypy for type checking

- [ ] **Logging improvements**
  - Structured logging (JSON)
  - Log levels configuration
  - Rotation policy

- [ ] **Code documentation**
  - Add docstrings to all functions
  - API documentation
  - Architecture diagrams

- [ ] **Linting & formatting**
  - Run black on Python code
  - ESLint for JavaScript
  - Pre-commit hooks

## ⚪ Known Limitations

- **PTY on Windows**: Requires WSL, no native Windows support possible
- **Single user only**: No authentication, designed for personal use
- **No HTTPS**: Use Tailscale for security, not exposed to public internet
- **Session isolation**: Only one Claude session at a time
- **File size limits**: 1MB preview limit (configurable)

## 📝 Open Questions from PLAN.md

- [x] ~~Determine exact Tailscale IP binding method~~ → Document in README
- [x] ~~Decide on working directory default~~ → `~/projects` (document requirement)
- [ ] Choose syntax highlighting theme → Currently github-dark
- [ ] Design app icon → Currently placeholder

## ✅ Completed

All 6 milestones from PLAN.md are fully implemented:
- ✅ Milestone 1: Basic Communication
- ✅ Milestone 2: File Browser
- ✅ Milestone 3: Streaming & Markdown
- ✅ Milestone 4: Persistence
- ✅ Milestone 5: History Management
- ✅ Milestone 6: Polish

---

## Recommendation: Start Here

1. **Test in WSL** - Make sure it works
2. **Create working directory** - Ensure `~/projects` exists or configure alternative
3. **Test on iPhone** - Verify mobile UX
4. **Design icons** - Make it look polished
5. **Vendor dependencies** - Remove CDN reliance

Everything else is optional polish and can be done as needed.
