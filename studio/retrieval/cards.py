# SPDX-License-Identifier: MPL-2.0

"""Extract references without inferring simulator verification."""

import hashlib
from pathlib import Path

import yaml
from lxml.etree import tostring
from pydantic import BaseModel, Field


class Annotation(BaseModel, extra="forbid"):
    """Contributor-supplied metadata and evidence for a source document."""

    id: str | None = None
    source: str = ""
    standard: str = ""
    search_text: str = ""
    actor: str = ""
    initial_relation: str = ""
    target: str = ""
    trigger_meaning: str = ""
    example_parameters: dict[str, str | float] = Field(default_factory=dict)
    symbols: list[str] = Field(default_factory=list)
    verified_on: str | None = None
    evidence: str | None = None


def describe(node):
    """Summarize an XML node's name and attributes."""
    return (
        node.tag
        + " "
        + " ".join(f"{key}={value}" for key, value in node.attrib.items())
    )


def make_card(xml, path, source, rel):
    """Extract retrieval metadata and a compact XML excerpt."""
    header = xml.find("FileHeader" if xml.tag == "OpenSCENARIO" else "header")
    version = (
        ""
        if header is None
        else f"{header.get('revMajor')}.{header.get('revMinor')}"
    )
    sidecar = Path(str(path) + ".yaml")
    annotation = (
        Annotation.model_validate(yaml.safe_load(sidecar.read_text()) or {})
        if sidecar.exists()
        else Annotation()
    )
    card = annotation.model_dump()
    card.update(
        declared_source=annotation.source,
        declared_standard=annotation.standard,
        id=annotation.id
        or hashlib.sha256(f"{source}/{rel}".encode()).hexdigest()[:16],
        source=f"{source}/{rel}",
        standard=f"{xml.tag} {version}".strip(),
        digest=hashlib.sha256(path.read_bytes()).hexdigest(),
        actors=xml.xpath("Entities/ScenarioObject/@name"),
        roads=xml.xpath("RoadNetwork/LogicFile/@filepath"),
        symbols=sorted(
            set(annotation.symbols)
            | {
                n.tag
                for n in xml.iter()
                if isinstance(n.tag, str)
                and n.tag.endswith(
                    (
                        "Action",
                        "Condition",
                        "Position",
                        "TargetLane",
                        "TargetSpeed",
                    )
                )
            }
        ),
    )
    if bool(annotation.verified_on) != bool(annotation.evidence):
        raise ValueError(
            f"{sidecar}: verified_on and evidence must be supplied together"
        )
    card["verification"] = (
        "contributor-reported" if annotation.evidence else "unverified"
    )
    params = {
        p.get("name"): p.get("value")
        for p in xml.findall("ParameterDeclarations/ParameterDeclaration")
    }
    card["example_parameters"] = {**params, **annotation.example_parameters}
    card["initial"] = {
        p.get("entityRef"): [
            describe(n) for n in p.xpath(".//Position/*|.//SpeedActionTarget/*")
        ]
        for p in xml.xpath("Storyboard/Init/Actions/Private")
    }
    events = []
    for group in xml.xpath("//ManeuverGroup"):
        actors = group.xpath("Actors/EntityRef/@entityRef")
        for event in group.xpath(".//Event"):
            triggers = [
                describe(n)
                for n in event.xpath(
                    "StartTrigger//ByValueCondition/*|StartTrigger//EntityCondition/*"
                )
            ]
            actions = [
                n
                for n in event.xpath("Action//*")
                if isinstance(n.tag, str) and n.attrib
            ]
            events.append(
                {
                    "actors": actors,
                    "event": event.get("name"),
                    "trigger": triggers,
                    "targets": [describe(n) for n in actions[:10]],
                }
            )
    card["events"] = events
    card["road_geometry"] = sorted(
        {
            n.tag
            for n in xml.xpath("road/planView/geometry/*")
            if isinstance(n.tag, str)
        }
    )
    card["junctions"] = len(xml.findall("junction"))
    snippets = xml.xpath(
        "//Event/Action/*|//Event/StartTrigger|//laneSection|//CatalogReference"
    )
    excerpt = "\n".join(
        tostring(n, encoding="unicode")[:800] for n in snippets[:8]
    )
    return card, excerpt


def reference(hit, prompt=""):
    """Bound prompt size while retaining identity and trigger semantics."""
    card = hit.get("card") or {}
    context = {
        k: str(card[k])[:240]
        for k in (
            "id",
            "standard",
            "verification",
            "verified_on",
            "evidence",
            "actor",
            "initial_relation",
            "trigger_meaning",
            "target",
            "search_text",
        )
        if card.get(k)
    }
    if hit.get("profile"):
        context["profile"] = hit["profile"][:700]
    context["source"] = f"{hit['source']}/{hit['path']}"
    from studio.retrieval import tokens

    query = set(tokens(prompt))

    def overlap(item):
        return len(query.intersection(tokens(str(item))))

    if card.get("events"):
        context["event"] = str(max(card["events"], key=overlap))[:400]
    for key in ("symbols", "road_geometry"):
        if card.get(key):
            context[key] = sorted(card[key], key=overlap, reverse=True)[:8]
    if rows := card.get("joint_parameter_rows"):
        row = max(rows, key=overlap)
        if len(str(row)) <= 400:
            context["joint_parameter_example"] = row
    elif card.get("example_parameters"):
        context["parameters"] = str(card["example_parameters"])[:180]
    if card.get("initial"):
        context["initial"] = str(card["initial"])[:200]
    return context
