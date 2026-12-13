# Web workspace

FastAPI serves the responsive application and API from the same origin. POST /api/runs with prompt and threshold, poll GET /api/runs/{id}, then download accepted artifacts under /files/{name}. Each attempt reports real stage transitions. The URL fragment reopens a run after refresh. A single worker handles generation, with a bounded queue. Status and artifacts persist on disk.

Use STUDIO_NATIVE_REPLAY=1 only for a loopback server on a graphical desktop. The default POST /api/runs/{id}/replay returns a scenario-studio URI for the registered launcher. A deployment needs a persistent writable volume, one application process and external access control for shared use. Run IDs serve as capability URLs. Active work interrupted by process termination needs to be resubmitted.
