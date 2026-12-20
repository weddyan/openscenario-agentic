# SPDX-License-Identifier: MPL-2.0

"""Bind explicit road dimensions and minimum runtime to the scene and trace."""

import re
from dataclasses import dataclass

from studio.agent.placement import NUMBER_WORDS


def lane_count(match):
    """Read the numeric or written lane count from a matched phrase."""
    value = match[1].lower()
    return int(value) if value.isdigit() else NUMBER_WORDS[value]


@dataclass(frozen=True)
class RoadRequirements:
    """Road and runtime constraints read independently of the model plan."""

    lanes_per_direction: int | None = None
    minimum_duration_s: float | None = None

    @classmethod
    def from_prompt(cls, prompt):
        """Read explicit lane counts and minimum simulation durations."""
        number = r"(\d+|" + "|".join(NUMBER_WORDS) + ")"
        directional = re.search(
            rf"\b{number}\s+(?:driving\s+)?lanes?\s+"
            r"(?:in each|per) direction\b",
            prompt,
            re.I,
        )
        total = re.search(
            r"\b(?:totally|in total|a total of|total)\s+"
            rf"{number}\s+(?:driving\s+)?lanes?\b",
            prompt,
            re.I,
        )
        minimum = re.search(
            r"\b(?:scenario|simulation|test)\b[^.!?\n]*?"
            r"\b(?:at least|minimum of)\s+"
            r"(\d+(?:\.\d+)?)\s*(?:s|seconds?)\b",
            prompt,
            re.I,
        )
        lanes = lane_count(directional) if directional else None
        if lanes is not None and total and lane_count(total) != 2 * lanes:
            raise ValueError("The per-direction and total lane counts disagree")
        return cls(lanes, float(minimum[1]) if minimum else None)

    def apply(self, plan, prompt):
        """Bind the lane count and unambiguous named lanes."""
        if self.lanes_per_direction is None:
            return
        if not 1 <= self.lanes_per_direction <= 8:
            raise ValueError(
                "The straight-road builder supports 1–8 lanes per direction"
            )
        plan.lanes = self.lanes_per_direction
        positions = {"left": 1, "right": plan.lanes}
        if plan.lanes % 2:
            positions["middle"] = (plan.lanes + 1) // 2

        def named_lane(subject):
            match = re.search(
                rf"\b{subject}\b[^.;]*?\bin (?:the )?"
                r"(left|middle|right) lane\b",
                prompt,
                re.I,
            )
            return positions.get(match[1].lower()) if match else None

        if ego_lane := named_lane(r"ego\s+(?:drives|stays|travels|is)"):
            plan.ego_lane = ego_lane
        for kind in {actor.kind for actor in plan.traffic}:
            actors = [actor for actor in plan.traffic if actor.kind == kind]
            if len(actors) == 1 and (
                lane := named_lane(rf"(?:a|the|one)\s+{kind}")
            ):
                actors[0].lane = lane

    def check(self, evidence):
        """Check road and duration against the actual brief."""
        failures = []
        if self.lanes_per_direction is not None:
            sections = evidence["road_sections"]
            if not sections or any(
                section["left"] != self.lanes_per_direction
                or section["right"] != self.lanes_per_direction
                for section in sections
            ):
                failures.append(
                    f"Expected {self.lanes_per_direction} driving lanes "
                    "in each direction"
                )
        if self.minimum_duration_s is not None:
            duration = evidence["motion"].get("duration_s", 0)
            if duration + 1e-6 < self.minimum_duration_s:
                failures.append(
                    f"Simulation lasted {duration:g} s. "
                    f"Requested at least {self.minimum_duration_s:g} s"
                )
        return failures
