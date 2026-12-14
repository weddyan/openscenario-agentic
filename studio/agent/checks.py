# SPDX-License-Identifier: MPL-2.0

"""Evidence checks for explicit requirements, scoped to one actor."""

import os
from importlib.metadata import entry_points
from typing import Literal

from pydantic import BaseModel


class Requirements(BaseModel, extra="forbid"):
    """Explicit measurable requirements for one generated scenario."""

    simple_highway: bool = False
    behavior: (
        Literal["cut_in", "following", "free_drive", "lead_braking"] | None
    ) = None
    lanes_per_direction: int | None = None
    vehicle_count: int | None = None
    minimum_initial_kmh: float | None = None
    braking_lead: Literal["left", "right"] | None = None
    ego_kmh: float | None = None
    traffic_type: Literal["car", "bus", "truck"] | None = None
    side: Literal["left", "right"] | None = None
    gap_m: float | None = None
    start_s: float | None = None
    slight_slowdown: bool | None = None
    motorway: bool | None = None


def verify(req, evidence):
    """Return unmet requirements based on independent simulation evidence."""
    motion, sections = evidence["motion"], evidence["road_sections"]
    failures = []
    if req.ego_kmh is not None and abs(req.ego_kmh - motion["ego_kmh"]) > 2:
        failures.append("ego initial speed")
    if (
        req.vehicle_count is not None
        and req.vehicle_count != motion["vehicle_count_excluding_ego"]
    ):
        failures.append("vehicle count excluding ego")
    if req.lanes_per_direction is not None and not (
        sections
        and all(
            s["left"] == s["right"] == req.lanes_per_direction for s in sections
        )
    ):
        failures.append("driving lanes per direction")
    if req.motorway and not (
        sections and all("motorway" in s["types"] for s in sections)
    ):
        failures.append("motorway")
    if req.behavior == "free_drive" and not motion["free_drive"]:
        failures.append("free drive")
    if req.behavior == "lead_braking":
        leads = sorted(
            motion["actors"], key=lambda a: a["initial_lateral_m"], reverse=True
        )
        if len(leads) != 2 or not all(
            a["vehicle"] and a["type"] == "car" and a["initial_gap_m"] > 0
            for a in leads
        ):
            failures.append("two cars ahead of Ego")
        elif not all(a["initial_lanes"] for a in leads) or set(
            leads[0]["initial_lanes"]
        ) & set(leads[1]["initial_lanes"]):
            failures.append("lead cars start in different lanes")
        else:
            braker = leads[0 if req.braking_lead == "left" else 1]
            if braker["hard_braking_s"] < 0.25:
                failures.append(f"{req.braking_lead} lead emergency braking")
        if req.minimum_initial_kmh is not None and any(
            a["initial_kmh"] + 0.01 < req.minimum_initial_kmh for a in leads
        ):
            failures.append("lead cars below the minimum initial speed")
    needs_actor = req.behavior in ("cut_in", "following") or any(
        v is not None
        for v in (
            req.traffic_type,
            req.side,
            req.gap_m,
            req.start_s,
            req.slight_slowdown,
        )
    )

    def matches(a):
        return (
            a["vehicle"]
            and (req.behavior not in ("cut_in", "following") or a[req.behavior])
            and (req.traffic_type is None or req.traffic_type in a["type"])
            and (req.side is None or req.side == a["side"])
            and (req.gap_m is None or abs(req.gap_m - a["initial_gap_m"]) <= 3)
            and (
                req.start_s is None
                or (
                    a["start_s"] is not None
                    and abs(a["start_s"] - req.start_s) <= 1
                )
            )
            and (
                not req.slight_slowdown
                or float(os.getenv("STUDIO_SLOWDOWN_MIN", "1"))
                <= a["slowdown_kmh"]
                <= float(os.getenv("STUDIO_SLOWDOWN_MAX", "15"))
            )
        )

    if needs_actor and not any(matches(a) for a in motion["actors"]):
        failures.append(
            "no single observed actor met the requested maneuver, position, "
            "timing and speed constraints"
        )
    for plugin in entry_points(group="scenario_studio.checks"):
        failures.extend(plugin.load()(req, evidence))
    return failures


def verify_plan(plan, evidence, requested_gaps=None):
    """Compare the typed plan to independent OSI samples by actor name."""
    tracks = evidence["motion"]["tracks"]
    failures = []
    summaries = []
    ego = tracks.get("Ego")
    if not ego:
        return ["Missing Ego track"], summaries
    if len(plan.traffic) != evidence["motion"]["vehicle_count_excluding_ego"]:
        failures.append("Observed traffic count differs from the plan")
    from studio.agent.highway import Vehicle

    vehicles = [
        Vehicle(
            lane=plan.ego_lane,
            speed_kmh=plan.ego_kmh,
            gap_m=0,
            actions=plan.ego_actions,
        ),
        *plan.traffic,
    ]
    kinds = {a["actor"]: a["type"] for a in evidence["motion"]["actors"]}
    for kind, requested in (requested_gaps or {}).items():
        matching = [
            a for a in evidence["motion"]["actors"] if kind in a["type"]
        ]
        if not any(
            abs(actor["initial_gap_m"] - requested) <= 3 for actor in matching
        ):
            failures.append(
                f"No {kind} started at the requested offset of {requested:g} m"
            )
    sections = evidence["road_sections"]
    if not sections or any(
        s["right"] != plan.lanes or s["left"] != plan.lanes for s in sections
    ):
        failures.append("Road lane count differs from the plan")
    for index, v in enumerate(vehicles):
        name = f"Traffic{index}" if index else "Ego"
        samples = tracks.get(name)
        if not samples:
            failures.append(f"{name}: no trace")
            continue
        _, x, y, speed = samples[0]
        # The compiler emits a level eastbound road with 3.6 m lanes.
        lane = round(-y / 3.6 + 0.5)
        gap = round(x - ego[0][1], 1)
        if (
            abs(speed - v.speed_kmh) > 2
            or abs(gap - v.gap_m) > 3
            or lane != v.lane
        ):
            failures.append(
                f"{name}: initial placement or speed differs from the plan"
            )
        if index and v.kind not in kinds.get(name, ""):
            failures.append(f"{name}: vehicle type differs from the plan")
        observed = []
        for action in v.actions:
            start = action.at_s
            if action.within_m is not None:
                other = {
                    row[0]: row[1] for row in tracks.get(action.relative_to, [])
                }
                start = next(
                    (
                        t
                        for t, x, _, _ in samples
                        if t >= start
                        and t in other
                        and abs(x - other[t]) < action.within_m
                    ),
                    None,
                )
                if start is None:
                    failures.append(
                        f"{name}: distance trigger was never reached"
                    )
                    continue
            if action.speed_kmh is not None:
                before = min(samples, key=lambda row: abs(row[0] - start))
                midpoint = start + action.duration_s / 2
                during = min(samples, key=lambda row: abs(row[0] - midpoint))
                delta = action.speed_kmh - before[3]
                tolerance = max(3, abs(delta) * 0.35 / action.duration_s)
                if abs(during[3] - (before[3] + delta / 2)) > tolerance:
                    failures.append(
                        f"{name}: speed transition near {start:.1f} s "
                        "differs from the plan"
                    )
            end = start + action.duration_s + 0.15
            t, _, final_y, actual_speed = min(
                samples, key=lambda row: abs(row[0] - end)
            )
            actual_lane = round(-final_y / 3.6 + 0.5)
            if (
                abs(t - end) > 0.5
                or (
                    action.speed_kmh is not None
                    and abs(actual_speed - action.speed_kmh) > 3
                )
                or (action.lane is not None and actual_lane != action.lane)
            ):
                failures.append(
                    f"{name}: maneuver near {end:.1f} s differs from the plan"
                )
            observed.append(
                {"time_s": t, "lane": actual_lane, "speed_kmh": actual_speed}
            )
        summaries.append(
            {
                "actor": name,
                "type": kinds.get(name, "ego"),
                "initial_gap_m": gap,
                "initial_lane": lane,
                "initial_kmh": speed,
                "final_kmh": samples[-1][3],
                "maneuvers": observed,
            }
        )
    return failures, summaries
