"""Validate the supported standalone XML profile before native execution."""

from functools import lru_cache
from importlib.metadata import entry_points

from lxml import etree

from studio.settings import SCHEMAS


def parse(xml):
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    root = etree.fromstring(xml.encode(), parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError("DOCTYPE is outside the standalone profile")
    return root


@lru_cache
def schema(path):
    return etree.XMLSchema(etree.parse(str(SCHEMAS / path)))


def validate(xosc: str, xodr: str) -> dict:
    scenario, road = parse(xosc), parse(xodr)
    schema("OpenSCENARIOv1.2.xsd").assertValid(scenario)
    schema("OpenDRIVE_1.7/localSchema/opendrive_17_core.xsd").assertValid(road)
    for header, minor in [(scenario.find("FileHeader"), 2), (road.find("header"), 7)]:
        if (int(header.get("revMajor")), int(header.get("revMinor"))) != (1, minor):
            raise ValueError(f"Expected version 1.{minor}")
    if scenario.xpath("RoadNetwork/LogicFile/@filepath") != ["road.xodr"]:
        raise ValueError("LogicFile must point to road.xodr")
    # Keep generated bundles self-contained. The native runner must never load
    # scripts, external controllers, catalogs or model paths from model output.
    forbidden = {
        "CustomCommandAction",
        "UserDefinedAction",
        "Controller",
        "CatalogReference",
        "Directory",
        "File",
        "SceneGraphFile",
        "ParameterValueDistribution",
        "ExternalObjectReference",
        "AssignControllerAction",
        "TrafficSourceAction",
        "TrafficSwarmAction",
        "CustomContent",
        "VariableDeclaration",
        "Property",
        "UserDefinedValueCondition",
    }
    for root in (scenario, road):
        for node in root.iter():
            if node.tag in forbidden:
                raise ValueError(f"Unsupported standalone element {node.tag}")
            for key, value in node.attrib.items():
                if key.lower() in {
                    "filepath",
                    "file",
                    "filename",
                    "modelfile",
                    "path",
                    "url",
                } and not (node.tag == "LogicFile" and key == "filepath" and value == "road.xodr"):
                    raise ValueError(f"External resource in {node.tag}.{key}")
    names = scenario.xpath("Entities/ScenarioObject/@name")
    if not names or names[0].lower() != "ego" or len(names) != len(set(names)):
        raise ValueError("Declare Ego first and use unique entity names")
    if set(scenario.xpath("//@entityRef")) - set(names):
        raise ValueError("Unknown entity reference")
    roads = set(road.xpath("road/@id"))
    if set(scenario.xpath("//LanePosition/@roadId")) - roads:
        raise ValueError("Unknown road reference")
    if scenario.find("Storyboard/StopTrigger/ConditionGroup") is None:
        raise ValueError("A finite storyboard stop condition is required")
    for plugin in entry_points(group="scenario_studio.xml_checks"):
        plugin.load()(scenario, road)
    return {"OpenSCENARIO": "1.2", "OpenDRIVE": "1.7"}
