# Web workspace

FastAPI serves the browser workspace and JSON API from one origin. The UI submits a brief, reports run progress, and presents XML, measured evidence, model assessment, and replay artifacts. The web worker invokes the same generation pipeline as the CLI.

Start the application with:

```bash
scenario-studio web --host 127.0.0.1 --port 8000
```

The default queue and run data are local to the process and persistent `STUDIO_DATA` directory. There is one generation worker with a bounded queue; an application process restart interrupts unfinished work, which must be resubmitted. Completed run artifacts remain on the configured data volume.

## API routes

| Method and route                            | Purpose                                                            |
| ------------------------------------------- | ------------------------------------------------------------------ |
| `POST /api/runs`                            | Submit a prompt and optional generation options.                   |
| `GET /api/runs/{run_id}`                    | Read run stage, summary, confidence, and available files.          |
| `GET /api/runs/{run_id}/evidence`           | Read measured evidence and model assessment.                       |
| `GET /api/runs/{run_id}/files/{name}`       | Download an available run artifact.                                |
| `GET /api/runs/{run_id}/model-messages`     | Read recorded model messages for the run.                          |
| `POST /api/runs/{run_id}/replay`            | Request native launcher or web replay, depending on configuration. |
| `GET /api/runs/{run_id}/stream` (WebSocket) | Stream interactive esmini replay.                                |

`POST /api/runs` accepts a prompt and optional `options` for `version`, `weather`, and `mode`. The URL fragment can reopen a run after refreshing the browser.

## Submit and poll a run

Start `scenario-studio web` as shown above. Run this Python example from a second shell with the virtual environment active. It deliberately asks an ambiguous question so you can test the client without a model call.

```python
import time

import httpx

with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as client:
    response = client.post(
        "/api/runs",
        json={
            "prompt": "Emergency braking",
            "options": {"version": "1.2", "weather": "auto", "mode": "auto"},
        },
    )
    response.raise_for_status()
    path = "/api/runs/" + response.json()["id"]
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        status = client.get(path).raise_for_status().json()
        if status["stage"] in {"complete", "failed", "needs_input"}:
            print(status["stage"], status["summary"])
            break
        time.sleep(1)
    else:
        raise TimeoutError(f"Check the run later at {path}")
```

Expect `needs_input` and a question about who should brake. Submit a **new** POST with the complete revised prompt and options. A client timeout stops polling locally. The server may continue processing the original run.

### Run status contract

- A successful POST returns HTTP 202 and an `id`. Supply a nonblank prompt of at most 8,000 characters. Options use the [CLI generation values](../../docs/cli.md#generate-a-scenario).
- Poll the status route until a terminal `stage` appears. During processing, stages include `queued`, `retrieve`, `generate`, `validate`, `simulate`, `assess` and `repair`. Short stages may pass between polls.
- On `complete`, inspect `outcome` for `matched` or `review`. A score may be null. Use the evidence endpoint for `evidence`, `grade` and `failures`.
- On `failed`, inspect `summary` and `files` for diagnostics and available drafts. On `needs_input`, display `summary` and invite the user to revise the brief.
- Download only names listed in `files`. Check `replayable` before invoking replay. The API selects the retained attempt, which may be earlier than the final one.

| HTTP status | Likely cause | Client action |
| --- | --- | --- |
| 404 | Unknown run or unrecognized file name | Check the run ID and file name. |
| 409 | Requested artifact or replay is unavailable | Refresh the run status and inspect `files`. |
| 422 | Invalid prompt, options or identifier format | Correct the request before submitting it again. |
| 429 | Worker queue is full | Back off before submitting another request. |

## Model messages

Expand **Model messages** to inspect the system and user messages sent during
generation, repair, and assessment. Entries are ordered by call and include
the attempt and stage even when the provider fails. Older runs can have an
empty history.

## Replay

The result page shows the OpenSCENARIO and OpenDRIVE XML. Use **Open in
esmini** to make a fresh recording from the selected XML and loop it at
real-time speed in the desktop viewer. Set
`STUDIO_NATIVE_REPLAY=1` only for a loopback-bound server with a graphical
desktop. Hosted users can register the desktop launcher. [Deployment guide](../../deploy/README.md#interactive-replay-and-desktop-launcher)

## Access and data handling

The service has no built-in authentication or authorization. Run IDs are capability-like identifiers, not a substitute for access control. Put shared deployments behind authenticated HTTPS access control and avoid exposing the service directly to the public internet.

Run files, prompts, retrieved corpus excerpts, generated XML, and recorded model messages may contain sensitive project data. Protect the persistent volume and model endpoint accordingly.

See [Installation](../../docs/install.md) for local startup and [Configuration](../../docs/configuration.md) for run storage.
