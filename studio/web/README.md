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

Poll until the stage is `complete`, `failed` or `needs_input`. In the
last case, show the question in `summary` and submit a new request with
the complete revised brief. No model or simulator has run. The CLI
returns `question` in the run JSON and exits with status 2 in this case.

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
