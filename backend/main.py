"""FastAPI server for Claude Connect."""

import asyncio
import logging
import signal
import sys
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn

from config import config
from claude_session import claude_session
from websocket_handler import websocket_endpoint, manager
from file_watcher import file_watcher
from storage import storage

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    # Startup
    logger.info("Starting Claude Connect...")
    logger.info(f"Working directory: {config.working_dir}")

    # Ensure data directory exists
    config.db_path.parent.mkdir(parents=True, exist_ok=True)

    # Connect to database
    await storage.connect()
    logger.info("Database connected")

    # Start a database session
    await storage.start_session()
    logger.info("Claude Code ready (print mode)")

    # Start file watcher
    loop = asyncio.get_event_loop()

    def on_file_change(path: str, change_type: str, abs_path: str):
        """Handle file change event from watcher."""
        # Schedule coroutine from sync thread safely
        asyncio.run_coroutine_threadsafe(
            manager.broadcast_file_change(path, change_type),
            loop
        )

    file_watcher.start(on_file_change)
    logger.info("File watcher started")

    yield

    # Shutdown
    logger.info("Shutting down...")
    file_watcher.stop()
    await storage.end_session()
    await storage.close()
    logger.info("Claude Connect stopped")


app = FastAPI(
    title="Claude Connect",
    description="Mobile-first web UI for Claude CLI",
    lifespan=lifespan
)

# Frontend directory
frontend_dir = Path(__file__).parent.parent / "frontend"


@app.websocket("/ws")
async def websocket_route(websocket: WebSocket):
    """WebSocket endpoint for Claude communication."""
    await websocket_endpoint(websocket)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "ok",
        "claude": "ready"  # Always ready in print mode
    }


@app.get("/")
async def index():
    """Serve the main HTML page."""
    return FileResponse(frontend_dir / "index.html")


# Mount static files (CSS, JS)
app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


def main():
    """Run the server."""
    logger.info(f"Server starting on {config.host}:{config.port}")

    uvicorn.run(
        "main:app",
        host=config.host,
        port=config.port,
        reload=False,
        ws_ping_interval=config.ws_ping_interval,
        ws_ping_timeout=config.ws_ping_timeout,
    )


if __name__ == "__main__":
    main()
