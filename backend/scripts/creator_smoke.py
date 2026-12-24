"""Run from backend with Vite on port 5173. Isolated test database and actor."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi import FastAPI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.creator_agents import router
from app.config import settings


def main():
    with tempfile.TemporaryDirectory() as tmp:
        settings.database_path = Path(tmp) / "reviews.db"
        app = FastAPI()
        app.include_router(router)

        @app.middleware("http")
        async def test_actor(request, call_next):
            request.state.user = {"id": "demo", "role": "ADMIN"}
            return await call_next(request)

        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=18019, log_level="warning")
        )
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            subprocess.run(["node", "../scripts/creator-flow-smoke.cjs"], check=True)
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    main()
