#!/usr/bin/env python3
"""Exercise the published API with the repository's bilingual cut-in requirement."""

import argparse
import json
import time
from pathlib import Path
from uuid import UUID

import httpx

from studio.agent.checks import Requirements, verify
from studio.validation import validate


def check(origin, timeout, run_id=None):
    prompt = (Path(__file__).resolve().parents[1] / "examples/cut-in.txt").read_text().strip()
    with httpx.Client(base_url=origin, timeout=30) as client:
        if run_id is None:
            response = client.post("/api/runs", json={"prompt": prompt, "threshold": 80})
            response.raise_for_status()
            run_id = response.json()["id"]
        path = "/api/runs/" + UUID(str(run_id)).hex
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                response = client.get(path)
            except httpx.TransportError:
                time.sleep(2)
                continue
            response.raise_for_status()
            state = response.json()
            if state["stage"] == "failed":
                raise RuntimeError(state["events"][-1]["message"])
            if state["stage"] == "complete":
                break
            time.sleep(2)
        else:
            raise TimeoutError("Acceptance deadline exceeded")
        expected = Requirements(
            behavior="cut_in",
            vehicle_count=1,
            lanes_per_direction=3,
            motorway=True,
            gap_m=100,
            start_s=5,
            side="right",
            ego_kmh=100,
            slight_slowdown=True,
            traffic_type="car",
        )
        failures = verify(expected, state["evidence"])
        if failures or state["grade"]["score"] <= 80:
            raise ValueError(f"Acceptance failed: {failures}")
        pair = []
        for name in ("scenario.xosc", "road.xodr", "trace.osi", "replay.dat"):
            response = client.get(path + "/files/" + name)
            response.raise_for_status()
            if not response.content:
                raise ValueError(f"Empty {name}")
            if name.endswith((".xosc", ".xodr")):
                pair.append(response.text)
        validate(*pair)
        return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--run-id", type=UUID, help="Resume verification of a submitted cut-in run")
    args = parser.parse_args()
    print(json.dumps(check(args.origin, args.timeout, args.run_id), ensure_ascii=False, indent=2))
