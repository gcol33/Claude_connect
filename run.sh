#!/bin/bash
# Run Claude Connect server

set -e  # Exit on error

# Get absolute path to project root
PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_ROOT"

echo "Claude Connect - Starting server..."
echo "Project root: $PROJECT_ROOT"
echo

# Check if virtual environment exists
if [ ! -d "venv_wsl" ]; then
    echo "Creating virtual environment (venv_wsl)..."
    python3 -m venv venv_wsl
    echo "✓ Virtual environment created"
    echo
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv_wsl/bin/activate

# Install/upgrade dependencies
echo "Installing dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo "✓ Dependencies installed"
echo

# Create working directory if it doesn't exist
WORKING_DIR="${CLAUDE_WORKING_DIR:-$HOME/projects}"
if [ ! -d "$WORKING_DIR" ]; then
    echo "Creating working directory: $WORKING_DIR"
    mkdir -p "$WORKING_DIR"
fi

# Pre-approve MCP servers to avoid interactive prompts
echo "Configuring Claude CLI..."
export CLAUDE_AUTO_APPROVE_MCP=1

# Test Claude CLI works
if ! command -v claude &> /dev/null; then
    echo "⚠ Warning: 'claude' command not found in PATH"
    echo "Please ensure Claude CLI is installed and accessible"
fi

# Run server
echo
echo "Starting FastAPI server..."
echo "Access at: http://localhost:8080"
echo "Press Ctrl+C to stop"
echo
cd backend
python main.py
