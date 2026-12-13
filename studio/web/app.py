"""Single-worker web application with persistent per-run status."""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio.agent import generate, new_run
from studio.settings import DATA
from studio.simulation import simulator

app = FastAPI(title="Scenario Studio")
pool = ThreadPoolExecutor(max_workers=1)
capacity = threading.BoundedSemaphore(5)


class RequestBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    threshold: int = Field(default=80, ge=0, le=99)


def run_path(run_id: UUID):
    path = DATA / "runs" / run_id.hex
    if not (path / "status.json").is_file():
        raise HTTPException(404, "Unknown run")
    return path


def ready(run_id):
    path = run_path(run_id)
    status = json.loads((path / "status.json").read_text())
    if status["stage"] != "complete":
        raise HTTPException(409, "Run has not passed validation")
    return path / str(status["attempt"])


@app.post("/api/runs", status_code=202)
def submit(body: RequestBody):
    if not body.prompt.strip():
        raise HTTPException(422, "Empty prompt")
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Worker queue is full")
    try:
        run = new_run(body.prompt, body.threshold)
        pool.submit(generate, run).add_done_callback(lambda future: capacity.release())
        return {"id": run.name}
    except Exception:
        capacity.release()
        raise


@app.get("/api/runs/{run_id}")
def status(run_id: UUID):
    return json.loads((run_path(run_id) / "status.json").read_text())


@app.get("/api/runs/{run_id}/files/{name}")
def artifact(run_id: UUID, name: str):
    if name not in {"scenario.xosc", "road.xodr", "replay.dat", "trace.osi"}:
        raise HTTPException(404)
    return FileResponse(ready(run_id) / name, filename=name)


@app.post("/api/runs/{run_id}/replay")
def replay(run_id: UUID, request: Request):
    directory = ready(run_id)
    if os.getenv("STUDIO_NATIVE_REPLAY") == "1":
        if request.client.host not in ("127.0.0.1", "::1") or request.headers.get("origin") not in (
            None,
            str(request.base_url).rstrip("/"),
        ):
            raise HTTPException(403)
        simulator().replay(directory)
        return {"opened": True}
    return {"uri": "scenario-studio://replay/" + run_id.hex}


@app.get("/", include_in_schema=False)
def workspace():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/{asset}", include_in_schema=False)
def static_asset(asset: str):
    if asset not in {"studio.css", "studio.js"}:
        raise HTTPException(404)
    return FileResponse(Path(__file__).with_name(asset))
