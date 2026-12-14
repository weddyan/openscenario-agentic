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
| `POST /api/runs/{run_id}/refinements`       | Submit a revision based on a selected run.                         |
| `POST /api/runs/{run_id}/replay`            | Request native launcher or web replay, depending on configuration. |
| `GET /api/runs/{run_id}/stream` (WebSocket) | Stream run progress to the browser.                                |

`POST /api/runs` accepts a prompt and optional `options` for `version`, `weather`, and `mode`. The URL fragment can reopen a run after refreshing the browser. Each refinement creates a new run linked to the prior version; later revisions use the selected revision's XML as their starting point.

## Replay

For an interactive desktop replay, use `STUDIO_NATIVE_REPLAY=1` only on a loopback-bound server with a graphical desktop. The default deployment instead offers the registered `scenario-studio` desktop launcher for downloaded recordings. The containerized `web` image streams the esmini 3D replayer in the Simulation panel over a same-origin WebSocket.

The interactive container replay uses Xvfb, x11vnc, and noVNC. A reverse proxy must forward WebSocket upgrades. Each web worker permits one active replay; stopping playback or leaving the page releases the session. See the [deployment guide](../../deploy/README.md#interactive-replay-and-desktop-launcher).

## Access and data handling

The service has no built-in authentication or authorization. Run IDs are capability-like identifiers, not a substitute for access control. Put shared deployments behind authenticated HTTPS access control and avoid exposing the service directly to the public internet.

Run files, prompts, retrieved corpus excerpts, generated XML, and recorded model messages may contain sensitive project data. Protect the persistent volume and model endpoint accordingly. Model-message history can be empty for runs created before message capture was added.

For run directories, startup, and configuration, see the [top-level guide](../../README.md).
