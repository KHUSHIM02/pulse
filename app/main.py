"""HTTP API: health probes, a JSON status page and Prometheus metrics."""

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import asdict

import httpx
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .checker import Checker
from .config import load_targets

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logging.getLogger("httpx").setLevel(logging.WARNING)


def create_app(config_path: str | None = None, transport: httpx.AsyncBaseTransport | None = None):
    targets = load_targets(config_path or os.getenv("PULSE_CONFIG", "targets.yaml"))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
            app.state.checker = Checker(targets, client)
            app.state.checker.start()
            yield
            await app.state.checker.stop()

    app = FastAPI(title="pulse", version=os.getenv("PULSE_VERSION", "dev"), lifespan=lifespan)

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(response: Response):
        ready = app.state.checker.ready
        response.status_code = 200 if ready else 503
        return {"ready": ready}

    @app.get("/status")
    async def status():
        results = app.state.checker.results
        return {
            "version": app.version,
            "all_up": app.state.checker.ready and all(r.up for r in results.values()),
            "targets": {name: asdict(r) for name, r in sorted(results.items())},
        }

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(app.state.checker.registry), media_type=CONTENT_TYPE_LATEST)

    return app
