# Testing Guide

## Quick Health Check

To verify the server is working:

```bash
# In WSL (with server running)
cd "/mnt/c/Users/Gilles Colling/Documents/dev/claude_connect"
python test_server.py
```

This will test:
- Health endpoint
- Static file serving
- WebSocket connection
- Basic message flow

**On Tailscale:**
```bash
python test_server.py 100.74.57.59
```

---

## Unit Tests

Run backend unit tests:

```bash
# In WSL
cd backend
pytest test_basic.py -v
```

Tests cover:
- Configuration management
- File browser security (path traversal protection)
- File browser functionality (tree, content, search)
- Database storage (sessions, messages, search)
- ANSI escape code stripping

---

## Manual Testing Checklist

### 1. Server Startup
- [ ] Server starts without errors
- [ ] No MCP prompts appear (auto-approved)
- [ ] Health endpoint returns `{"status":"ok","claude":"running"}`
- [ ] Logs show "Uvicorn running on http://0.0.0.0:8080"

### 2. Web Interface (Desktop)
- [ ] Page loads at http://localhost:8080
- [ ] No console errors in browser DevTools
- [ ] Status dot is green (connected)
- [ ] Can type in input field
- [ ] Send button works
- [ ] Messages appear without weird ANSI characters
- [ ] Markdown renders correctly
- [ ] Code blocks have syntax highlighting
- [ ] Copy buttons work

### 3. Control Strip
- [ ] ESC button works
- [ ] TAB button works
- [ ] Arrow keys (UP/DOWN) work
- [ ] ENTER button works
- [ ] Buttons show visual feedback on click

### 4. File Browser
- [ ] Files button opens modal
- [ ] Directory tree loads
- [ ] Can navigate folders
- [ ] File preview works
- [ ] Search filters files
- [ ] "Paste Content" button works
- [ ] "Reference Path" button works
- [ ] Close button closes modal

### 5. Mobile (iPhone)
- [ ] Page loads on iPhone Safari
- [ ] Add to Home Screen works
- [ ] PWA opens in standalone mode
- [ ] Keyboard doesn't break layout
- [ ] Safe areas respected (notch/home indicator)
- [ ] Control strip is tappable
- [ ] Reconnects after backgrounding app
- [ ] Swipe gestures don't interfere

### 6. Performance
- [ ] Responses appear quickly (< 2s)
- [ ] No lag when typing
- [ ] Smooth scrolling
- [ ] WebSocket stays connected
- [ ] No memory leaks (check after 30min use)

### 7. Error Handling
- [ ] Handles server restart gracefully
- [ ] Reconnects after network drop
- [ ] Shows meaningful errors
- [ ] "Restart Claude" button works

---

## Performance Testing

### Measure Response Time

```bash
# In WSL, with server running
time curl -X POST http://localhost:8080/health
```

Should be < 100ms

### WebSocket Latency

Open browser DevTools → Network → WS tab:
- Check ping/pong roundtrip time
- Should be < 50ms locally
- Should be < 200ms over Tailscale

### Load Test (Optional)

```bash
# Install hey (HTTP load testing)
go install github.com/rakyll/hey@latest

# Run load test
hey -n 1000 -c 10 http://localhost:8080/health
```

---

## Debugging Tests

### Server Not Responding

```bash
# Check if server is running
wsl ps aux | grep "python main.py"

# Check port is listening
wsl netstat -tlnp | grep 8080

# Check logs
wsl tail -f /path/to/server/output
```

### WebSocket Issues

Browser DevTools → Console:
- Look for WebSocket errors
- Check connection status in Network tab

Server logs:
- Look for "Client connected" messages
- Check for "connection closed" errors

### Claude CLI Not Responding

```bash
# Check if Claude process is running
wsl ps aux | grep claude

# Test Claude manually
wsl claude --help

# Check for stuck interactive prompts
wsl ps aux | grep -A 5 claude
```

---

## Automated Testing Setup

### Install Test Dependencies

```bash
cd backend
pip install pytest pytest-asyncio requests websockets
```

### Run All Tests

```bash
# Unit tests
pytest test_basic.py -v

# Integration test (requires server running)
cd ..
python test_server.py
```

### Continuous Testing

```bash
# Watch mode (requires pytest-watch)
pip install pytest-watch
ptw test_basic.py
```

---

## Test Coverage (TODO)

Future improvements:
- [ ] WebSocket handler tests
- [ ] File watcher tests
- [ ] End-to-end browser automation (Playwright/Selenium)
- [ ] Load testing script
- [ ] Performance benchmarks
- [ ] iOS Safari automation (if possible)

---

## Known Issues

- **Slow first response**: Claude CLI initialization takes time
- **MCP prompts**: Should be auto-approved with current config
- **ANSI codes**: Stripped by backend, but some edge cases may remain
- **Reconnection lag**: Can take 1-2 seconds after backgrounding

---

## Success Criteria

**Passing tests mean:**
- ✅ Server is accessible
- ✅ WebSocket connection works
- ✅ Claude CLI is responding
- ✅ Basic functionality verified

**If tests fail**, check:
1. Is server running? (`wsl ps aux | grep python`)
2. Is Claude CLI installed? (`wsl which claude`)
3. Are dependencies installed? (`pip list`)
4. Check server logs for errors
