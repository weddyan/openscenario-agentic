#!/usr/bin/env python3
"""Exercise the published API with the repository's bilingual cut-in requirement."""

import argparse
import json
import time
from pathlib import Path

import httpx

from studio.agent.checks import Requirements, verify
from studio.validation import validate


def check(origin, timeout):
    prompt = (Path(__file__).resolve().parents[1] / "examples/cut-in.txt").read_text().strip()
    with httpx.Client(base_url=origin, timeout=30) as client:
        response = client.post("/api/runs", json={"prompt": prompt, "threshold": 80})
        response.raise_for_status()
        path = "/api/runs/" + response.json()["id"]
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(path)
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
    args = parser.parse_args()
    print(json.dumps(check(args.origin, args.timeout), ensure_ascii=False, indent=2))
