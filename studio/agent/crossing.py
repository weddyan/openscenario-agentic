# SPDX-License-Identifier: MPL-2.0

"""Compose an occluded crossing on a straight urban road."""

import re

from lxml.etree import tostring

from studio.agent.highway import Scene, Vehicle, add, render_scene, trigger
from studio.validation import parse


def supports_occluded_crossing(prompt):
    """Recognize a brief that leaves the layout and timing open."""
    return bool(
        re.search(
            r"\bpedestrian\b.*\b(?:dart|run|emerg|step)\w*\b.*\bbehind\b"
            r".*\bparked car\b",
            prompt,
            re.I,
        )
        and not re.search(
            r"\d|\b(?:junction|intersection|roundabout|curved|truck|bus|cyclist)\b",
            prompt,
            re.I,
        )
    )


def render_occluded_crossing():
    """Build the default parked-car pedestrian crossing XML pair."""
    scenario, road = render_scene(
        Scene(
            lanes=2,
            ego_lane=1,
            ego_kmh=35,
            traffic=[Vehicle(lane=2, gap_m=55, speed_kmh=0)],
        )
    )
    root, network = parse(scenario), parse(road)
    network.find("road/type").set("type", "town")
    network.find("road").set("name", "Urban road")
    network.find("road/lanes/laneSection/right/lane[@id='-2']").set(
        "type", "parking"
    )
    # Ego approaches from lower x. The pedestrian waits on the far side of the
    # obstruction, then rounds its front before entering Ego's lane.
    points = [(0, 68, -6.8), (1.3, 70, -5.3), (3.4, 70, -0.3)]
    pedestrian = add(
        add(root.find("Entities"), "ScenarioObject", name="Pedestrian"),
        "Pedestrian",
        name="Pedestrian",
        pedestrianCategory="pedestrian",
        mass=75,
    )
    box = add(pedestrian, "BoundingBox")
    add(box, "Center", x=0, y=0, z=0.85)
    add(box, "Dimensions", width=0.5, length=0.5, height=1.7)
    add(pedestrian, "Properties")
    private = add(
        root.find("Storyboard/Init/Actions"), "Private", entityRef="Pedestrian"
    )
    position = add(
        add(add(private, "PrivateAction"), "TeleportAction"), "Position"
    )
    add(position, "WorldPosition", x=points[0][1], y=points[0][2], z=0)
    act = root.find("Storyboard/Story/Act")
    group = add(
        act, "ManeuverGroup", name="CrossingGroup", maximumExecutionCount=1
    )
    act.insert(act.index(act.find("StartTrigger")), group)
    actors = add(group, "Actors", selectTriggeringEntities="false")
    add(actors, "EntityRef", entityRef="Pedestrian")
    event = add(
        add(group, "Maneuver", name="CrossRoad"),
        "Event",
        name="EmergeFromOcclusion",
        priority="overwrite",
    )
    routing = add(
        add(add(event, "Action", name="CrossingPath"), "PrivateAction"),
        "RoutingAction",
    )
    follow = add(routing, "FollowTrajectoryAction")
    timing = add(follow, "TimeReference")
    add(timing, "Timing", domainAbsoluteRelative="relative", scale=1, offset=0)
    add(follow, "TrajectoryFollowingMode", followingMode="position")
    trajectory = add(
        add(follow, "TrajectoryRef"),
        "Trajectory",
        name="Crossing",
        closed="false",
    )
    line = add(add(trajectory, "Shape"), "Polyline")
    for time, x, y in points:
        add(
            add(add(line, "Vertex", time=time), "Position"),
            "WorldPosition",
            x=x,
            y=y,
            z=0,
        )
    trigger(event, "StartTrigger", 2)
    return tuple(
        tostring(doc, encoding="unicode", pretty_print=True)
        for doc in (root, network)
    )


def check_crossing(evidence):
    """Return failures when the trace does not show the intended crossing."""
    tracks = evidence["motion"]["tracks"]
    walker = tracks.get("Pedestrian", [])
    parked = tracks.get("Traffic1", [])
    ego = tracks.get("Ego", [])
    if not (
        walker
        and parked
        and ego
        and all(sample[3] < 0.1 for sample in parked)
        and walker[0][2] < parked[0][2] < ego[0][2]
        and walker[0][1] > parked[0][1] > ego[0][1]
        and walker[-1][2] > ego[0][2]
        and ego[0][3] > 0
    ):
        return [
            "The trace did not confirm the pedestrian crossing past "
            "a stationary car."
        ]
    return []
