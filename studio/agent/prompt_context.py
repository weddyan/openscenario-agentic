# SPDX-License-Identifier: MPL-2.0

"""Turn a user brief and retrieved references into generation inputs."""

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
