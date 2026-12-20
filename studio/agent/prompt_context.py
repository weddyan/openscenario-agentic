# SPDX-License-Identifier: MPL-2.0

"""Turn a user brief and retrieved references into generation inputs."""

import re
from dataclasses import dataclass

from studio.agent.placement import explicit_gaps, named_counts
from studio.agent.road_requirements import RoadRequirements
from studio.retrieval import RetrievalHit
from studio.retrieval.cards import reference


@dataclass
class PromptContext:
    """Model inputs and deterministic constraints shared across attempts."""

    payload: dict
    road_requirements: RoadRequirements
    requested_gaps: dict
    minimum_traffic_by_kind: dict


def prepare_prompt(
    prompt: str, references: list[RetrievalHit]
) -> PromptContext:
    """Preserve the brief and add bounded examples and explicit constraints."""
    road = RoadRequirements.from_prompt(prompt)
    gaps = explicit_gaps(prompt)
    counts = named_counts(prompt)
    return PromptContext(
        payload={
            "request": prompt,
            "examples": [reference(hit, prompt) for hit in references],
            "road_requirements": {
                "lanes_per_direction": road.lanes_per_direction,
                "minimum_duration_s": road.minimum_duration_s,
            },
            "explicit_signed_offsets_m": gaps,
            "minimum_traffic_by_kind": counts,
        },
        road_requirements=road,
        requested_gaps=gaps,
        minimum_traffic_by_kind=counts,
    )


def clarification(prompt: str) -> str | None:
    """Ask one question only for recognized missing or ambiguous intent."""
    brief = " ".join(prompt.lower().split()).strip(" .!?。！？")
    if re.fullmatch(
        r"(?:请)?(?:帮我|给我|给我来)?(?:生成|创建|设计|模拟|来)?"
        r"(?:一个|个)?(?:比较|很)?(?:危险|复杂|简单|高速公路|高速|城市)?"
        r"(?:的)?(?:交通|驾驶|测试|仿真)?场景",
        brief,
    ):
        return "你希望发生什么？例如前车急刹、相邻车辆切入，或行人横穿。"
    if re.fullmatch(
        r"(?:(?:please )?(?:make|generate|create|simulate|give me) )?"
        r"(?:(?:a|an) )?(?:(?:dangerous|complex|simple|highway|urban) )?"
        r"(?:(?:traffic|driving|test) )?scenario",
        brief,
    ):
        return "What should happen, e.g. lead braking, a cut-in or a crossing?"
    if re.fullmatch(r"(?:模拟|生成|来个)?(?:紧急制动|急刹车?)(?:场景)?", brief):
        return "需要急刹的是自车还是前车？"
    if re.fullmatch(r"(?:hard|emergency) brak(?:e|ing)(?: scenario)?", brief):
        return "Should Ego brake or should the lead vehicle brake?"
    return None
