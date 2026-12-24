"""Server modes of Claude Connect."""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class Mode:
    # Module providing websocket_endpoint, manager and session_status
    handler_module: str
    # File in the frontend directory served as /client.js
    client_script: str
    description: str


MODES: Dict[str, Mode] = {
    "claude": Mode(
        "websocket_handler", "app.js",
        "Claude print mode (cross-platform)",
    ),
    "terminal": Mode(
        "websocket_handler_terminal", "app_terminal.js",
        "PTY-based terminal with Claude rendering (Unix/WSL)",
    ),
}


def get_mode(name: str) -> Mode:
    """Return the mode registered under name."""
    try:
        return MODES[name]
    except KeyError:
        raise ValueError(
            f"Unknown mode {name!r}; expected one of: {', '.join(MODES)}"
        ) from None
