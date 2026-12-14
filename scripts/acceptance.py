#!/usr/bin/env python3
"""Exercise the API against measured behavior and downloaded artifacts."""

import argparse
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import httpx

from studio.agent.checks import Requirements, verify
from studio.simulation.analysis import analyze
from studio.validation import validate

BRIEFS = {
    "bus-deceleration": (
        "Ego cruises at 70 km/h. A bus starts 60 m ahead of Ego at 80 km/h "
        "and slows to 45 km/h after 4 seconds. A car starts 25 m behind Ego "
        "and holds 70 km/h."
    ),
    "open-road": (
        "Give Ego some company on an open road: one truck and two passenger "
        "cars. Let them cruise however seems reasonable."
    ),
    "convoy": (
        "A truck drives 70 m ahead of Ego at 55 km/h. A bus follows 40 m "
        "behind Ego at 50 km/h. Ego maintains 58 km/h."
    ),
    "lead-braking": (
        "give me one scenario where 2 cars driving in front of ego car on "
        "the highway, in different lane, with speed mininum of 80 kmh and "
        "the left car in the front is going to do a emergency break"
    ),
}


def check_traffic(case, evidence):
    """Return unmet traffic expectations for a named acceptance case."""
    if case == "lead-braking":
        return verify(
            Requirements(
                behavior="lead_braking",
                braking_lead="left",
                minimum_initial_kmh=80,
            ),
            evidence,
        )
    actors = evidence["motion"]["actors"]
    if case == "open-road":
        types = sorted(a["type"].replace("heavy_", "") for a in actors)
        positions = {
            (tuple(a["initial_lanes"]), a["initial_gap_m"]) for a in actors
        }
        return (
            []
            if types == ["car", "car", "truck"] and len(positions) == 3
            else ["traffic mix or placement"]
        )
    ego, targets = {
        "bus-deceleration": (70, [("bus", 60, 80, 45), ("car", -25, 70, 70)]),
        "convoy": (58, [("truck", 70, 55, 55), ("bus", -40, 50, 50)]),
    }[case]
    failures = verify(
        Requirements(ego_kmh=ego, vehicle_count=len(targets)), evidence
    )
    for kind, gap, start, end in targets:
        actor = next((a for a in actors if kind in a["type"]), None)
        if actor is None or any(
            abs(actor[k] - v) > 2
            for k, v in (
                ("initial_gap_m", gap),
                ("initial_kmh", start),
                ("final_kmh", end),
            )
        ):
            failures.append(f"Unexpected {kind} position or speed")
        elif (
            start > end
            and abs((actor.get("deceleration_start_s") or 0) - 4) > 0.5
        ):
            failures.append(f"Unexpected {kind} deceleration onset")
    return failures


def check(origin, timeout, run_id=None, case="cut-in"):
    """Run a case through the HTTP API and verify its recorded artifacts."""
    prompt = (
        BRIEFS.get(case)
        or (Path(__file__).resolve().parents[1] / "examples/cut-in.txt")
        .read_text()
        .strip()
    )
    with httpx.Client(base_url=origin, timeout=30) as client:
        if run_id is None:
            response = client.post("/api/runs", json={"prompt": prompt})
            response.raise_for_status()
            run_id = response.json()["id"]
        # Use the same ID format for new and resumed runs.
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
                raise RuntimeError(state["summary"])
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
        detail = client.get(path + "/evidence")
        detail.raise_for_status()
        state.update(detail.json())
        # Download the map before the OSI trace so it is available for analysis.
        # Check the measured behavior independently of the server report.
        pair = []
        for name in ("scenario.xosc", "road.xodr", "trace.osi", "replay.dat"):
            response = client.get(path + "/files/" + name)
            response.raise_for_status()
            if not response.content:
                raise ValueError(f"Empty {name}")
            if name.endswith((".xosc", ".xodr")):
                pair.append(response.text)
            if name == "trace.osi":
                with TemporaryDirectory() as directory:
                    trace = Path(directory) / name
                    trace.write_bytes(response.content)
                    measured = analyze(trace, pair[1])
        validate(*pair)
        failures = (
            verify(expected, measured)
            if case == "cut-in"
            else check_traffic(case, measured)
        )
        if failures:
            raise ValueError(f"Acceptance failed: {failures}")
        return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument(
        "--run-id", type=UUID, help="Resume verification of a submitted run"
    )
    parser.add_argument("--case", choices=["cut-in", *BRIEFS], default="cut-in")
    args = parser.parse_args()
    print(
        json.dumps(
            check(args.origin, args.timeout, args.run_id, args.case),
            ensure_ascii=False,
            indent=2,
        )
    )
