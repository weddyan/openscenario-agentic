"""Open an accepted run from a single operator-configured server."""

import json
import re
from pathlib import Path
from tempfile import mkdtemp

import httpx

from studio.simulation import simulator

CONFIG = Path.home() / ".config/scenario-studio/launcher.json"


def launch(uri):
    """Download a recorded run from the configured origin and open esmini."""
    match = re.fullmatch(r"scenario-studio://replay/([a-f0-9]{32})/?", uri)
    if not match:
        raise ValueError("Invalid replay link")
    origin = json.loads(CONFIG.read_text())["origin"].rstrip("/")
    directory = Path(mkdtemp(prefix="scenario-replay-"))
    with httpx.Client(base_url=origin, timeout=30) as client:
        for name in ("road.xodr", "replay.dat"):
            response = client.get(f"/api/runs/{match[1]}/files/{name}")
            response.raise_for_status()
            (directory / name).write_bytes(response.content)
    simulator().replay(directory)
