"""WebSocket message handler for Terminal Connect."""

import asyncio
import codecs
import json
import logging
from typing import Set, Dict, Any, Optional
from fastapi import WebSocket, WebSocketDisconnect

from terminal_session import terminal_session
from file_browser import file_browser
from storage import storage

logger = logging.getLogger(__name__)

# Key mappings for control strip
KEY_SEQUENCES: Dict[str, bytes] = {
    "ESC": b"\x1b",
    "TAB": b"\t",
    "STAB": b"\x1b[Z",      # Shift+Tab
    "UP": b"\x1b[A",
    "DOWN": b"\x1b[B",
    "LEFT": b"\x1b[D",
    "RIGHT": b"\x1b[C",
    "ENTER": b"\r",
    "CTRL_C": b"\x03",
    "CTRL_D": b"\x04",
    "CTRL_Z": b"\x1a",
    "DEL": b"\x7f",
}


def session_status() -> Dict[str, str]:
    """State of the terminal session."""
    return {"terminal": "running" if terminal_session.is_alive() else "stopped"}


class ConnectionManager:
    """Manages WebSocket connections and terminal output."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self._message_id = 0
        # Serialises terminal start and stop: stopping takes time, and a start
        # requested meanwhile has to wait for the old process to be gone
        self._lifecycle = asyncio.Lock()
        self._stop_task: Optional[asyncio.Task] = None
        # PTY reads cut the byte stream at arbitrary offsets, so a multi-byte
        # character can span two reads
        self._decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')

    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection."""
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"Client connected. Total: {len(self.active_connections)}")

        # Start terminal if not running
        async with self._lifecycle:
            if not terminal_session.is_alive():
                await terminal_session.start(self.on_terminal_output)
                logger.info("Terminal session started")

        # Send current status
        await self.send_personal(websocket, {
            "type": "status",
            "payload": session_status()
        })

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection."""
        self.active_connections.discard(websocket)
        logger.info(f"Client disconnected. Total: {len(self.active_connections)}")

        # Stop terminal if no more connections
        if not self.active_connections and terminal_session.is_alive():
            self._stop_task = asyncio.create_task(self._stop_if_idle())

    async def _stop_if_idle(self):
        """Stop the terminal unless a client has connected in the meantime."""
        async with self._lifecycle:
            if not self.active_connections and terminal_session.is_alive():
                await terminal_session.stop()
                logger.info("No active connections - terminal stopped")

    async def restart_terminal(self):
        """Replace the terminal process with a new one."""
        async with self._lifecycle:
            await terminal_session.stop()
            await terminal_session.start(self.on_terminal_output)

    async def send_personal(self, websocket: WebSocket, message: Dict[str, Any]):
        """Send message to a specific client."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Failed to send personal message: {e}")

    async def broadcast(self, message: Dict[str, Any]):
        """Broadcast message to all connected clients."""
        if not self.active_connections:
            return

        disconnected = set()
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.add(connection)

        # Clean up disconnected clients
        self.active_connections -= disconnected

    async def broadcast_output(self, text: str, done: bool = False):
        """Broadcast terminal output."""
        self._message_id += 1
        await self.broadcast({
            "type": "chunk",
            "payload": {"text": text, "done": done},
            "id": self._message_id
        })

    async def broadcast_file_change(self, path: str, change_type: str):
        """Broadcast a file change event."""
        await self.broadcast({
            "type": "file_change",
            "payload": {"path": path, "change": change_type}
        })

    def on_terminal_output(self, data: bytes):
        """
        Callback for terminal output.
        Called from terminal session when data is available.
        """
        try:
            # Decode bytes to string (UTF-8 with error handling)
            text = self._decoder.decode(data)
            if not text:
                return

            # Broadcast to all connected clients
            asyncio.create_task(self.broadcast_output(text, done=False))
        except Exception as e:
            logger.error(f"Error handling terminal output: {e}")


manager = ConnectionManager()


async def handle_message(websocket: WebSocket, data: str):
    """Handle incoming WebSocket message."""
    try:
        msg = json.loads(data)
        msg_type = msg.get("type")
        payload = msg.get("payload", {})

        if msg_type == "prompt":
            # Send text input to terminal (like typing + Enter)
            text = payload.get("text", "")
            if text:
                logger.info(f"Received input: {text[:50]}...")
                await terminal_session.write(text + "\n")

        elif msg_type == "input":
            # Raw text input (no newline added)
            text = payload.get("text", "")
            if text:
                await terminal_session.write(text)

        elif msg_type == "key":
            # Send special key sequence
            key = payload.get("key", "")
            if key in KEY_SEQUENCES:
                sequence = KEY_SEQUENCES[key]
                await terminal_session.write(sequence.decode('latin1'))
                logger.debug(f"Sent key: {key}")
            else:
                logger.warning(f"Unknown key: {key}")

        elif msg_type == "resize":
            # Resize terminal
            rows = payload.get("rows", 24)
            cols = payload.get("cols", 80)
            await terminal_session.resize(rows, cols)
            logger.debug(f"Terminal resized to {rows}x{cols}")

        elif msg_type == "ping":
            await manager.send_personal(websocket, {"type": "pong"})

        elif msg_type == "restart":
            # Restart terminal session
            logger.info("Restarting terminal session...")
            await manager.broadcast({
                "type": "status",
                "payload": {"terminal": "restarting"}
            })

            await manager.restart_terminal()

            await manager.broadcast({
                "type": "status",
                "payload": {"terminal": "running"}
            })

        elif msg_type == "get_files":
            # Get file tree
            path = payload.get("path", "")
            depth = payload.get("depth", 3)
            tree = file_browser.get_tree(path, depth)
            if tree:
                await manager.send_personal(websocket, {
                    "type": "file_tree",
                    "payload": {"tree": tree.to_dict()}
                })
            else:
                await manager.send_personal(websocket, {
                    "type": "file_tree",
                    "payload": {"error": "Path not found", "tree": None}
                })

        elif msg_type == "get_file_content":
            # Get file content
            path = payload.get("path", "")
            result = file_browser.get_content(path)
            await manager.send_personal(websocket, {
                "type": "file_content",
                "payload": result
            })

        elif msg_type == "search_files":
            # Search for files
            query = payload.get("query", "")
            path = payload.get("path", "")
            results = file_browser.search(query, path)
            await manager.send_personal(websocket, {
                "type": "search_results",
                "payload": {"results": results, "query": query}
            })

        else:
            logger.warning(f"Unknown message type: {msg_type}")

    except json.JSONDecodeError:
        logger.error(f"Invalid JSON received: {data[:100]}")
    except Exception as e:
        logger.error(f"Error handling message: {e}")


async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint handler."""
    await manager.connect(websocket)

    try:
        while True:
            data = await websocket.receive_text()
            await handle_message(websocket, data)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)
