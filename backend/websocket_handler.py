"""WebSocket message handler for Claude Connect."""

import asyncio
import json
import logging
from typing import Set, Dict, Any
from fastapi import WebSocket, WebSocketDisconnect

from claude_session import claude_session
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


class ConnectionManager:
    """Manages WebSocket connections."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection."""
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"Client connected. Total: {len(self.active_connections)}")

        # Send current status
        await self.send_personal(websocket, {
            "type": "status",
            "payload": {
                "claude": "ready"  # Always ready in print mode
            }
        })

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection."""
        self.active_connections.discard(websocket)
        logger.info(f"Client disconnected. Total: {len(self.active_connections)}")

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

    async def broadcast_chunk(self, text: str, msg_id: int, done: bool = False):
        """Broadcast a Claude output chunk."""
        await self.broadcast({
            "type": "chunk",
            "payload": {"text": text, "done": done},
            "id": msg_id
        })
        # Log to database
        await storage.log_message("chunk", "out", text, message_id=msg_id)

    async def broadcast_file_change(self, path: str, change_type: str):
        """Broadcast a file change event."""
        await self.broadcast({
            "type": "file_change",
            "payload": {"path": path, "change": change_type}
        })


manager = ConnectionManager()


async def handle_message(websocket: WebSocket, data: str):
    """Handle incoming WebSocket message."""
    try:
        msg = json.loads(data)
        msg_type = msg.get("type")
        payload = msg.get("payload", {})

        if msg_type == "prompt":
            # Send text prompt to Claude and stream response
            text = payload.get("text", "")
            if text:
                logger.info(f"Received prompt: {text[:50]}...")

                # Stream response chunks and status messages to WebSocket
                try:
                    last_msg_id = 0
                    async for message in claude_session.send_prompt(text):
                        msg_id = message.get("id", 0)
                        last_msg_id = msg_id

                        if message.get("type") == "status":
                            # Status message - show as terminal log
                            await manager.broadcast({
                                "type": "status_log",
                                "payload": {"text": message.get("text", "")},
                                "id": msg_id
                            })
                        elif message.get("type") == "text":
                            # Text chunk - show as Claude response
                            await manager.broadcast({
                                "type": "chunk",
                                "payload": {"text": message.get("text", ""), "done": False},
                                "id": msg_id
                            })

                    # Send completion marker
                    await manager.broadcast({
                        "type": "chunk",
                        "payload": {"text": "", "done": True},
                        "id": last_msg_id + 1
                    })
                except Exception as e:
                    logger.error(f"Error streaming prompt response: {e}")
                    await manager.broadcast({
                        "type": "error",
                        "payload": {"message": str(e)}
                    })

        elif msg_type == "key":
            # Key sequences no longer supported in print mode
            # Could send as text commands to Claude if needed
            key = payload.get("key", "")
            logger.debug(f"Key pressed: {key} (ignored in print mode)")

        elif msg_type == "sync":
            # Sync no longer needed without buffered output
            # Client just connects and waits for new messages
            since_id = payload.get("since", 0)
            logger.debug(f"Sync requested since ID {since_id} (no-op in print mode)")

        elif msg_type == "ping":
            await manager.send_personal(websocket, {"type": "pong"})

        elif msg_type == "get_history":
            # Get conversation history
            session_id = payload.get("session_id")
            limit = payload.get("limit", 100)
            offset = payload.get("offset", 0)
            messages = await storage.get_history(session_id, limit, offset)
            await manager.send_personal(websocket, {
                "type": "history",
                "payload": {"messages": messages}
            })

        elif msg_type == "get_sessions":
            # Get session list
            limit = payload.get("limit", 50)
            offset = payload.get("offset", 0)
            sessions = await storage.get_sessions(limit, offset)
            await manager.send_personal(websocket, {
                "type": "sessions",
                "payload": {"sessions": sessions}
            })

        elif msg_type == "search_history":
            # Search message history
            query = payload.get("query", "")
            if query:
                results = await storage.search_messages(query)
                await manager.send_personal(websocket, {
                    "type": "search_results",
                    "payload": {"results": results, "query": query}
                })

        elif msg_type == "restart":
            # Restart Claude session
            logger.info("Restarting Claude session...")
            await manager.broadcast({
                "type": "status",
                "payload": {"claude": "restarting"}
            })
            if claude_session.restart():
                await manager.broadcast({
                    "type": "status",
                    "payload": {"claude": "running"}
                })
                # Restart output reader
                asyncio.create_task(manager.start_output_reader())
            else:
                await manager.broadcast({
                    "type": "status",
                    "payload": {"claude": "dead"}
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
