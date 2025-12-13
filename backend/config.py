"""Configuration for Claude Connect."""

import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Config:
    # Server binding
    host: str = field(default_factory=lambda: os.getenv("CLAUDE_CONNECT_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(os.getenv("CLAUDE_CONNECT_PORT", "8080")))

    # Claude CLI (legacy - for Claude-specific mode)
    claude_command: str = field(default_factory=lambda: os.getenv("CLAUDE_COMMAND", "claude"))

    # Terminal command (for general terminal mode)
    terminal_command: str = field(default_factory=lambda: os.getenv("TERMINAL_COMMAND", "/bin/bash"))

    # Working directory for file browser
    working_dir: Path = field(default_factory=lambda: Path(
        os.getenv("CLAUDE_WORKING_DIR", Path.home() / "projects")
    ))

    # Database
    db_path: Path = field(default_factory=lambda: Path(
        os.getenv("CLAUDE_DB_PATH", Path(__file__).parent.parent / "data" / "claude.db")
    ))

    # History
    history_retention_days: int = field(default_factory=lambda: int(
        os.getenv("HISTORY_RETENTION_DAYS", "30")
    ))

    # File browser
    ignored_patterns: list = field(default_factory=lambda: [
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".env",
        "*.pyc",
        ".DS_Store",
        "Thumbs.db",
    ])

    max_file_size: int = 1024 * 1024  # 1MB max for file preview

    # WebSocket
    ws_ping_interval: int = 30  # seconds
    ws_ping_timeout: int = 10  # seconds

    # Claude Code timeout (print mode)
    claude_timeout: int = 300  # Max seconds per request


config = Config()
