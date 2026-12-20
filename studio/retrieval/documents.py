# SPDX-License-Identifier: MPL-2.0

"""Deterministic protocol and topology documents derived from source XML."""

import re
from collections import defaultdict

from lxml import etree

from studio.validation import parse

# Glosses describe a protocol family. Instance parameters always come from XML.
GLOSS = {
    "CCRs": (
        "Stationary",
        "Car-to-car rear stationary: approach a stopped lead vehicle",
    ),
    "CCRm": (
        "Following",
        "Car-to-car rear moving: close on a slower lead vehicle",
    ),
    "CCRb": (
        "Braking",
        "Car-to-car rear braking: lead vehicle suddenly brakes, "
        "rear-end collision",
    ),
    "CCR": ("Following", "Car-to-car rear approach to a vehicle target"),
    "CCFtap": ("Turning", "Car-to-car front turn across path at a junction"),
    "CPNA": (
        "Crossing",
        "Car-to-pedestrian nearside adult crossing from the near side",
    ),
    "CPFA": (
        "Crossing",
        "Car-to-pedestrian farside adult crossing from the far side",
    ),
    "CPNC": ("Crossing", "Car-to-pedestrian nearside child crossing the road"),
    "CPNCO": (
        "Obstructed Crossing",
        "Car-to-pedestrian nearside child obstructed: pedestrian darting out "
        "from behind a parked car",
    ),
    "CPLA": (
        "Longitudinal",
        "Car-to-pedestrian longitudinal adult walking along the road",
    ),
    "CBNA": (
        "Crossing",
        "Car-to-bicyclist nearside adult: cyclist rides across the road",
    ),
    "CBFA": (
        "Crossing",
        "Car-to-bicyclist farside adult crossing on a bicycle",
    ),
    "CBNAO": (
        "Obstructed Crossing",
        "Obstructed cyclist emerges from behind a parked vehicle",
    ),
    "CBLA": ("Longitudinal", "Cyclist riding a bicycle along the road"),
    "LSS": ("LaneKeeping", "Lane support systems: lane departure"),
    "ELK": ("LaneKeeping", "Emergency lane keeping"),
    "ALKS-CutIn": (
        "CutIn",
        "Cut-in: another vehicle changes lane and merges in front of ego",
    ),
    "ALKS-CutOut": (
        "CutOut",
        "Cut-out: lead vehicle swerves out to reveal a stationary obstacle",
    ),
    "ALKS-Follow": (
        "Following",
        "Car follows a lead vehicle ahead on the highway",
    ),
}
OTHER_CODES = (
    "CCFhol CCFhos CCCscp CMCscp CMFtap CMRb CMRs CPRA "
    "CPTAfo CPTAfs CPTAno CPTAns CPTA"
).split()
CODES = {code.lower(): code for code in [*GLOSS, *OTHER_CODES]}
CODE_RE = re.compile(
    r"(?<![a-z0-9])("
    + "|".join(sorted(CODES, key=len, reverse=True))
    + r")(-\d+)?(?![a-z0-9])",
    re.I,
)


def protocol(name, header, parameters, events):
    """Identify a known protocol scenario from its source metadata."""
    for text in (
        name,
        str(parameters.get("Scenario_ID", "")),
        header,
        " ".join(events),
    ):
        match = CODE_RE.search(text)
        if match:
            return CODES[match[1].lower()] + (match[2] or "")
    text = name.lower()
    for key, code in (
        ("cut_in", "ALKS-CutIn"),
        ("cut_out", "ALKS-CutOut"),
        ("follow_lead", "ALKS-Follow"),
    ):
        if "alks" in text and key in text:
            return code
    return ""


def parameter_groups(xml):
    """Keep ordered alternatives together within each joint distribution."""
    return [
        [
            {
                a.get("parameterRef"): a.get("value")
                for a in row.findall("ParameterAssignment")
            }
            for row in distribution.findall("ParameterValueSet")
        ]
        for distribution in xml.xpath(
            "//ValueSetDistribution[ParameterValueSet]"
        )
    ]


def variations(xml):
    """Collect deterministic parameter values from a scenario variation."""
    values = defaultdict(list)
    for node in xml.xpath("//DeterministicSingleParameterDistribution"):
        key = node.get("parameterName")
        values[key].extend(node.xpath("DistributionSet/Element/@value"))
        values[key].extend(
            "..".join([r.get("lowerLimit", ""), r.get("upperLimit", "")])
            for r in node.xpath(".//Range")
        )
    for node in xml.xpath("//ParameterValueSet/ParameterAssignment"):
        values[node.get("parameterRef")].append(node.get("value"))
    return {
        k: " | ".join(dict.fromkeys(v)) for k, v in values.items() if k and v
    }


def base_scenario(xml, path, root):
    """Resolve a variation's base scenario without leaving the corpus root."""
    link = xml.find("ParameterValueDistribution/ScenarioFile")
    if link is None:
        return xml, path
    base = (path.parent / link.get("filepath", "")).resolve()
    if base.is_relative_to(root.resolve()) and base.is_file():
        return parse(base.read_text(encoding="utf-8-sig")), base
    return xml, path


def map_document(xml):
    """Describe road geometry and the scenario types it supports."""
    roads = xml.findall("road")
    sections = xml.xpath("road/lanes/laneSection")
    sides = [
        tuple(
            len(s.xpath(f"{side}/lane[@type='driving']"))
            for side in ("left", "right")
        )
        for s in sections
    ]
    lane_types = set(xml.xpath("road/lanes/laneSection/*/lane/@type"))
    geometry = {
        "line": "Straight",
        "arc": "Curve",
        "spiral": "Spiral",
        "poly3": "Polynomial",
        "paramPoly3": "ParametricPolynomial",
    }
    shapes = sorted(
        {
            geometry[n.tag]
            for n in xml.xpath("road/planView/geometry/*")
            if n.tag in geometry
        }
    )
    furniture = sorted(
        set(
            xml.xpath(
                "road/objects/object/@type|road/objects/object/@name|road/signals/signal/@name|road/signals/signal/@type"
            )
        )
    )
    types = set(xml.xpath("road/type/@type"))
    junction = bool(xml.findall("junction"))
    road_type = (
        "Junction"
        if junction
        else "Highway"
        if types & {"motorway", "highway"}
        else "Urban"
        if types
        & {
            "town",
            "townExpressway",
            "townCollector",
            "townArterial",
            "townLocal",
            "townPlayStreet",
        }
        else "Rural"
        if "rural" in types
        else "Any"
    )
    speeds = set()
    for speed in xml.xpath(
        "road/type/speed|road/lanes/laneSection/*/lane/speed"
    ):
        try:
            speed_kmh = (
                float(speed.get("max"))
                * {"m/s": 3.6, "mph": 1.609344, "km/h": 1}[
                    speed.get("unit", "m/s")
                ]
            )
            speeds.add(round(speed_kmh, 2))
        except (ValueError, TypeError, KeyError):
            continue
    crossing = any("crosswalk" in f.lower() for f in furniture)
    meta = dict(
        road_type=road_type,
        max_lanes_same_direction=max((max(s) for s in sides), default=0),
        is_bidirectional=any(min(s) > 0 for s in sides)
        or "bidirectional" in lane_types,
        has_junction=junction,
        has_crosswalk=crossing,
        has_sidewalk="sidewalk" in lane_types,
        has_parking_lane="parking" in lane_types,
        geometry_types=shapes,
        speed_limit_kmh=next(iter(speeds)) if len(speeds) == 1 else None,
    )
    directions = (
        "two-way"
        if meta["is_bidirectional"]
        else "one-way"
        if any(max(side) for side in sides)
        else "unknown direction"
    )
    connections = xml.xpath("junction/connection")
    approaches = sorted(
        {n.get("incomingRoad") for n in connections if n.get("incomingRoad")}
    )
    pairs = ", ".join(
        f"{left} left / {right} right" for left, right in sorted(set(sides))
    )
    supports = []
    if meta["max_lanes_same_direction"] >= 2:
        supports.append("lane change cut-in and overtaking")
    if junction:
        supports.append("crossing paths and turns across traffic")
    if crossing or meta["has_sidewalk"]:
        supports.append("VRU pedestrian crossings")
    if "parking" in lane_types:
        supports.append("roadside parking and potential occlusion")
    if "Straight" in shapes:
        supports.append("straight lead-vehicle following and braking")
    text = (
        f"Road Type: {road_type} | Lane Configuration: {directions}, "
        f"{pairs} driving lanes; {', '.join(sorted(lane_types))} | "
        f"Topology & Features: {len(roads)} roads, "
        f"{sum(float(r.get('length', 0)) for r in roads):g} m total; "
        f"{', '.join(shapes)}; {len(connections)} junction connections from "
        f"{len(approaches)} incoming roads; furniture {', '.join(furniture)}; "
        f"speed limits {sorted(speeds)} km/h | Supported Scenarios: "
        f"{', '.join(supports)}"
    )
    return meta, text


def document(xml, path, root, source, card, overrides):
    """Build the retrieval document payload and normalized metadata."""
    rel = path.relative_to(root).as_posix()
    repo = {
        "alks": "openMSL-ALKS",
        "ncap": "vectorgrp-NCAP",
        "sl-3-1-osc-alks-scenarios": "openMSL-ALKS",
        "OSC-NCAP-scenarios": "vectorgrp-NCAP",
    }.get(source, source)
    doc = dict(doc_id=f"{repo}/{rel}")
    metadata = dict(source_repo=repo, file_path=rel)
    if xml.tag == "OpenDRIVE":
        meta, profile = map_document(xml)
        return dict(
            **doc,
            collection="map_index",
            embedding_text=f"Map Name: {path.stem} | {profile}",
            metadata=metadata | meta,
        )
    if xml.find("Storyboard") is None:
        return None
    params = {
        n.get("name"): n.get("value")
        for n in xml.findall("ParameterDeclarations/ParameterDeclaration")
    } | overrides
    header = xml.find("FileHeader").get("description", "")
    code = protocol(
        path.stem, header, params, [e["event"] or "" for e in card["events"]]
    )
    family = re.sub(r"-\d+$", "", code)
    tags, gloss = GLOSS.get(family, ("", header))
    entities = " ".join(
        xml.xpath(
            "Entities/ScenarioObject/@name|Entities//CatalogReference/@entryName|Entities//Vehicle/@vehicleCategory|Entities//Pedestrian/@pedestrianCategory"
        )
    ).lower()
    actors = set()
    if xml.find("Entities/ScenarioObject/Pedestrian") is not None:
        actors.add("Pedestrian")
    if "ego" in entities:
        actors.add("Ego")
    for term, tag in (
        ("child", "Child"),
        ("adult", "Adult"),
        ("pedestrian", "Pedestrian"),
        ("cyclist", "Cyclist"),
        ("bicycle", "Cyclist"),
        ("scooter", "Scooter"),
        ("obstruct", "ObstructionVehicle"),
    ):
        if term in entities:
            actors.add(tag)
    if family.startswith("CP") or actors & {"Child", "Adult"}:
        actors.add("Pedestrian")
    if family.startswith("CB"):
        actors.add("Cyclist")
    if "vru" in entities or actors & {"Cyclist", "Scooter", "Pedestrian"}:
        actors.add("VRU")
    if "gvt" in entities or (
        "NCAP" in repo
        and (
            "targetvehicle" in entities.replace("_", "")
            or family.startswith("CC")
        )
    ):
        actors.update(["GVT", "TargetVehicle"])
    maneuvers = set(tags.split())
    if "brak" in path.stem.lower():
        maneuvers.add("Braking")
    if xml.find(".//LaneChangeAction") is not None:
        maneuvers.add("LaneChange")
    triggers = sorted(
        {
            n.tag
            for n in xml.xpath("//ByValueCondition/*|//EntityCondition/*")
            if isinstance(n.tag, str)
        }
    )
    roads = card["roads"]
    junction = "Turning" in maneuvers
    features = ["Junction"] if junction else []
    road_type = (
        "Highway"
        if repo == "openMSL-ALKS"
        else "Junction"
        if junction
        else "Any"
    )
    map_name = roads[0] if roads else ""
    if map_name.startswith("$"):
        map_name = str(params.get(map_name[1:], ""))
    if "straight" in map_name.lower():
        features.append("Straight")
    if "intersection" in map_name.lower():
        road_type = "Junction"
        if "Junction" not in features:
            features.append("Junction")
    actor_text = " ".join(sorted(actors))
    if "VRU" in actors:
        actor_text += " Vulnerable Road User"
    if "GVT" in actors:
        actor_text += " Global Vehicle Target, target vehicle"
    brief = (
        f"{gloss}. {header}. Participants: {', '.join(card['actors'])}. "
        f"Conditions: {', '.join(triggers)}. Maneuvers: "
        f"{', '.join(sorted(maneuvers))}."
    )
    initial = "; ".join(
        f"{actor} {' '.join(facts)}"
        for actor, facts in card["initial"].items()
        if facts
    )
    if initial:
        brief += " Initial states: " + initial
    metadata.update(
        referenced_xodr=roads[0] if roads else None,
        protocol_code=code or None,
        actor_types=sorted(actors),
        maneuver_tags=sorted(maneuvers),
        trigger_types=triggers,
        key_parameters=params,
        map_requirements=dict(
            road_type=road_type,
            min_lanes_same_direction=2
            if maneuvers & {"LaneChange", "CutIn", "CutOut"}
            else 1,
            required_features=features,
        ),
    )
    return dict(
        **doc,
        collection="scenario_index",
        embedding_text=(
            f"Protocol/Domain: {repo} | Code: {code} | Actors: {actor_text} | "
            f"Summary: {brief} {card['search_text']} | Key Parameters: "
        )
        + ", ".join(f"{k}={v}" for k, v in params.items()),
        metadata=metadata,
        payload=dict(
            xosc_template=etree.tostring(
                xml, method="c14n", with_comments=False
            ).decode()
        ),
    )
