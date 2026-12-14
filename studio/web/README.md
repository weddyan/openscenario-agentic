# Web workspace

FastAPI serves the responsive application and API from the same origin. POST /api/runs with prompt and optional options (version, weather, mode), poll GET /api/runs/{id}, then preview or download available artifacts under /files/{name}. Each attempt reports real stage transitions. The URL fragment reopens a run after refresh. A single worker handles generation, with a bounded queue. Status and artifacts persist on disk.

Use STUDIO_NATIVE_REPLAY=1 only for a loopback server on a graphical desktop. The default POST /api/runs/{id}/replay returns a scenario-studio URI for the registered launcher. A deployment needs a persistent writable volume, one application process and external access control for shared use. Run IDs serve as capability URLs. Active work interrupted by process termination needs to be resubmitted.

The status endpoint returns a summary, confidence score and band and available filenames. GET /api/runs/{id}/evidence returns measurements and the model assessment. The containerized workspace streams the esmini 3D replayer in the Simulation panel. Select Play 3D replay, click the picture to focus, and press Space to pause or K to cycle the camera. Stop replay releases the active session. Open in esmini launches the recorded replay on the desktop. Draft XML stays available as inert text when validation fails. A worker restart interrupts unfinished jobs.

Open **Model messages** on a result to inspect the exact system and user message
strings sent during generation, repair and assessment. The list includes calls
that failed at the provider. Runs created before message capture can have an
empty list. Messages follow the same run access controls as the XML and can
contain the brief, corpus excerpts and generated XML.

Use **Refine scenario** to request a change to the selected pair. Each revision
gets its own run and links to the previous version. Subsequent revisions start
from the selected revision's XML. The server validates and simulates revisions
through the regular pipeline.
