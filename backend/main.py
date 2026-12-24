"""FastAPI server for Claude Connect."""

import asyncio
import importlib
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn

from config import config
from modes import get_mode
from file_watcher import file_watcher
from storage import storage

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Frontend directory
frontend_dir = Path(__file__).parent.parent / "frontend"


def create_app(mode_name: Optional[str] = None) -> FastAPI:
    """Build the server for one mode (default: the configured mode)."""
    mode_name = config.mode if mode_name is None else mode_name
    mode = get_mode(mode_name)
    # Imported by name so that only the selected mode's dependencies load;
    # the terminal handler needs Unix PTY modules
    handler = importlib.import_module(mode.handler_module)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Manage application lifecycle."""
        # Startup
        logger.info(f"Starting Claude Connect ({mode_name} mode)...")
        logger.info(f"Working directory: {config.working_dir}")

        # Ensure data directory exists
        config.db_path.parent.mkdir(parents=True, exist_ok=True)

        # The file watcher and the sessions need the working directory
        if not config.working_dir.exists():
            logger.info(f"Creating working directory: {config.working_dir}")
            config.working_dir.mkdir(parents=True, exist_ok=True)

        # Connect to database
        await storage.connect()
        logger.info("Database connected")

        # Start a database session
        await storage.start_session()

        # Start file watcher
        loop = asyncio.get_event_loop()

        def on_file_change(path: str, change_type: str, abs_path: str):
            """Handle file change event from watcher."""
            # Schedule coroutine from sync thread safely
            asyncio.run_coroutine_threadsafe(
                handler.manager.broadcast_file_change(path, change_type),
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

    @app.websocket("/ws")
    async def websocket_route(websocket: WebSocket):
        """WebSocket endpoint for the mode's session."""
        await handler.websocket_endpoint(websocket)

    @app.get("/health")
    async def health():
        """Health check endpoint."""
        return {"status": "ok", "mode": mode_name, **handler.session_status()}

    @app.get("/")
    async def index():
        """Serve the main HTML page."""
        return FileResponse(frontend_dir / "index.html")

    @app.get("/client.js")
    async def client_script():
        """Serve the frontend script of the mode."""
        return FileResponse(
            frontend_dir / mode.client_script,
            media_type="text/javascript"
        )

    # Mount static files (CSS, JS)
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    return app


app = create_app()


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
