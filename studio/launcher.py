# SPDX-License-Identifier: MPL-2.0

"""Open an accepted run from a single operator-configured server."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

import httpx

from studio.simulation import Esmini, simulator

CONFIG = Path.home() / ".config/scenario-studio/launcher.json"


def launch(uri):
    """Download the selected run from the configured origin and open esmini."""
    match = re.fullmatch(r"scenario-studio://replay/([a-f0-9]{32})/?", uri)
    if not match:
        raise ValueError("Invalid replay link")
    origin = json.loads(CONFIG.read_text())["origin"].rstrip("/")
    adapter = simulator()

    def download(directory, names):
        with httpx.Client(base_url=origin, timeout=30) as client:
            for name in names:
                response = client.get(f"/api/runs/{match[1]}/files/{name}")
                response.raise_for_status()
                (directory / name).write_bytes(response.content)

    if isinstance(adapter, Esmini):
        with TemporaryDirectory(prefix="scenario-source-") as source:
            directory = Path(source)
            download(directory, ("scenario.xosc", "road.xodr"))
            adapter.open_scenario(directory, wait=True)
    else:
        directory = Path(mkdtemp(prefix="scenario-replay-"))
        download(directory, ("road.xodr", "replay.dat"))
        adapter.replay(directory)
