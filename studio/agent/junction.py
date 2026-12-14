"""Compose a crossing-traffic test on the pinned NCAP intersection map."""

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


def render_basic_junction():
    """Run two perpendicular straight-through routes with staggered arrivals."""
    xosc, _ = render_scene(
        Scene(lanes=1, ego_lane=1, ego_kmh=30, traffic=[Vehicle(lane=1, gap_m=30, speed_kmh=25)])
    )
    scenario = parse(xosc)
    road = parse(MAP.read_text(encoding="utf-8-sig"))
    # This pinned map's elements validate against the supported 1.7 profile.
    road.find("header").set("revMinor", "7")
    for entity, start, end, position, destination_lane in [
        ("Ego", 0, 2, 220, -1),
        ("Traffic1", 3, 1, 202, 1),
    ]:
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
            (end, 40 if end == 2 else 210, destination_lane),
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


def check_junction(evidence):
    tracks = evidence["motion"]["tracks"]
    ego = tracks.get("Ego", [])
    traffic = tracks.get("Traffic1", [])
    # The pinned map has eastbound and northbound exits past x=273 and y=11.5.
    if not (ego and traffic and ego[-1][1] > 273 and traffic[-1][2] > 11.5):
        return ["The trace did not show both vehicles completing their intersection crossings."]
    return []
