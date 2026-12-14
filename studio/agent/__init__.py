"""RAG, model generation, MCP validation and bounded repair."""

import asyncio
import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from studio.agent.checks import Requirements, verify, verify_plan
from studio.agent.crossing import (
    check_crossing,
    render_occluded_crossing,
    supports_occluded_crossing,
)
from studio.agent.highway import Scene, render_scene
from studio.agent.junction import (
    JunctionPlan,
    bind_junction_constraints,
    check_junction,
    render_junction,
)
from studio.agent.model import Grade, XmlPair, ask
from studio.agent.options import Options, configure
from studio.agent.placement import (
    apply_cut_in_lanes,
    apply_speed_targets,
    braking_actor,
    explicit_gaps,
    named_counts,
    reconcile,
)
from studio.agent.revision import Revision
from studio.retrieval import search, xml_reference
from studio.retrieval.cards import reference
from studio.settings import ATTEMPTS, DATA
from studio.validation import schema_hints


async def call_service(service, name, args):
    """Call a tool on a child MCP service."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.startswith(("STUDIO_", "ESMINI_")) and k != "STUDIO_API_KEY"
    }
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "studio.mcp_server", service],
        env=env,
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        result = await session.call_tool(name, args)
        if result.isError:
            raise ValueError(
                " ".join(i.text for i in result.content if hasattr(i, "text"))[
                    :4000
                ]
            )
        return result.structuredContent or json.loads(result.content[0].text)


def tool(service, name, **args):
    """Run one MCP tool call synchronously."""
    return asyncio.run(call_service(service, name, args))


def new_run(
    prompt, threshold=None, *, options=None, worker_id=None, revision=None
):
    """Create and initialize a persistent generation run."""
    if not prompt.strip() or len(prompt) > 8000:
        raise ValueError("Provide a description of 1–8000 characters")
    run = DATA / "runs" / uuid4().hex
    run.mkdir(parents=True)
    save(
        run,
        {
            "id": run.name,
            "worker_id": worker_id,
            "prompt": prompt,
            "revision": revision,
            "stage": "queued",
            "events": [],
            "options": (options or Options()).model_dump(),
        },
    )
    return run


def save(run, state):
    """Atomically persist the current run state."""
    temp = run / "status.tmp"
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temp.replace(run / "status.json")


def specificity_target(prompt):
    """Prioritize concrete quantities over exploratory details."""
    quantities = len(re.findall(r"\b\d+(?:\.\d+)?\b", prompt))
    constraints = len(
        re.findall(
            r"\b(exactly|must|minimum|maximum|at least|after|before)\b",
            prompt,
            re.I,
        )
    )
    return min(85, 40 + 8 * quantities + 6 * constraints)


def generate(run: Path):
    """Generate, validate, simulate, and assess a scenario run."""
    state = json.loads((run / "status.json").read_text())
    prompt = state["prompt"]
    options = Options.model_validate(state.get("options", {}))
    revision = state.get("revision")
    best = None
    draft_attempt = None

    def event(stage, message):
        state.update(stage=stage)
        state["events"].append(
            {
                "stage": stage,
                "message": message,
                "attempt": state.get("attempt", 0),
            }
        )
        save(run, state)

    def query(instruction, payload, output):
        def record(messages):
            state.setdefault("model_calls", []).append(
                {
                    "attempt": state["attempt"],
                    "stage": state["stage"],
                    "messages": messages,
                }
            )
            save(run, state)

        return ask(instruction, payload, output, on_messages=record)

    try:
        event("retrieve", "Finding relevant road and traffic examples")
        refs = search(revision["instruction"] if revision else prompt, limit=1)
        state["references"] = [
            {k: r[k] for k in ("path", "source")} for r in refs
        ]
        context = {
            "request": prompt,
            "examples": [reference(r, prompt) for r in refs],
        }
        if revision:
            context["revision"] = revision["instruction"]
            base_files = {
                name: (run / ("base-" + name)).read_text()
                for name in ("scenario.xosc", "road.xodr")
            }
            context["base_files"] = {
                name: xml
                if len(xml) < 16000
                else xml[:16000]
                + "\n[Excerpt. Use scoped edits to preserve the rest.]"
                for name, xml in base_files.items()
            }
        raw = (
            bool(revision)
            or options.mode == "xml"
            or bool(
                re.search(
                    r"\b(intersection|junction|roundabout|pedestrian|crosswalk|curved)\b",
                    prompt,
                    re.I,
                )
            )
        )
        crossing = (
            not revision
            and options.mode == "auto"
            and supports_occluded_crossing(prompt)
        )
        junction = (
            not revision
            and not crossing
            and options.mode == "auto"
            and bool(re.search(r"\b(intersection|junction)\b", prompt, re.I))
        )
        composed_example = crossing or junction
        requested_gaps = explicit_gaps(prompt)
        context["explicit_signed_offsets_m"] = requested_gaps
        counts = {} if revision else named_counts(prompt)
        context["minimum_traffic_by_kind"] = counts
        target = specificity_target(prompt)
        for attempt in range(1, max(1, min(ATTEMPTS, 20)) + 1):
            state["attempt"] = attempt
            directory = run / str(attempt)
            directory.mkdir()
            try:
                event("generate", "Building the road and traffic")
                braker = None
                plan = None
                junction_plan = None
                if not raw and not composed_example:
                    plan = query(
                        "Create a straight road plan for the original request. "
                        "Each non-Ego vehicle gets one traffic entry (lanes "
                        "may be shared), with signed gap_m from Ego (ahead "
                        "positive, behind negative). Lane 1 is leftmost. "
                        "Use 2 or 3 lanes "
                        "unless the request needs more. actions=[] for steady "
                        "cruising. A timed action changes only the specified "
                        "speed_kmh or lane or both. Set within_m only for an "
                        "explicit proximity trigger, relative_to Ego or "
                        "Traffic1, Traffic2 etc. Do not copy vehicles or "
                        "behaviors from examples. Resolve unspecified details "
                        "plausibly. Set needs_full_xml=true only for behavior "
                        "or geometry unrepresentable by this plan, e.g. "
                        "opposing traffic or a custom trajectory.",
                        context,
                        Scene,
                    )
                    raw = plan.needs_full_xml
                if revision:
                    changes = query(
                        "Revise the base scenario according to the latest "
                        "instruction. Preserve unrelated XML. Prefer edits: "
                        "XPath must match exactly one existing element and "
                        "attribute in the original file. Begin absolute paths "
                        "with /OpenSCENARIO or /OpenDRIVE. Use positions or "
                        "entity names to disambiguate. OpenSCENARIO speeds are "
                        "in m/s. For structural changes return the complete "
                        "changed XML document in xosc or xodr and omit edits "
                        "for that document. Omit an unchanged document. Apply "
                        "repair feedback to the same original files.",
                        context,
                        Revision,
                    )
                    xosc, xodr = changes.apply(base_files)
                    context["previous_revision"] = changes.model_dump(
                        exclude_none=True
                    )
                elif crossing:
                    xosc, xodr = render_occluded_crossing()
                elif junction:
                    junction_plan = query(
                        "Plan traffic on an unsignalized four-way junction. "
                        "Each actor drives straight through at constant speed. "
                        "Ego enters from the west and is not included in "
                        "traffic. List exactly the requested non-Ego vehicles; "
                        "use ego_approach for the same lane, left or right for "
                        "cross traffic relative to Ego. distance_m is measured "
                        "before the junction entry. gap_from_ego_m is positive "
                        "ahead and negative behind; use it only on Ego's "
                        "approach. Preserve each explicit number, role and "
                        "vehicle category. A distance, gap or speed never "
                        "implies another actor. Choose sensible speeds and "
                        "stagger unspecified arrivals. List any unsupported "
                        "requirements (turns, signals, pedestrians, "
                        "non-straight or timed maneuvers) instead of ignoring "
                        "them.",
                        context,
                        JunctionPlan,
                    )
                    context["previous_junction_plan"] = (
                        junction_plan.model_dump()
                    )
                    if junction_plan.unsupported_requirements:
                        state["diagnostic"] = (
                            "The junction planner cannot represent: "
                            + ", ".join(junction_plan.unsupported_requirements)
                        )
                        break
                    bind_junction_constraints(junction_plan, prompt)
                    xosc, xodr = render_junction(junction_plan)
                elif raw:
                    plan = None
                    words = re.findall(
                        r"[a-z]+",
                        (prompt + " " + str(context.get("repair", ""))).lower(),
                    )
                    symbols = [
                        symbol
                        for card in context["examples"]
                        for symbol in card.get("symbols", [])
                    ]
                    context["xsd_types"] = schema_hints(
                        options.version, set(words), symbols
                    )
                    context["xml_references"] = [
                        xml_reference(r, prompt) for r in refs
                    ]
                    pair = query(
                        f"Generate complete standalone OpenSCENARIO "
                        f"{options.version} and OpenDRIVE 1.7 XML. "
                        "Use the full XML vocabulary for the requested "
                        "topology, entities, triggers and actions. Declare "
                        "Ego first, inline entities, road.xodr and finite "
                        "StopTrigger. Omit controllers, scripts, external "
                        "assets and catalogs. Use the XSD type hints. "
                        "References are examples only. Address any XML or "
                        "runtime error from the last attempt.",
                        context,
                        XmlPair,
                    )
                    xosc, xodr = pair.xosc, pair.xodr
                    context["previous_xml"] = pair.model_dump()
                else:
                    reconcile(plan, requested_gaps, counts)
                    apply_cut_in_lanes(plan, prompt)
                    apply_speed_targets(plan, prompt)
                    braker = braking_actor(plan, prompt)
                    context["previous_plan"] = plan.model_dump(
                        exclude_none=True
                    )
                    xosc, xodr = render_scene(plan)
                for name, xml in [("scenario.xosc", xosc), ("road.xodr", xodr)]:
                    (directory / name).write_text(xml)
                draft_attempt = attempt
                event("validate", "Checking the generated files")
                if not revision:
                    xosc = configure(
                        xosc,
                        options,
                        prompt,
                        composed=plan is not None or composed_example,
                    )
                (directory / "scenario.xosc").write_text(xosc)
                versions = tool("validator", "validate", xosc=xosc, xodr=xodr)
                if (
                    versions.get("OpenSCENARIO", options.version)
                    != options.version
                ):
                    raise ValueError("Use the requested OpenSCENARIO version")
                event("simulate", "Running the simulation")
                observation = tool(
                    "simulator",
                    "run_trace",
                    run_id=run.name,
                    attempt=attempt,
                    prompt=prompt,
                )
                evidence = observation["evidence"]
                # Preserve runnable recordings if analysis or grading fails.
                candidate = dict(
                    selected_attempt=attempt,
                    evidence=evidence,
                    versions=versions,
                    grade=None,
                    failures=[],
                    outcome="review",
                    replayable=True,
                )
                if best is None:
                    best = candidate.copy()
                event("assess", "Comparing observed traffic with your brief")
                if evidence is None:
                    state["diagnostic"] = observation.get("analysis_error")
                    break
                failures, actors = (
                    verify_plan(plan, evidence, requested_gaps)
                    if plan
                    else ([], [])
                )
                failures.extend(
                    verify(
                        Requirements(
                            vehicle_count=len(plan.traffic) if plan else None
                        ),
                        evidence,
                    )
                )
                cut_in = None if revision else apply_cut_in_lanes(None, prompt)
                if cut_in:
                    side, kind, start = cut_in
                    failures.extend(
                        verify(
                            Requirements(
                                behavior="cut_in",
                                side=side,
                                traffic_type=kind,
                                start_s=start,
                                gap_m=requested_gaps.get(kind),
                            ),
                            evidence,
                        )
                    )
                if braker and not any(
                    a["actor"] == braker and a["hard_braking_s"] >= 0.25
                    for a in evidence["motion"]["actors"]
                ):
                    failures.append(f"{braker} did not brake hard as requested")
                for kind, count in counts.items():
                    observed = sum(
                        kind in a["type"] for a in evidence["motion"]["actors"]
                    )
                    if observed < count:
                        failures.append(
                            f"Expected {count} {kind} vehicle(s), observed "
                            f"{observed}"
                        )
                if crossing:
                    crossing_failures = check_crossing(evidence)
                    failures.extend(crossing_failures)
                    evidence["occluded_crossing"] = {
                        "observed": not crossing_failures,
                        "checks": (
                            "Ego moving, parked car stationary, pedestrian "
                            "starts beyond the parked car and traverses Ego's "
                            "lane"
                        ),
                    }
                if junction_plan is not None:
                    junction_failures, actors_by_name = check_junction(
                        junction_plan, evidence
                    )
                    failures.extend(junction_failures)
                    evidence["junction_actors"] = actors_by_name
                evidence["motion"].pop("tracks", None)
                evidence["observed_actors"] = actors
                candidate["failures"] = failures
                if best["selected_attempt"] == attempt:
                    best = candidate.copy()
                grade = query(
                    "Rate how closely the independent observations match the "
                    "original request. Return score and one short "
                    "plain-English sentence. Allow reasonable choices where "
                    "the user left details open. For a revision, prioritize "
                    "the latest requested changes. Read actor roles, speeds, "
                    "signed positions and timed maneuvers carefully. Positive "
                    "gap means ahead. Mention material mismatches.",
                    {
                        "request": prompt,
                        "revision": revision,
                        "observed": evidence,
                        "execution_discrepancies": failures,
                    },
                    Grade,
                )
                candidate.update(grade=grade.model_dump(), failures=failures)
                if not failures and grade.score >= target:
                    candidate["outcome"] = "matched"
                    best = candidate
                    break
                if best["grade"] is None or (len(failures), -grade.score) < (
                    len(best["failures"]),
                    -best["grade"]["score"],
                ):
                    best = candidate
                if crossing or (target <= 55 and not failures):
                    break
                context["repair"] = {
                    "observed": actors,
                    "issues": failures,
                    "assessment": grade.explanation,
                }
            except Exception as exc:
                context["repair"] = str(exc)[:3000]
                assessment_failed = state["stage"] == "assess"
                event("repair", context["repair"])
                if isinstance(exc, httpx.TransportError) or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and (
                        exc.response.status_code >= 500
                        or exc.response.status_code in {401, 403, 429}
                    )
                ):
                    state["model_unavailable"] = True
                    break
                if assessment_failed or crossing:
                    break
        if best:
            state.update(best)
            event("complete", "Simulation ready for review")
        else:
            state.update(
                selected_attempt=draft_attempt,
                outcome="failed",
                replayable=False,
            )
            event(
                "failed",
                "Simulation could not be completed. "
                + (
                    "Generated XML is available for inspection."
                    if draft_attempt
                    else "No files were generated."
                ),
            )
    except Exception as exc:
        state["diagnostic"] = str(exc)[:3000]
        event(
            "failed",
            "Generation could not finish. Check the model and corpus "
            "configuration and try again.",
        )
    return state
