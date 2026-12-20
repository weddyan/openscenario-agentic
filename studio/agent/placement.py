# SPDX-License-Identifier: MPL-2.0

"""Unambiguous actor-relative measurements in an English brief."""

import re
from collections import Counter

NUMBER_WORDS = {
    word: i
    for i, word in enumerate(
        "one two three four five six seven eight".split(), 1
    )
}


def explicit_gaps(prompt):
    """Extract signed metre offsets for uniquely named vehicle types."""
    parts = re.split(
        r"\.(?!\d)|[;\n]|\band\s+(?=(?:a|an|the|one)\s+(?:bus|truck|car)\b)",
        prompt.lower(),
    )
    candidates = []
    for part in parts:
        part = part.replace("ego car", "ego")
        if re.search(
            r"\b(ego (?:is )?(?:ahead|behind|trails)|when|once|until|within)\b",
            part,
        ):
            continue
        kinds = re.findall(r"\b(bus|truck|car)\b", part)
        distances = re.findall(
            r"\b(\d+(?:\.\d+)?)\s*(?:m|meters?|metres?)\b", part
        )
        if len(kinds) != 1 or len(distances) != 1:
            continue
        behind = bool(re.search(r"\b(behind|trails|trailing)\b", part))
        ahead = bool(re.search(r"\b(ahead|in front)\b", part))
        if ahead != behind:
            candidates.append(
                (kinds[0], float(distances[0]) * (-1 if behind else 1))
            )
    counts = Counter(k for k, _ in candidates)
    return {k: v for k, v in candidates if counts[k] == 1}


def named_counts(prompt):
    """Minimum counts for positively quantified traffic nouns."""
    numbers = {"a": 1, "an": 1, **NUMBER_WORDS}
    counts = {}
    pattern = (
        r"\b(" + "|".join(numbers) + r"|\d+)\s+(?:passenger\s+)?"
        r"(bus(?:es)?|trucks?|cars?)\b"
    )
    for match in re.finditer(pattern, prompt.lower()):
        if re.search(
            r"(?:ego is|without|no|not|instead of)\s+$",
            prompt[: match.start()],
            re.I,
        ):
            continue
        number, noun = match.groups()
        kind = "bus" if noun.startswith("bus") else noun.rstrip("s")
        counts[kind] = max(
            counts.get(kind, 0), numbers.get(number, 0) or int(number)
        )
    return counts


def align_positions(traffic, gaps):
    """Match unique offsets before falling back to unique category names."""
    remaining = list(traffic)
    unmatched = dict(gaps)
    for kind, gap in gaps.items():
        matches = [v for v in remaining if abs(v.gap_m) == abs(gap)]
        if (
            len(matches) == 1
            and sum(abs(g) == abs(gap) for g in gaps.values()) == 1
        ):
            actor = matches[0]
            remaining.remove(actor)
            actor.kind, actor.gap_m = kind, gap
            del unmatched[kind]
    for kind, gap in unmatched.items():
        matches = [v for v in remaining if v.kind == kind]
        if len(matches) == 1:
            matches[0].gap_m = gap


def reconcile(plan, gaps, counts):
    """Reconcile generated actors with explicit counts and signed offsets."""
    align_positions(plan.traffic, gaps)
    actual = Counter(v.kind for v in plan.traffic)
    if sum(counts.values()) == len(plan.traffic):
        missing = Counter(counts) - actual
        for actor in plan.traffic:
            if (
                actual[actor.kind] > counts.get(actor.kind, 0)
                and actor.kind not in gaps
            ):
                kind = next(k for k in missing if missing[k])
                actual[actor.kind] -= 1
                actor.kind = kind
                actual[kind] += 1
                missing[kind] -= 1

    # Small models often give several participants identical initial states.
    occupied = {(plan.ego_lane, 0)}
    for actor in sorted(plan.traffic, key=lambda a: a.kind not in gaps):
        if (actor.lane, actor.gap_m) in occupied:
            free = next(
                (
                    lane
                    for lane in range(1, plan.lanes + 1)
                    if (lane, actor.gap_m) not in occupied
                ),
                None,
            )
            if free:
                actor.lane = free
            elif actor.kind not in gaps:
                while (actor.lane, actor.gap_m) in occupied:
                    actor.gap_m += 30 if actor.gap_m >= 0 else -30
        occupied.add((actor.lane, actor.gap_m))


def braking_request(prompt):
    """Extract the side and category of an explicitly requested hard stop."""
    clause = re.search(
        r"\b(?:(left|right)(?:most)?\s+)?(car|bus|truck|vehicle)\b"
        r"(?:(?!\b(?:ego|car|bus|truck|vehicle|not|never)\b)[^.;]){0,70}?"
        r"\b(?:emergency brak|emergency break|brakes? hard|hard brak)",
        prompt.lower(),
    )
    if not clause or prompt.lower()[: clause.start()].rstrip().endswith("ego"):
        return
    return clause.groups()


def lead_braking_requirements(prompt):
    """Recognize the two-lead maneuver independently of generated actors."""
    from studio.agent.checks import Requirements

    request = braking_request(prompt)
    if not request or not request[0] or request[1] not in ("car", "vehicle"):
        return
    text = " ".join(prompt.lower().split())
    if not (
        named_counts(text) == {"car": 2}
        and re.search(
            r"\b(?:two|2) cars?\b[^.;]*\b(?:ahead of|in front of) ego\b", text
        )
        and re.search(r"\b(?:different|separate) lanes?\b", text)
    ):
        return
    minimum = re.search(
        r"\b(?:minimum|mininum|at least) (?:of )?(\d+(?:\.\d+)?)"
        r"\s*(?:km/?h|kph)\b",
        text,
    )
    return Requirements(
        behavior="lead_braking",
        braking_lead=request[0],
        minimum_initial_kmh=float(minimum[1]) if minimum else None,
    )


def braking_actor(plan, prompt):
    """Resolve an emergency stop by category and lateral order."""
    from studio.agent.highway import Action

    request = braking_request(prompt)
    if not request:
        return
    side, kind = request
    vehicles = [
        (i, v)
        for i, v in enumerate(plan.traffic, 1)
        if kind in (v.kind, "vehicle")
    ]
    if not vehicles or (not side and len(vehicles) > 1):
        return
    if side:
        vehicles.sort(key=lambda pair: pair[1].lane, reverse=side == "right")
        if len(vehicles) > 1 and vehicles[0][1].lane == vehicles[1][1].lane:
            return
    index, vehicle = vehicles[0]
    if not any(a.speed_kmh is not None for a in vehicle.actions):
        vehicle.actions.append(Action(at_s=4, speed_kmh=0))
    speed = vehicle.speed_kmh
    for action in sorted(vehicle.actions, key=lambda a: a.at_s):
        if action.speed_kmh is None:
            continue
        if speed > action.speed_kmh and action.lane is None:
            action.duration_s = min(
                action.duration_s, (speed - action.speed_kmh) / 3.6 / 7
            )
            break
        speed = action.speed_kmh
    return f"Traffic{index}"


def apply_speed_targets(plan, prompt):
    """Bind explicit timed speed targets to uniquely identified subjects."""
    from studio.agent.highway import Action

    for clause in re.split(r"\.(?!\d)|[;\n]", prompt.lower()):
        subject = re.match(
            r"\s*(?:(?:a|the|one)\s+)?(ego|car|bus|truck)\b", clause
        )
        if not subject or re.search(
            r"\b(when|once|unless|if|until|not)\b", clause
        ):
            continue
        kind = subject[1]
        rest = clause[subject.end() :]
        if re.search(r"\b(car|bus|truck)\b", rest):
            continue
        times = re.findall(
            r"\b(?:at|after)\s+(\d+(?:\.\d+)?)\s*(?:s|seconds?)\b", rest
        )
        targets = re.findall(r"\bto\s+(\d+(?:\.\d+)?)\s*(?:km/?h|kph)\b", rest)
        if len(times) != 1 or len(targets) != 1:
            continue
        at, target = float(times[0]), float(targets[0])
        if kind == "ego":
            actions = plan.ego_actions
        else:
            matches = [v for v in plan.traffic if v.kind == kind]
            if len(matches) != 1:
                continue
            actions = matches[0].actions
        new = Action(at_s=at, speed_kmh=target)
        for action in actions:
            if action.within_m is None and (
                action.at_s == at
                or (action.speed_kmh == target and action.lane is None)
            ):
                action.at_s, action.speed_kmh = new.at_s, new.speed_kmh
                break
        else:
            actions.append(new)


def apply_cut_in_lanes(plan, prompt):
    """Enforce an explicit merge from a named side into the middle lane."""
    from studio.agent.highway import Action

    merge = re.search(
        r"\b(a|the) (car|bus|truck)\b[^.;]*?\bin (?:the )?(left|right) lane"
        r"\s+merges? into (?:the )?middle lane"
        r"(?: after (\d+(?:\.\d+)?) seconds?)?",
        prompt.lower(),
    )
    if not merge or not re.search(r"\bego\b[^.;]*\bmiddle lane", prompt, re.I):
        return None
    _, kind, side, timing = merge.groups()
    if plan is not None:
        matches = [actor for actor in plan.traffic if actor.kind == kind]
        if len(matches) != 1:
            raise ValueError(
                f"Provide one identifiable {kind} for the requested cut-in"
            )
        if "three-lane" in prompt.lower():
            plan.lanes = 3
        if plan.lanes < 3:
            raise ValueError(
                "A middle-lane cut-in requires at least three lanes"
            )
        middle = (plan.lanes + 1) // 2
        plan.ego_lane = middle
        actor = matches[0]
        actor.lane = middle + (1 if side == "right" else -1)
        action = next(
            (action for action in actor.actions if action.lane is not None),
            None,
        )
        if action is None:
            action = Action(at_s=float(timing or 5))
            actor.actions.append(action)
        action.lane = middle
        if timing is not None:
            action.at_s = float(timing)
    return side, kind, float(timing) if timing is not None else None
