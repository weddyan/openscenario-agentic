"""Compose a crossing-traffic test on the pinned NCAP intersection map."""

import re

from lxml.etree import tostring

from studio.agent.highway import Scene, Vehicle, add, render_scene
from studio.settings import RUNTIME
from studio.validation import parse

MAP = RUNTIME / "ncap/OpenDRIVE/NCAP/X-Intersection_NCAP.xodr"


def supports_basic_junction(prompt):
    """Match requests that delegate the choice of intersection test."""
    text = " ".join(prompt.lower().strip(" .!?\n").split())
    return text.removeprefix("give me ").removeprefix("any ").removeprefix("a ") in {
        f"{kind} for {article}{layout}"
        for kind in ("scenario", "test scenario")
        for article in ("", "a ", "an ")
        for layout in ("junction", "intersection", "junction/intersection")
    }


def supports_lead_and_cross_traffic(prompt):
    """Recognize the two independent traffic roles on a basic intersection."""
    text = " ".join(prompt.lower().split())
    return (
        re.search(r"\b(junction|intersection)\b", text)
        and re.search(r"\b(?:2|two)\s+traffic cars\b", text)
        and re.search(r"\bin front of ego\b.*\bsame lane\b", text)
        and re.search(r"\b(?:cross|crosses|across|crossing)\b.*\bfrom the left\b", text)
        and not re.search(
            r"\b(signal|traffic lights?|turns?|pedestrians?|roundabout|stop sign)\b|\d+(?:\.\d+)?\s*(?:km/h|kph|m/s|meters?|seconds?)\b",
            text,
        )
    )


def render_basic_junction(lead_and_cross=False):
    """Run two perpendicular straight-through routes with staggered arrivals."""
    traffic = [Vehicle(lane=1, gap_m=30, speed_kmh=25)]
    routes = [("Ego", 0, 2, 220, 40, -1), ("Traffic1", 3, 1, 202, 210, 1)]
    if lead_and_cross:
        traffic.insert(0, Vehicle(lane=1, gap_m=18, speed_kmh=30))
        routes[1:] = [("Traffic1", 0, 2, 238, 60, -1), ("Traffic2", 1, 3, 180, 190, 1)]
    xosc, _ = render_scene(Scene(lanes=1, ego_lane=1, ego_kmh=30, traffic=traffic))
    scenario = parse(xosc)
    road = parse(MAP.read_text(encoding="utf-8-sig"))
    # This pinned map's elements validate against the supported 1.7 profile.
    road.find("header").set("revMinor", "7")
    for entity, start, end, position, destination, destination_lane in routes:
        init = scenario.find(f"Storyboard/Init/Actions/Private[@entityRef='{entity}']")
        spawn = init.find(".//LanePosition")
        spawn.set("roadId", str(start))
        spawn.set("s", str(position))
        private = add(init, "PrivateAction")
        route = add(
            add(add(private, "RoutingAction"), "AssignRouteAction"),
            "Route",
            name=f"{entity}Crossing",
            closed="false",
        )
        for segment, offset, lane in [
            (start, position, -1),
            (end, destination, destination_lane),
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
    scenario.find("Storyboard/StopTrigger//SimulationTimeCondition").set("value", "14")
    return tuple(tostring(doc, encoding="unicode", pretty_print=True) for doc in (scenario, road))


def check_junction(evidence, lead_and_cross=False):
    tracks = evidence["motion"]["tracks"]
    ego = tracks.get("Ego", [])
    traffic = tracks.get("Traffic1", [])
    if lead_and_cross:
        cross = tracks.get("Traffic2", [])
        if (
            len(tracks) == 3
            and ego
            and traffic
            and cross
            and traffic[0][1] > ego[0][1]
            and abs(traffic[0][2] - ego[0][2]) < 0.3
            and traffic[-1][1] > ego[-1][1] > 273
            and cross[0][2] > ego[0][2]
            and cross[-1][2] < -11.5
        ):
            return []
        return [
            "The trace did not confirm the same-lane lead car and the crossing from Ego's left."
        ]
    # The pinned map has eastbound and northbound exits past x=273 and y=11.5.
    if not (ego and traffic and ego[-1][1] > 273 and traffic[-1][2] > 11.5):
        return ["The trace did not show both vehicles completing their intersection crossings."]
    return []
