# Web workspace

FastAPI serves the responsive application and API from the same origin. POST /api/runs with prompt and optional options (version, weather, mode), poll GET /api/runs/{id}, then preview or download available artifacts under /files/{name}. Each attempt reports real stage transitions. The URL fragment reopens a run after refresh. A single worker handles generation, with a bounded queue. Status and artifacts persist on disk.

Use STUDIO_NATIVE_REPLAY=1 only for a loopback server on a graphical desktop. The default POST /api/runs/{id}/replay returns a scenario-studio URI for the registered launcher. A deployment needs a persistent writable volume, one application process and external access control for shared use. Run IDs serve as capability URLs. Active work interrupted by process termination needs to be resubmitted.

The status endpoint returns a summary, confidence band and available filenames. GET /api/runs/{id}/evidence returns measurements and the model assessment. The simulation panel shows measured starting positions in lane order and speed changes for composed runs. Open in esmini launches the recorded replay on the desktop. Draft XML stays available as inert text when validation fails. A worker restart interrupts unfinished jobs.
