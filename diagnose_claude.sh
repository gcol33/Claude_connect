#!/bin/bash
# Diagnostic script to test Claude CLI directly

echo "========================================="
echo "Claude CLI Diagnostic"
echo "========================================="
echo

# Test 1: Check Claude is installed
echo "[1/4] Checking Claude CLI installation..."
if command -v claude &> /dev/null; then
    echo "✓ Claude CLI found at: $(which claude)"
else
    echo "✗ Claude CLI not found in PATH"
    exit 1
fi
echo

# Test 2: Check Claude version/help
echo "[2/4] Testing Claude CLI help..."
timeout 3 claude --help > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✓ Claude --help works"
else
    echo "✗ Claude --help timed out or failed"
fi
echo

# Test 3: List MCP servers
echo "[3/4] Checking MCP servers..."
claude mcp list
echo

# Test 4: Interactive test
echo "[4/4] Testing interactive Claude (will timeout after 10s)..."
echo "Sending 'hello' to Claude..."
echo "hello" | timeout 10 claude 2>&1 | head -50 || echo "✗ Claude timed out or failed"
echo

echo "========================================="
echo "Diagnostic complete"
echo "========================================="
