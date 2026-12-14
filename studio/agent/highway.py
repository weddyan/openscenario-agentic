# SPDX-License-Identifier: MPL-2.0

"""Lossless XML generation tool for the common straight-road scenario family."""

from typing import Literal

from lxml.etree import Element, SubElement, tostring
from pydantic import BaseModel, Field


class Highway(BaseModel, extra="forbid"):
    """Legacy one-maneuver request shape for straight highway scenarios."""

    behavior: Literal["cut_in", "following", "free_drive", "lead_braking"]
    lanes_per_direction: int = Field(ge=1, le=8)
    ego_kmh: float = Field(ge=1, le=250)
    gap_m: float = Field(default=100, ge=3, le=1000)
    start_s: float = Field(default=5, ge=0, le=60)
    traffic_kmh: float = Field(default=100, ge=1, le=250)
    slowdown_kmh: float = Field(default=0, ge=0, le=100)
    side: Literal["right", "left"] = "right"
    traffic_type: Literal["car", "bus", "truck"] = "car"


class Action(BaseModel, extra="forbid"):
    """A timed speed or lane change for one participant."""

    at_s: float = Field(default=0, ge=0, le=90)
    within_m: float | None = Field(default=None, gt=0, le=1000)
    relative_to: str = "Ego"
    duration_s: float = Field(default=3, gt=0, le=30)
    speed_kmh: float | None = Field(default=None, ge=0, le=250)
    lane: int | None = Field(default=None, ge=1, le=8)


class Vehicle(BaseModel, extra="forbid", validate_assignment=True):
    """A traffic participant with an initial state and timed actions."""

    kind: Literal["car", "bus", "truck"] = "car"
    lane: int = Field(ge=1, le=8)
    gap_m: float = Field(ge=-1000, le=1000)
    speed_kmh: float = Field(ge=0, le=250)
    actions: list[Action] = Field(default_factory=list, max_length=12)


class Scene(BaseModel, extra="forbid"):
    """A straight-road scene plan containing Ego and traffic."""

    needs_full_xml: bool = False
    lanes: int = Field(ge=1, le=8)
    ego_lane: int = Field(ge=1, le=8)
    ego_kmh: float = Field(ge=0, le=250)
    ego_actions: list[Action] = Field(default_factory=list, max_length=12)
    traffic: list[Vehicle] = Field(max_length=16)


def add(parent, tag, **attrs):
    """Append an XML element with stringified attributes."""
    return SubElement(
        parent, tag, {key: str(value) for key, value in attrs.items()}
    )


def speed(parent, value, duration=0):
    """Append an OpenSCENARIO speed action in metres per second."""
    action = add(
        add(add(parent, "PrivateAction"), "LongitudinalAction"), "SpeedAction"
    )
    add(
        action,
        "SpeedActionDynamics",
        dynamicsShape="linear" if duration else "step",
        dynamicsDimension="time",
        value=duration,
    )
    add(
        add(action, "SpeedActionTarget"),
        "AbsoluteTargetSpeed",
        value=value / 3.6,
    )


def trigger(parent, name, t):
    """Append a simulation-time trigger and return its condition group."""
    group = add(add(parent, name), "ConditionGroup")
    cond = add(group, "Condition", name=name, delay=0, conditionEdge="none")
    add(
        add(cond, "ByValueCondition"),
        "SimulationTimeCondition",
        value=t,
        rule="greaterThan",
    )
    return group


def proximity(group, actor, action):
    """Add a longitudinal distance trigger between two named actors."""
    if actor == action.relative_to:
        raise ValueError("A proximity condition needs two different entities")
    condition = add(
        group, "Condition", name="Proximity", delay=0, conditionEdge="none"
    )
    by = add(condition, "ByEntityCondition")
    entities = add(by, "TriggeringEntities", triggeringEntitiesRule="any")
    add(entities, "EntityRef", entityRef=actor)
    add(
        add(by, "EntityCondition"),
        "RelativeDistanceCondition",
        entityRef=action.relative_to,
        relativeDistanceType="longitudinal",
        coordinateSystem="road",
        freespace="false",
        rule="lessThan",
        value=action.within_m,
    )


def render_scene(plan: Scene, *, minimum_duration_s=0):
    """Compile a validated scene plan into OpenSCENARIO and OpenDRIVE XML."""
    ego = Vehicle(
        lane=plan.ego_lane,
        gap_m=0,
        speed_kmh=plan.ego_kmh,
        actions=plan.ego_actions,
    )
    vehicles = [ego, *plan.traffic]
    actions = [a for v in vehicles for a in v.actions]
    if any(v.lane > plan.lanes for v in vehicles) or any(
        a.lane and a.lane > plan.lanes for a in actions
    ):
        raise ValueError(
            "Lane numbers must be between 1 (leftmost) and the number of lanes"
        )
    if any(a.lane is None and a.speed_kmh is None for a in actions):
        raise ValueError("Each timed action needs a speed or lane target")
    duration = (
        max(
            (
                a.at_s + a.duration_s + (30 if a.within_m else 0)
                for a in actions
            ),
            default=5,
        )
        + 5
    )
    duration = max(duration, minimum_duration_s)
    origin = 10 - min(v.gap_m for v in vehicles)
    road = Element("OpenDRIVE")
    add(road, "header", revMajor=1, revMinor=7)
    length = (
        origin + max(v.gap_m for v in vehicles) + 250 / 3.6 * duration + 200
    )
    segment = add(
        road, "road", name="Highway", length=length, id=1, junction=-1
    )
    add(segment, "type", s=0, type="motorway")
    geom = add(
        add(segment, "planView"),
        "geometry",
        s=0,
        x=0,
        y=0,
        hdg=0,
        length=length,
    )
    add(geom, "line")
    section = add(add(segment, "lanes"), "laneSection", s=0)
    for name, ids in [
        ("left", range(plan.lanes, 0, -1)),
        ("center", [0]),
        ("right", range(-1, -plan.lanes - 1, -1)),
    ]:
        side = add(section, name)
        for i in ids:
            lane = add(
                side,
                "lane",
                id=i,
                type="driving" if i else "none",
                level="false",
            )
            if i:
                add(lane, "width", sOffset=0, a=3.6, b=0, c=0, d=0)
            add(
                lane,
                "roadMark",
                sOffset=0,
                type="broken" if i else "solid",
                weight="standard",
                color="standard",
                width=0.15,
            )
    root = Element("OpenSCENARIO")
    add(
        root,
        "FileHeader",
        revMajor=1,
        revMinor=2,
        date="2026-01-01T00:00:00",
        description="Generated road scenario",
        author="Scenario Studio",
    )
    add(root, "CatalogLocations")
    add(add(root, "RoadNetwork"), "LogicFile", filepath="road.xodr")
    entities = add(root, "Entities")
    board = add(root, "Storyboard")
    init = add(add(board, "Init"), "Actions")
    for index, v in enumerate(vehicles):
        name = "Ego" if index == 0 else f"Traffic{index}"
        kind, lane, s, kmh = v.kind, -v.lane, origin + v.gap_m, v.speed_kmh
        vehicle = add(
            add(entities, "ScenarioObject", name=name),
            "Vehicle",
            name=name,
            vehicleCategory=kind,
        )
        box = add(vehicle, "BoundingBox")
        add(box, "Center", x=1.4, y=0, z=0.75)
        add(
            box,
            "Dimensions",
            width=1.8,
            length=4.5 if kind == "car" else 10,
            height=1.5 if kind == "car" else 3,
        )
        add(
            vehicle,
            "Performance",
            maxSpeed=80,
            maxAcceleration=8,
            maxDeceleration=10,
        )
        axles = add(vehicle, "Axles")
        for axle, x in [("FrontAxle", 2.8), ("RearAxle", 0)]:
            add(
                axles,
                axle,
                maxSteering=0.5,
                wheelDiameter=0.6,
                trackWidth=1.6,
                positionX=x,
                positionZ=0.3,
            )
        add(vehicle, "Properties")
        private = add(init, "Private", entityRef=name)
        pos = add(
            add(add(private, "PrivateAction"), "TeleportAction"), "Position"
        )
        add(pos, "LanePosition", roadId=1, laneId=lane, s=s, offset=0)
        speed(private, kmh)
    act = add(add(board, "Story", name="Highway"), "Act", name="Drive")
    scheduled = [
        (index, action)
        for index, v in enumerate(vehicles)
        for action in v.actions
    ]
    if not scheduled:
        scheduled = [(0, Action(at_s=0, speed_kmh=plan.ego_kmh))]
    for number, (index, action) in enumerate(scheduled):
        name = "Ego" if index == 0 else f"Traffic{index}"
        group = add(
            act, "ManeuverGroup", name=f"Group{number}", maximumExecutionCount=1
        )
        add(
            add(group, "Actors", selectTriggeringEntities="false"),
            "EntityRef",
            entityRef=name,
        )
        event = add(
            add(group, "Maneuver", name=f"Maneuver{number}"),
            "Event",
            name=f"Event{number}",
            priority="overwrite",
        )
        if action.speed_kmh is not None:
            speed(
                add(event, "Action", name=f"Speed{number}"),
                action.speed_kmh,
                action.duration_s,
            )
        if action.lane is not None:
            lateral = add(
                add(
                    add(event, "Action", name=f"Lane{number}"), "PrivateAction"
                ),
                "LateralAction",
            )
            change = add(lateral, "LaneChangeAction")
            add(
                change,
                "LaneChangeActionDynamics",
                dynamicsShape="sinusoidal",
                value=action.duration_s,
                dynamicsDimension="time",
            )
            add(
                add(change, "LaneChangeTarget"),
                "AbsoluteTargetLane",
                value=-action.lane,
            )
        conditions = trigger(event, "StartTrigger", action.at_s)
        if action.within_m is not None:
            proximity(conditions, name, action)
    trigger(act, "StartTrigger", 0)
    trigger(board, "StopTrigger", duration)
    return tuple(
        tostring(doc, encoding="unicode", pretty_print=True)
        for doc in (root, road)
    )


def render(spec: Highway):
    """Compatibility adapter for callers of the original single-maneuver API."""
    ego_lane = min(2, spec.lanes_per_direction)
    traffic = []
    if spec.behavior != "free_drive":
        lane = ego_lane
        target_lane = None
        if spec.behavior == "cut_in":
            if spec.side == "right":
                ego_lane = min(2, spec.lanes_per_direction - 1)
            lane = ego_lane + (1 if spec.side == "right" else -1)
            target_lane = ego_lane
        action = Action(
            at_s=spec.start_s,
            speed_kmh=max(0, spec.traffic_kmh - spec.slowdown_kmh),
            lane=target_lane,
        )
        if spec.behavior == "lead_braking":
            for lane in (1, 2):
                brakes = lane == (1 if spec.side == "left" else 2)
                traffic.append(
                    Vehicle(
                        lane=lane,
                        gap_m=spec.gap_m,
                        speed_kmh=spec.traffic_kmh,
                        actions=[
                            Action(
                                at_s=spec.start_s,
                                speed_kmh=0,
                                duration_s=spec.traffic_kmh / 3.6 / 7,
                            )
                        ]
                        if brakes
                        else [],
                    )
                )
        else:
            traffic.append(
                Vehicle(
                    kind=spec.traffic_type,
                    lane=lane,
                    gap_m=spec.gap_m,
                    speed_kmh=spec.traffic_kmh,
                    actions=[action],
                )
            )
    return render_scene(
        Scene(
            lanes=spec.lanes_per_direction,
            ego_lane=ego_lane,
            ego_kmh=spec.ego_kmh,
            traffic=traffic,
        )
    )
