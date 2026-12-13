"""RAG, model generation, MCP validation and bounded repair."""

import asyncio
import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from studio.agent.checks import Requirements, verify
from studio.agent.highway import Highway, LeadBraking, render
from studio.agent.model import Draft, Grade, XmlPair, ask
from studio.retrieval import search
from studio.settings import ATTEMPTS, DATA


async def call_service(service, name, args):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.startswith(("STUDIO_", "ESMINI_")) and k != "STUDIO_API_KEY"
    }
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "studio.mcp_server", service], env=env
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        result = await session.call_tool(name, args)
        if result.isError:
            raise ValueError(" ".join(i.text for i in result.content if hasattr(i, "text"))[:4000])
        return result.structuredContent or json.loads(result.content[0].text)


def tool(service, name, **args):
    return asyncio.run(call_service(service, name, args))


def new_run(prompt, threshold):
    if not 0 <= threshold <= 99 or not prompt.strip() or len(prompt) > 8000:
        raise ValueError("Provide a description (1–8000 characters) and a threshold from 0 to 99")
    run = DATA / "runs" / uuid4().hex
    run.mkdir(parents=True)
    save(
        run,
        {"id": run.name, "prompt": prompt, "threshold": threshold, "stage": "queued", "events": []},
    )
    return run


def save(run, state):
    temp = run / "status.tmp"
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temp.replace(run / "status.json")


def requirements(prompt, refs):
    # Resolve explicit relationships before examples can bias the small local model.
    words = prompt.lower()
    pair = re.search(r"\b(two|2)\s+(cars|vehicles)\b", words)
    braking_side = re.search(
        r"\b(left|right)(?:[- ]hand)?(?:most)?\s+(?:lead\s+)?(?:car|vehicle)\b", words
    )
    if (
        pair
        and braking_side
        and re.search(r"emergency\s+br(?:ak(?:e|ing)|eak)", words)
        and re.search(r"ahead|in front", words)
        and re.search(r"different lanes?|separate lanes?", words)
        and re.search(r"highway|motorway|freeway", words)
    ):
        floor = re.search(
            r"(?:minimum|mininum|at least|no less than)(?:\s+(?:speed|of))*\s+(\d+(?:\.\d+)?)\s*(?:km/?h|kph)",
            words,
        )
        return Requirements(
            simple_highway=True,
            behavior="lead_braking",
            vehicle_count=2,
            motorway=True,
            braking_lead=braking_side[1],
            minimum_initial_kmh=float(floor[1]) if floor else None,
        )
    req = ask(
        "Extract only explicit test requirements from the request. Null for unknown. vehicle_count excludes Ego. "
        "start_s means time the cut-in starts, gap_m is signed longitudinal lead. "
        "Set simple_highway true only if a straight two-way road and at most one traffic vehicle "
        "with the given behavior fully represent the request. Do not infer requirements from examples.",
        {"request": prompt, "references": refs},
        Requirements,
    )
    # Guard the common explicit maneuver against an omitted model constraint.
    if re.search(r"\bcut[ -]?in\b|\bcutting (?:in|into)\b", prompt, re.I):
        req.behavior = "cut_in"
    if req.vehicle_count is not None and req.vehicle_count > 1:
        req.simple_highway = False
    return req


def generate(run: Path):
    state = json.loads((run / "status.json").read_text())

    def event(stage, message):
        state["stage"] = stage
        state["events"].append(
            {"stage": stage, "message": message, "attempt": state.get("attempt", 0)}
        )
        save(run, state)

    try:
        prompt = state["prompt"]
        event("retrieve", "Searching scenario and road libraries")
        refs = search(prompt)
        state["references"] = [{k: r[k] for k in ("path", "source")} for r in refs]
        context = {"request": prompt, "references": refs}
        event("generate", "Extracting acceptance criteria")
        req = requirements(prompt, refs)
        state["requirements"] = context["requirements"] = req.model_dump(exclude_none=True)
        for attempt in range(1, max(1, min(ATTEMPTS, 20)) + 1):
            state["attempt"] = attempt
            directory = run / str(attempt)
            directory.mkdir()
            try:
                event("generate", "Generating scenario and road")
                if req.behavior == "lead_braking" and req.braking_lead:
                    args = ask(
                        "Choose concrete parameters for two lead cars on a highway. Both start ahead in "
                        "distinct lanes. Set side to the braking lead's side. The speed floor applies before "
                        "braking. For unspecified details choose a reasonable gap and braking time.",
                        context,
                        LeadBraking,
                    )
                    args.side = req.braking_lead
                    args.traffic_kmh = max(args.traffic_kmh, req.minimum_initial_kmh or 0)
                    draft = Draft(highway=args)
                    event(
                        "generate",
                        f"Two lead cars at {args.traffic_kmh:g} km/h, {args.gap_m:g} m ahead; "
                        f"{args.side} lead brakes after {args.start_s:g} s",
                    )
                elif req.simple_highway:
                    args = ask(
                        "Fill the straight-highway XML generator parameters from the user request. "
                        "Use slowdown_kmh=8 for a slight slowdown. Speeds are km/h. "
                        "Use the ego speed for an unspecified initial traffic speed.",
                        context,
                        Highway,
                    )
                    draft = Draft(highway=args)
                else:
                    pair = ask(
                        "Generate complete OpenSCENARIO 1.2 and OpenDRIVE 1.7 XML strings for the original "
                        "request. Declare Ego first, inline every entity, reference road.xodr and include "
                        "a finite StopTrigger. Retrieved examples provide syntax; preserve the requested "
                        "actor count and behavior. Repair any reported validation errors.",
                        context,
                        XmlPair,
                    )
                    draft = Draft(xosc=pair.xosc, xodr=pair.xodr)
                context["previous_draft"] = draft.model_dump(exclude_none=True)
                xosc, xodr = render(draft.highway) if draft.highway else (draft.xosc, draft.xodr)
                if not xosc or not xodr:
                    raise ValueError("Missing XML pair")
                for name, xml in [("scenario.xosc", xosc), ("road.xodr", xodr)]:
                    (directory / name).write_text(xml)
                event("validate", "Checking XML, ASAM schemas and references")
                state["versions"] = tool("validator", "validate", xosc=xosc, xodr=xodr)
                event("simulate", "Recording OSI ground truth and replay")
                observation = tool(
                    "simulator", "run_trace", run_id=run.name, attempt=attempt, prompt=prompt
                )
                evidence = observation["evidence"]
                event("assess", "Comparing observed motion with the request")
                failures = verify(req, evidence)
                grade = ask(
                    "Compare each explicit user requirement with measurements. Grade 95-100 when all are "
                    "demonstrated within tolerance, 81-94 for minor uncertainty, 0-80 for material "
                    "missing or contradictory evidence. Actor summaries describe non-ego traffic. Read the actual roles and maneuvers from evidence. "
                    "start_s is observed onset; entered_s is the later lane boundary crossing. "
                    "Timing tolerance is one second. A slight slowdown is a 1-15 km/h speed drop. "
                    "Lead cars are ordered by initial_lateral_m: larger means further left. A minimum speed "
                    "is a lower bound before braking. hard_braking_s measures time above 5 m/s² deceleration. "
                    "Do not invent precision constraints or penalize facts the user never requested.",
                    {
                        "request": prompt,
                        "criteria": state["requirements"],
                        "observed": evidence,
                        "deterministic_check_failures": failures,
                    },
                    Grade,
                )
                state.update(evidence=evidence, grade=grade.model_dump(), failures=failures)
                if failures or grade.score <= state["threshold"]:
                    raise ValueError(
                        f"{failures}; score {grade.score}; {grade.explanation}; observed {evidence}"
                    )
                event("complete", "Accepted")
                return state
            except Exception as exc:
                context["repair"] = str(exc)[:5000]
                event("repair", context["repair"])
        raise ValueError("Repair budget exhausted: " + context["repair"])
    except Exception as exc:
        event("failed", str(exc)[:5000])
        return state
