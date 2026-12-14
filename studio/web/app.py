"""Single-worker web application with persistent per-run status."""

import json
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from studio.agent import generate, new_run
from studio.agent.options import Options
from studio.settings import DATA
from studio.simulation import simulator
from studio.web import replay as embedded_replay

app = FastAPI(title="Scenario Studio")
if embedded_replay.available():
    app.mount(
        "/novnc", StaticFiles(directory=embedded_replay.NOVNC), name="novnc"
    )
pool = ThreadPoolExecutor(max_workers=1)
worker_id = uuid4().hex
capacity = threading.BoundedSemaphore(5)


class RequestBody(BaseModel):
    """Validated request body for a new scenario generation run."""

    options: Options = Field(default_factory=Options)
    prompt: str = Field(min_length=1, max_length=8000)


class RefinementBody(BaseModel):
    """Validated instruction body for a scenario revision."""

    instruction: str = Field(min_length=1, max_length=4000)


def run_path(run_id: UUID):
    """Return a run directory or raise when its persisted status is absent."""
    path = DATA / "runs" / run_id.hex
    if not (path / "status.json").is_file():
        raise HTTPException(404, "Unknown run")
    return path


XML_FILES = {"scenario.xosc", "road.xodr"}


def result(run_id):
    """Build the public status view and locate available run artifacts."""
    path = run_path(run_id)
    state = json.loads((path / "status.json").read_text())
    interrupted = state.get("worker_id") not in (None, worker_id) and state[
        "stage"
    ] not in (
        "failed",
        "complete",
    )
    if interrupted:
        state["stage"] = "failed"
    complete = state["stage"] == "complete"
    legacy_recording = state["stage"] == "failed" and any(
        e.get("attempt") == state.get("attempt") and e["stage"] == "assess"
        for e in state.get("events", [])
    )
    attempt = state.get("selected_attempt", state.get("attempt"))
    directory = (
        path / str(attempt)
        if attempt and state["stage"] in ("failed", "complete")
        else None
    )
    files = sorted(
        n for n in XML_FILES if directory and (directory / n).is_file()
    )
    replayable = bool(
        directory
        and state.get("replayable", complete or legacy_recording)
        and all(
            (directory / f).is_file()
            for f in ("road.xodr", "replay.dat", "trace.osi")
        )
    )
    if replayable:
        files += ["trace.osi", "replay.dat"]
    outcome = state.get(
        "outcome",
        "matched" if complete else "review" if replayable else "failed",
    )
    grade = state.get("grade") or {}
    score = grade.get("score")
    confidence = (
        "Unrated"
        if score is None
        else "High"
        if score >= 80 and not state.get("failures")
        else "Moderate"
        if score >= 55
        else "Low"
    )
    summary = None
    if replayable:
        summary = "Schema and simulation checks passed. "
        summary += (
            "Open the recording to confirm the maneuvers."
            if outcome == "matched"
            else "Check the recording against your description."
        )
    if replayable and state.get("failures"):
        summary = "Visual review recommended. " + state["failures"][0]
    if state["stage"] == "failed" and not replayable:
        summary = (
            "Simulation did not finish. Inspect the draft XML or "
            "revise your brief."
            if files
            else "No files were generated. Check the model connection "
            "and try again."
        )
    diagnostic = state.get("diagnostic", "")
    if not replayable and diagnostic.startswith(
        "The junction planner cannot represent:"
    ):
        summary = diagnostic[:400]
    if state.get("model_unavailable"):
        summary = (
            "The simulation finished. The model was unavailable for "
            "confidence scoring."
            if replayable
            else "The model timed out or rejected the request. This run "
            "ended and released the worker."
        )
    if interrupted:
        summary = (
            "The worker restarted during this run. Review any saved files "
            "or generate again."
        )
    measured = state.get("evidence") or {}
    sections = measured.get("road_sections", [])
    actors = measured.get("observed_actors", [])
    phase = next(
        (
            e["stage"]
            for e in reversed(state.get("events", []))
            if e["stage"] in ("generate", "validate", "simulate", "assess")
        ),
        "generate",
    )
    return directory, dict(
        phase=phase,
        actors=actors,
        lanes=sections[0]["right"] if actors and sections else 0,
        id=state["id"],
        prompt=state["prompt"],
        revision=state.get("revision"),
        stage=state["stage"],
        outcome=outcome,
        confidence=confidence,
        score=score if replayable else None,
        summary=summary,
        files=files,
        options=state.get("options", {}),
        sizes={name: (directory / name).stat().st_size for name in files},
        versions=state.get("versions", {}),
        replayable=replayable,
        embedded_replay=replayable and embedded_replay.available(),
    )


def enqueue(prompt, options, *, revision=None, source=None):
    """Queue a generation run and release worker capacity on failure."""
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, "Worker queue is full")
    try:
        run = new_run(
            prompt, options=options, worker_id=worker_id, revision=revision
        )
        if source is not None:
            for name in sorted(XML_FILES):
                shutil.copyfile(source / name, run / ("base-" + name))
        pool.submit(generate, run).add_done_callback(
            lambda future: capacity.release()
        )
        return {"id": run.name}
    except Exception:
        capacity.release()
        raise


@app.post("/api/runs", status_code=202)
def submit(body: RequestBody):
    """Create a new generation run from a browser request."""
    if not body.prompt.strip():
        raise HTTPException(422, "Empty prompt")
    return enqueue(body.prompt, body.options)


@app.post("/api/runs/{run_id}/refinements", status_code=202)
def refine(run_id: UUID, body: RefinementBody):
    """Queue a revision of a completed run's XML pair."""
    instruction = body.instruction.strip()
    if not instruction:
        raise HTTPException(422, "Empty refinement")
    directory, view = result(run_id)
    if not XML_FILES.issubset(view["files"]):
        raise HTTPException(409, "Both XML files are required")
    return enqueue(
        view["prompt"],
        Options.model_validate(view["options"]),
        revision={"parent_id": run_id.hex, "instruction": instruction},
        source=directory,
    )


@app.get("/api/runs/{run_id}/model-messages")
def model_messages(run_id: UUID):
    """Return recorded model request messages without caching."""
    state = json.loads((run_path(run_id) / "status.json").read_text())
    return JSONResponse(
        {"calls": state.get("model_calls", [])},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/runs/{run_id}")
def status(run_id: UUID):
    """Return the public status for one run."""
    return result(run_id)[1]


@app.get("/api/runs/{run_id}/evidence")
def evidence(run_id: UUID):
    """Return measured evidence and assessment failures for one run."""
    state = json.loads((run_path(run_id) / "status.json").read_text())
    return {
        "evidence": state.get("evidence"),
        "grade": state.get("grade"),
        "failures": state.get("failures", []),
    }


@app.get("/api/runs/{run_id}/files/{name}")
def artifact(run_id: UUID, name: str):
    """Download an available XML, replay, or trace artifact."""
    if name not in XML_FILES | {"replay.dat", "trace.osi"}:
        raise HTTPException(404)
    directory, view = result(run_id)
    if name not in view["files"]:
        raise HTTPException(409, "Artifact is unavailable")
    return FileResponse(
        directory / name,
        filename=name,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.post("/api/runs/{run_id}/replay")
def replay(run_id: UUID, request: Request):
    """Launch a local replay or return the configured launcher URI."""
    directory, view = result(run_id)
    if not view["replayable"]:
        raise HTTPException(409, "No runnable recording")
    if os.getenv("STUDIO_NATIVE_REPLAY") == "1":
        if request.client.host not in (
            "127.0.0.1",
            "::1",
        ) or request.headers.get("origin") not in (
            None,
            str(request.base_url).rstrip("/"),
        ):
            raise HTTPException(403)
        simulator().replay(directory)
        return {"opened": True}
    return {"uri": "scenario-studio://replay/" + run_id.hex}


@app.websocket("/api/runs/{run_id}/stream")
async def replay_stream(websocket: WebSocket, run_id: UUID):
    """Serve an embedded replay only to same-origin clients."""
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if origin not in {f"http://{host}", f"https://{host}"}:
        await websocket.close(code=1008)
        return
    try:
        directory, view = result(run_id)
    except HTTPException:
        await websocket.close(code=1008)
        return
    if not view["embedded_replay"]:
        await websocket.close(code=1013)
        return
    await embedded_replay.stream(websocket, directory)


@app.get("/", include_in_schema=False)
def workspace():
    """Serve the browser workspace page."""
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/{asset}", include_in_schema=False)
def static_asset(asset: str):
    """Serve a whitelisted static workspace asset."""
    if asset not in {"studio.css", "studio.js"}:
        raise HTTPException(404)
    return FileResponse(Path(__file__).with_name(asset))
