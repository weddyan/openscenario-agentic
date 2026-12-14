# SPDX-License-Identifier: MPL-2.0

"""Simulation tools for persisted attempts and standalone XML pairs."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

from studio.settings import DATA, SIM_TIMEOUT
from studio.simulation import simulator
from studio.simulation.analysis import analyze
from studio.simulation.recordings import exchange_directory, publish_recordings
from studio.validation import validate


def run_trace(run_id: str, attempt: int, prompt: str) -> dict:
    """Validate, simulate, and analyze one persisted generation attempt."""
    if (
        not re.fullmatch("[0-9a-f]{32}", run_id)
        or not 1 <= attempt <= 20
        or not prompt.strip()
    ):
        raise ValueError("Invalid run, attempt or prompt")
    directory = DATA / "runs" / run_id / str(attempt)
    scenario, road = [
        (directory / name).read_text()
        for name in ("scenario.xosc", "road.xodr")
    ]
    return simulate(directory, scenario, road, prompt)


def simulate(directory, scenario, road, prompt):
    """Run and analyze a validated pair in the supplied directory."""
    validate(scenario, road)
    trace = simulator().run(directory, SIM_TIMEOUT)
    try:
        evidence = analyze(trace, road)
    except Exception as exc:
        return {"prompt": prompt, "evidence": None, "analysis_error": str(exc)}
    return {"prompt": prompt, "evidence": evidence}


def simulate_xml(xosc: str, xodr: str, prompt: str, exchange_id: str) -> dict:
    """Simulate an XML pair without requiring access to Studio run storage."""
    if not prompt.strip():
        raise ValueError("A prompt is required")
    exchange_directory(exchange_id)
    with TemporaryDirectory(prefix="scenario-mcp-") as temporary:
        directory = Path(temporary)
        (directory / "scenario.xosc").write_text(xosc, encoding="utf-8")
        (directory / "road.xodr").write_text(xodr, encoding="utf-8")
        result = simulate(directory, xosc, xodr, prompt)
        result["recordings"] = publish_recordings(directory, exchange_id)
        return result
