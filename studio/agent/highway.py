"""Lossless XML generation tool for the common straight-road scenario family."""

from typing import Literal

from lxml.etree import Element, SubElement, tostring
from pydantic import BaseModel, Field


class Highway(BaseModel, extra="forbid"):
    behavior: Literal["cut_in", "following", "free_drive", "lead_braking"]
    lanes_per_direction: int = Field(ge=1, le=8)
    ego_kmh: float = Field(ge=1, le=250)
    gap_m: float = Field(default=100, ge=3, le=1000)
    start_s: float = Field(default=5, ge=0, le=60)
    traffic_kmh: float = Field(default=100, ge=1, le=250)
    slowdown_kmh: float = Field(default=0, ge=0, le=100)
    side: Literal["right", "left"] = "right"
    traffic_type: Literal["car", "bus", "truck"] = "car"


class LeadBraking(Highway):
    behavior: Literal["lead_braking"] = "lead_braking"
    lanes_per_direction: int = Field(default=2, ge=2, le=8)


def add(parent, tag, **attrs):
    return SubElement(parent, tag, {key: str(value) for key, value in attrs.items()})


def speed(parent, value, duration=0):
    action = add(add(add(parent, "PrivateAction"), "LongitudinalAction"), "SpeedAction")
    add(
        action,
        "SpeedActionDynamics",
        dynamicsShape="linear" if duration else "step",
        dynamicsDimension="time",
        value=duration,
    )
    add(add(action, "SpeedActionTarget"), "AbsoluteTargetSpeed", value=value / 3.6)


def trigger(parent, name, t):
    group = add(add(parent, name), "ConditionGroup")
    cond = add(group, "Condition", name=name, delay=0, conditionEdge="none")
    add(add(cond, "ByValueCondition"), "SimulationTimeCondition", value=t, rule="greaterThan")


def render(spec: Highway):
    if spec.behavior in ("cut_in", "lead_braking") and spec.lanes_per_direction < 2:
        raise ValueError("This maneuver requires adjacent lanes")
    duration = spec.start_s + 8
    road = Element("OpenDRIVE")
    add(road, "header", revMajor=1, revMinor=7)
    length = max(spec.ego_kmh, spec.traffic_kmh) / 3.6 * duration + spec.gap_m + 200
    segment = add(road, "road", name="Highway", length=length, id=1, junction=-1)
    add(segment, "type", s=0, type="motorway")
    geom = add(add(segment, "planView"), "geometry", s=0, x=0, y=0, hdg=0, length=length)
    add(geom, "line")
    section = add(add(segment, "lanes"), "laneSection", s=0)
    for name, ids in [
        ("left", range(spec.lanes_per_direction, 0, -1)),
        ("center", [0]),
        ("right", range(-1, -spec.lanes_per_direction - 1, -1)),
    ]:
        side = add(section, name)
        for i in ids:
            lane = add(side, "lane", id=i, type="driving" if i else "none", level="false")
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
        description=spec.behavior,
        author="Scenario Studio",
    )
    add(root, "CatalogLocations")
    add(add(root, "RoadNetwork"), "LogicFile", filepath="road.xodr")
    entities = add(root, "Entities")
    board = add(root, "Storyboard")
    init = add(add(board, "Init"), "Actions")
    ego_lane = -min(2, spec.lanes_per_direction)
    if spec.behavior == "cut_in" and spec.side == "right":
        ego_lane = -min(2, spec.lanes_per_direction - 1)
    traffic_lane = ego_lane + (
        (-1 if spec.side == "right" else 1) if spec.behavior == "cut_in" else 0
    )
    actors = [("Ego", "car", ego_lane, 10, spec.ego_kmh)]
    if spec.behavior == "lead_braking":
        leads = [("LeftLead", -1), ("RightLead", -2)]
        braking_actor = "LeftLead" if spec.side == "left" else "RightLead"
        for name, lane in leads:
            actors.append((name, "car", lane, 10 + spec.gap_m, spec.traffic_kmh))
    elif spec.behavior != "free_drive":
        actors.append(
            ("Traffic", spec.traffic_type, traffic_lane, 10 + spec.gap_m, spec.traffic_kmh)
        )
    for name, kind, lane, s, kmh in actors:
        vehicle = add(
            add(entities, "ScenarioObject", name=name), "Vehicle", name=name, vehicleCategory=kind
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
        add(vehicle, "Performance", maxSpeed=80, maxAcceleration=8, maxDeceleration=10)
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
        pos = add(add(add(private, "PrivateAction"), "TeleportAction"), "Position")
        add(pos, "LanePosition", roadId=1, laneId=lane, s=s, offset=0)
        speed(private, kmh)
    act = add(add(board, "Story", name="Highway"), "Act", name="Drive")
    group = add(act, "ManeuverGroup", name="TrafficBehavior", maximumExecutionCount=1)
    add(
        add(group, "Actors", selectTriggeringEntities="false"),
        "EntityRef",
        entityRef=braking_actor if spec.behavior == "lead_braking" else actors[-1][0],
    )
    event = add(add(group, "Maneuver", name="Drive"), "Event", name="Motion", priority="overwrite")
    if spec.behavior == "cut_in":
        lateral = add(add(add(event, "Action", name="Merge"), "PrivateAction"), "LateralAction")
        change = add(lateral, "LaneChangeAction")
        add(
            change,
            "LaneChangeActionDynamics",
            dynamicsShape="sinusoidal",
            value=3,
            dynamicsDimension="time",
        )
        add(add(change, "LaneChangeTarget"), "AbsoluteTargetLane", value=ego_lane)
    target = (
        spec.ego_kmh
        if spec.behavior == "free_drive"
        else max(0, spec.traffic_kmh - spec.slowdown_kmh)
    )
    if spec.behavior == "lead_braking":
        # A linear ramp from cruising speed to rest at 7 m/s².
        speed(add(event, "Action", name="EmergencyBrake"), 0, spec.traffic_kmh / 3.6 / 7)
    else:
        speed(add(event, "Action", name="SetSpeed"), target, 3)
    trigger(event, "StartTrigger", spec.start_s)
    trigger(act, "StartTrigger", 0)
    trigger(board, "StopTrigger", duration)
    return tuple(tostring(doc, encoding="unicode", pretty_print=True) for doc in (root, road))
