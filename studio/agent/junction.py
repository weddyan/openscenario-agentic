# SPDX-License-Identifier: MPL-2.0

"""Compile straight-through traffic plans on the pinned NCAP intersection."""

import math
import re
from typing import Literal

from lxml.etree import tostring
from pydantic import BaseModel, Field

from studio.agent.highway import Scene, Vehicle, add, render_scene
from studio.settings import RUNTIME
from studio.validation import parse

MAP = RUNTIME / "ncap/OpenDRIVE/NCAP/X-Intersection_NCAP.xodr"

# Approach road ID, exit road ID, exit lane, travel axis and direction.
ROUTES = {
    "ego_approach": (0, 2, -1, 1, 1),
    "left": (1, 3, 1, 2, -1),
    "right": (3, 1, 1, 2, 1),
}


class JunctionVehicle(BaseModel, extra="forbid"):
    """One vehicle approaching or crossing the supported junction."""

    approach: Literal["ego_approach", "left", "right"]
    kind: Literal["car", "bus", "truck"] = "car"
    distance_m: float | None = Field(default=None, ge=0, le=250)
    gap_from_ego_m: float | None = Field(default=None, ge=-250, le=250)
    speed_kmh: float = Field(default=30, gt=0, le=120)


class JunctionPlan(BaseModel, extra="forbid"):
    """A typed plan for straight-through traffic on the pinned junction."""

    ego_distance_m: float = Field(default=35, ge=0, le=250)
    ego_kmh: float = Field(default=30, gt=0, le=120)
    traffic: list[JunctionVehicle] = Field(max_length=16)
    unsupported_requirements: list[str] = Field(default_factory=list)


def explicit_turn(prompt):
    """Identify affirmative turn commands outside the straight-through route."""
    return bool(
        re.search(
            r"(?:自车|主车|车辆)(?:必须|需要|应当|要)?(?:在[^，。]{0,8}路口)?[左右]转",
            prompt,
        )
        or re.search(
            r"\b(?:ego|car|truck|bus|vehicle)\s+"
            r"(?:(?:must|should|will|shall)\s+)?turns?\s+(?:left|right)\b",
            prompt,
            re.I,
        )
    )


def bind_junction_constraints(plan, prompt):
    """Anchor a distance named explicitly for Ego and check lead ordering."""
    text = " ".join(prompt.lower().split())
    ego_distance = re.search(
        r"\bego(?: is| starts?| begins?| at)?\s+(\d+(?:\.\d+)?)\s*"
        r"(?:m|meters?|metres?)"
        r"\s+(?:away from|before|from)\s+(?:the )?"
        r"(?:junction|intersection|entrance)",
        text,
    )
    if ego_distance:
        plan.ego_distance_m = float(ego_distance[1])
        speed = re.match(
            r"\s+at\s+(\d+(?:\.\d+)?)\s*(?:km/h|kph)\b",
            text[ego_distance.end() :],
        )
        if speed:
            plan.ego_kmh = float(speed[1])
    lead_requested = re.search(
        r"\b(?:in front of ego|ahead of ego|leads? ego)\b", text
    )
    same_approach = [
        vehicle
        for vehicle in plan.traffic
        if vehicle.approach == "ego_approach"
    ]
    if lead_requested and len(same_approach) == 1:
        lead = same_approach[0]
        if (
            ego_distance
            and lead.distance_m == plan.ego_distance_m
            and lead.gap_from_ego_m is None
        ):
            # The model copied the explicitly Ego-scoped distance to the lead.
            lead.distance_m = None
        gap = re.match(
            r"[^.;]{0,40}?\bby\s+(\d+(?:\.\d+)?)\s*(?:m|meters?|metres?)\b",
            text[lead_requested.end() :],
        )
        if gap:
            lead.gap_from_ego_m = float(gap[1])
            lead.distance_m = None
        if approach_distance(plan, lead) >= plan.ego_distance_m:
            raise ValueError(
                "The lead vehicle must be ahead of Ego on the same approach"
            )
    elif lead_requested and not any(
        approach_distance(plan, vehicle) < plan.ego_distance_m
        for vehicle in same_approach
    ):
        raise ValueError(
            "The request requires a lead vehicle ahead of Ego on the "
            "same approach"
        )

    total = re.search(r"\ball (two|three|four|five|six|[2-6])\b", text)
    if total:
        counts = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        count = counts[total[1]] if total[1] in counts else int(total[1])
        if len(plan.traffic) != count - 1:
            same_approach = [
                v for v in plan.traffic if v.approach == "ego_approach"
            ]
            cross_approach = re.search(
                r"\b(?:from ego's|from the|from) (left|right)\b", text
            )
            if count == 3 and len(same_approach) == 1 and cross_approach:
                crossing = [
                    v for v in plan.traffic if v.approach == cross_approach[1]
                ]
                if len(crossing) == 1:
                    plan.traffic = [
                        v
                        for v in plan.traffic
                        if v is same_approach[0] or v is crossing[0]
                    ]
            if len(plan.traffic) != count - 1:
                raise ValueError(
                    f"Only {count - 1} non-Ego vehicles are requested; "
                    "do not add actors for numeric constraints"
                )


def participants(plan):
    """Yield the Ego participant followed by each planned traffic actor."""
    yield (
        "Ego",
        JunctionVehicle(
            approach="ego_approach",
            distance_m=plan.ego_distance_m,
            speed_kmh=plan.ego_kmh,
        ),
    )
    for index, vehicle in enumerate(plan.traffic, 1):
        yield f"Traffic{index}", vehicle


def approach_distance(plan, vehicle):
    """Resolve a vehicle's distance to the junction entry."""
    if vehicle.gap_from_ego_m is not None:
        if vehicle.approach != "ego_approach":
            raise ValueError("A gap from Ego requires the same approach")
        gap_distance = plan.ego_distance_m - vehicle.gap_from_ego_m
        if (
            vehicle.distance_m is not None
            and abs(vehicle.distance_m - gap_distance) > 0.1
        ):
            raise ValueError("The junction distance and Ego gap conflict")
        return gap_distance
    if vehicle.distance_m is not None:
        return vehicle.distance_m
    return (
        65 if vehicle.approach != "ego_approach" else plan.ego_distance_m - 18
    )


def render_junction(plan):
    """Compile a supported junction plan into standalone XML documents."""
    if plan.unsupported_requirements:
        raise ValueError(
            "Unsupported junction requirements: "
            + ", ".join(plan.unsupported_requirements)
        )
    xosc, _ = render_scene(
        Scene(
            lanes=1,
            ego_lane=1,
            ego_kmh=plan.ego_kmh,
            traffic=[
                Vehicle(kind=v.kind, lane=1, gap_m=0, speed_kmh=v.speed_kmh)
                for v in plan.traffic
            ],
        )
    )
    scenario = parse(xosc)
    road = parse(MAP.read_text(encoding="utf-8-sig"))
    road.find("header").set("revMinor", "7")
    occupied = {}
    duration = 0
    for name, vehicle in participants(plan):
        start, end, exit_lane, _, _ = ROUTES[vehicle.approach]
        length = float(road.find(f"road[@id='{start}']").get("length"))
        distance = approach_distance(plan, vehicle)
        if not 0 <= distance <= length:
            raise ValueError(
                f"{name} must start within its {length:g} m approach"
            )
        placements = occupied.setdefault(start, [])
        if any(abs(distance - existing) < 6 for existing in placements):
            raise ValueError(f"{name} overlaps another vehicle on its approach")
        placements.append(distance)
        position = length - distance
        init = scenario.find(
            f"Storyboard/Init/Actions/Private[@entityRef='{name}']"
        )
        spawn = init.find(".//LanePosition")
        spawn.set("roadId", str(start))
        spawn.set("s", str(position))
        route = add(
            add(
                add(add(init, "PrivateAction"), "RoutingAction"),
                "AssignRouteAction",
            ),
            "Route",
            name=f"{name}Crossing",
            closed="false",
        )
        for segment, offset, lane in [
            (start, position, -1),
            (end, 40 if end == 2 else 210, exit_lane),
        ]:
            waypoint = add(route, "Waypoint", routeStrategy="shortest")
            add(
                add(waypoint, "Position"),
                "LanePosition",
                roadId=segment,
                laneId=lane,
                s=offset,
                offset=0,
            )
        duration = max(duration, (distance + 30) / (vehicle.speed_kmh / 3.6))
    if duration > 150:
        raise ValueError(
            "The requested speeds and distances require more than 150 seconds"
        )
    scenario.find("Storyboard/StopTrigger//SimulationTimeCondition").set(
        "value", str(math.ceil(duration))
    )
    return tuple(
        tostring(doc, encoding="unicode", pretty_print=True)
        for doc in (scenario, road)
    )


def check_junction(plan, evidence):
    """Compare observed junction entries and exits with the plan."""
    tracks = evidence["motion"]["tracks"]
    failures = []
    observed = {}
    if len(tracks) != len(plan.traffic) + 1:
        failures.append("Vehicle count differs from the junction plan")
    # World coordinates at the pinned connectors' entrance and exit.
    boundaries = {
        "ego_approach": (250, 273),
        "left": (11.5, -11.5),
        "right": (-11.5, 11.5),
    }
    for name, vehicle in participants(plan):
        samples = tracks.get(name)
        if not samples:
            failures.append(f"No trajectory for {name}")
            continue
        _, _, _, axis, direction = ROUTES[vehicle.approach]
        entrance, exit_position = boundaries[vehicle.approach]
        # OSI places the bounding-box center 1.4 m ahead of the spawn reference.
        distance = (entrance - samples[0][axis]) * direction + 1.4
        crossed = (samples[-1][axis] - exit_position) * direction > 0
        observed[name] = {
            "approach": vehicle.approach,
            "initial_distance_m": round(distance, 2),
            "initial_kmh": samples[0][3],
            "crossed_junction": crossed,
        }
        if (
            abs(distance - approach_distance(plan, vehicle)) > 0.5
            or abs(samples[0][3] - vehicle.speed_kmh) > 1
            or not crossed
        ):
            failures.append(
                f"{name} did not match its spawn, speed or straight-through "
                "route"
            )
    return failures, observed
