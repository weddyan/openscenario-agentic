# SPDX-License-Identifier: MPL-2.0

"""Streaming OSI ground truth reader and actor-level maneuver evidence."""

import math
import struct
import sys
from importlib.metadata import entry_points
from typing import Protocol

from studio.settings import SOURCE
from studio.validation import parse


class Analyzer(Protocol):
    """Interface for streaming analyzers of OSI ground-truth frames."""

    def observe(self, frame) -> None:
        """Consume one OSI ground-truth frame."""
        ...

    def result(self) -> dict:
        """Return the accumulated evidence dictionary."""
        ...


def frames(path):
    """Yield parsed ground-truth messages from a length-prefixed OSI trace."""
    bindings = str(SOURCE / "scripts")
    if bindings not in sys.path:
        sys.path.insert(0, bindings)
    from osi3.osi_groundtruth_pb2 import GroundTruth

    with path.open("rb") as stream:
        while header := stream.read(4):
            if len(header) != 4:
                raise ValueError("Truncated OSI frame header")
            (size,) = struct.unpack("<I", header)
            if not 0 < size <= 64 * 1024 * 1024:
                raise ValueError("Invalid OSI frame size")
            payload = stream.read(size)
            if len(payload) != size:
                raise ValueError("Truncated OSI frame")
            yield GroundTruth.FromString(payload)


class Motion:
    """Accumulate actor trajectories and maneuver evidence from OSI frames."""

    def __init__(self):
        """Initialize per-actor state and compact trajectory storage."""
        self.host = None
        self.actors = {}
        self.previous_lanes = {}
        self.previous_speed = {}
        self.tracks = {}
        self.samples = 0
        self.ego_speed = None
        self.start = self.last = None

    def observe(self, frame):
        """Update actor state from one ground-truth frame."""
        t = frame.timestamp.seconds + frame.timestamp.nanos / 1e9
        if frame.HasField("host_vehicle_id"):
            self.host = frame.host_vehicle_id.value
        ego = next(
            (o for o in frame.moving_object if o.id.value == self.host), None
        )
        if ego is None:
            return
        if self.last is not None and t < self.last:
            raise ValueError("Nonmonotonic trace")
        self.last = t
        if self.start is None:
            self.start = t
            self.ego_speed = 3.6 * math.hypot(
                ego.base.velocity.x, ego.base.velocity.y
            )
        self.samples += 1
        # Keep a compact 5 Hz series for time-scoped actor checks.
        names = {}
        for obj in frame.moving_object:
            name = next(
                (
                    value.removeprefix("entity_name:")
                    for ref in obj.source_reference
                    for value in ref.identifier
                    if value.startswith("entity_name:")
                ),
                str(obj.id.value),
            )
            names[obj.id.value] = name
            track = self.tracks.setdefault(name, [])
            if not track or t - track[-1][0] >= 0.195:
                track.append(
                    [
                        round(t, 3),
                        round(obj.base.position.x, 2),
                        round(obj.base.position.y, 2),
                        round(
                            3.6
                            * math.hypot(
                                obj.base.velocity.x, obj.base.velocity.y
                            ),
                            2,
                        ),
                    ]
                )
        yaw = ego.base.orientation.yaw
        for obj in frame.moving_object:
            if obj.id.value == self.host:
                continue
            dx, dy = (
                obj.base.position.x - ego.base.position.x,
                obj.base.position.y - ego.base.position.y,
            )
            gap = dx * math.cos(yaw) + dy * math.sin(yaw)
            lateral = -dx * math.sin(yaw) + dy * math.cos(yaw)
            velocity = 3.6 * math.hypot(
                obj.base.velocity.x, obj.base.velocity.y
            )
            traffic_lanes = {lane.value for lane in obj.assigned_lane_id}
            ego_lanes = {lane.value for lane in ego.assigned_lane_id}
            same = bool(traffic_lanes & ego_lanes)
            previous_traffic, previous_ego = self.previous_lanes.get(
                obj.id.value, (set(), set())
            )
            # The traffic vehicle must enter a lane that Ego already occupied.
            # Relative displacement also occurs when Ego alone changes lanes.
            entered_ego_lane = bool(
                (traffic_lanes - previous_traffic) & previous_ego & ego_lanes
            )
            self.previous_lanes[obj.id.value] = traffic_lanes, ego_lanes
            vehicle = obj.type == obj.TYPE_VEHICLE
            kind = (
                obj.vehicle_classification.Type.Name(
                    obj.vehicle_classification.type
                )
                .lower()
                .removeprefix("type_")
            )
            actor = self.actors.setdefault(
                obj.id.value,
                {
                    "actor": names[obj.id.value],
                    "vehicle": vehicle,
                    "type": "car" if kind.endswith("_car") else kind,
                    "initial_lanes": sorted(traffic_lanes),
                    "peak_deceleration_mps2": 0.0,
                    "deceleration_start_s": None,
                    "hard_braking_s": 0.0,
                    "initial_gap_m": round(gap, 2),
                    "initial_lateral_m": lateral,
                    "side": "right"
                    if lateral < -1
                    else "left"
                    if lateral > 1
                    else "same",
                    "initial_kmh": velocity,
                    "final_kmh": velocity,
                    "start_s": None,
                    "began_same_lane": same,
                    "lane_known": bool(
                        obj.assigned_lane_id and ego.assigned_lane_id
                    ),
                    "cut_in": False,
                    "always_ahead_same": True,
                    "entered_s": None,
                },
            )
            if (
                actor["start_s"] is None
                and abs(lateral - actor["initial_lateral_m"]) > 0.1
            ):
                actor["start_s"] = round(t, 2)
            if (
                actor["lane_known"]
                and not actor["began_same_lane"]
                and entered_ego_lane
                and gap > 0
                and actor["start_s"] is not None
            ):
                actor["cut_in"] = True
                if actor["entered_s"] is None:
                    actor["entered_s"] = round(t, 2)
            actor["always_ahead_same"] &= same and gap > 0
            previous_t, previous_kmh = self.previous_speed.get(
                obj.id.value, (t, velocity)
            )
            if t > previous_t:
                deceleration = (previous_kmh - velocity) / (
                    3.6 * (t - previous_t)
                )
                actor["peak_deceleration_mps2"] = max(
                    actor["peak_deceleration_mps2"], round(deceleration, 2)
                )
                if (
                    deceleration >= 0.3
                    and actor["deceleration_start_s"] is None
                ):
                    actor["deceleration_start_s"] = round(t - self.start, 2)
                if deceleration >= 5:
                    actor["hard_braking_s"] += t - previous_t
            self.previous_speed[obj.id.value] = t, velocity
            actor["final_kmh"] = velocity

    def result(self):
        """Return measured motion evidence or raise for an unusable trace."""
        if self.samples < 2 or self.last <= self.start:
            raise ValueError("Insufficient OSI ground truth")
        for a in self.actors.values():
            a["slowdown_kmh"] = round(a["initial_kmh"] - a["final_kmh"], 2)
            a["following"] = (
                a["always_ahead_same"] and self.last - self.start >= 1
            )
        return {
            "samples": self.samples,
            "tracks": self.tracks,
            "duration_s": self.last - self.start,
            "ego_kmh": round(self.ego_speed, 2),
            "vehicle_count_excluding_ego": sum(
                a["vehicle"] for a in self.actors.values()
            ),
            "free_drive": not self.actors,
            "actors": list(self.actors.values()),
        }


def analyze(trace, road):
    """Run registered analyzers and attach road-section metadata."""
    observers = {"motion": Motion()}
    for ep in entry_points(group="scenario_studio.analyzers"):
        observers[ep.name] = ep.load()()
    for frame in frames(trace):
        for observer in observers.values():
            observer.observe(frame)
    result = {key: obj.result() for key, obj in observers.items()}
    result["road_sections"] = [
        {
            "road": r.get("id"),
            "s": s.get("s"),
            "left": len(s.xpath("left/lane[@type='driving']")),
            "right": len(s.xpath("right/lane[@type='driving']")),
            "types": r.xpath("type/@type"),
        }
        for r in parse(road).findall("road")
        for s in r.findall("lanes/laneSection")
    ]
    return result
