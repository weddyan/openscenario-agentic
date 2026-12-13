"""Evidence checks for explicit user requirements, always scoped to one actor."""

import os
from importlib.metadata import entry_points
from typing import Literal

from pydantic import BaseModel


class Requirements(BaseModel, extra="forbid"):
    simple_highway: bool = False
    behavior: Literal["cut_in", "following", "free_drive", "lead_braking"] | None = None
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
    motion, sections = evidence["motion"], evidence["road_sections"]
    failures = []
    if req.ego_kmh is not None and abs(req.ego_kmh - motion["ego_kmh"]) > 2:
        failures.append("ego initial speed")
    if req.vehicle_count is not None and req.vehicle_count != motion["vehicle_count_excluding_ego"]:
        failures.append("vehicle count excluding ego")
    if req.lanes_per_direction is not None and not (
        sections and all(s["left"] == s["right"] == req.lanes_per_direction for s in sections)
    ):
        failures.append("driving lanes per direction")
    if req.motorway and not (sections and all("motorway" in s["types"] for s in sections)):
        failures.append("motorway")
    if req.behavior == "free_drive" and not motion["free_drive"]:
        failures.append("free drive")
    if req.behavior == "lead_braking":
        leads = sorted(motion["actors"], key=lambda a: a["initial_lateral_m"], reverse=True)
        if len(leads) != 2 or not all(
            a["vehicle"] and a["type"] == "car" and a["initial_gap_m"] > 0 for a in leads
        ):
            failures.append("two cars ahead of Ego")
        elif not all(a["initial_lanes"] for a in leads) or set(leads[0]["initial_lanes"]) & set(
            leads[1]["initial_lanes"]
        ):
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
        for v in (req.traffic_type, req.side, req.gap_m, req.start_s, req.slight_slowdown)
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
                or (a["start_s"] is not None and abs(a["start_s"] - req.start_s) <= 1)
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
            "no single observed actor met the requested maneuver, position, timing and speed constraints"
        )
    for plugin in entry_points(group="scenario_studio.checks"):
        failures.extend(plugin.load()(req, evidence))
    return failures
