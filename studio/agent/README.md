# Generation agent

The agent coordinates retrieval, model generation, validation, simulation, evidence checks, and repair. The CLI and web worker use the same agent and store each run under `STUDIO_DATA/runs/<run-id>/`.

## Code boundaries

| Module | Responsibility |
| --- | --- |
| [`pipeline.py`](pipeline.py) | Route selection, attempts, validation, and ranking results |
| [`prompt_context.py`](prompt_context.py) | Original brief, compact references, and explicit constraints |
| [`mcp_client.py`](mcp_client.py) | Service protocol and stdio/HTTP transports |
| [`run_store.py`](run_store.py) | Run creation and atomic status writes |

Web and CLI callers can import `generate` and `new_run` from `studio.agent`.
See [Prompt contribution](../../docs/contributing-prompts.md) and
[MCP service contribution](../../docs/contributing-mcp.md) for examples.

## Run lifecycle

The agent checks for [recognized ambiguities](../../docs/contributing-prompts.md#handle-an-ambiguous-request) first. A run ending in `needs_input` has no generation attempts. Submit the revised brief as a new run.

For a supported brief the agent retrieves references once. Repairs repeat generation through assessment with the same references.

1. Selects a typed planner or full-XML route. Explicit junction commands such as “Ego must turn left” stop here in auto mode because the junction planner only supports straight routes.
2. Retrieves scenario examples and a road, then builds the prompt from the brief and available references.
3. Writes `scenario.xosc` and `road.xodr` into the attempt directory.
4. Calls the validator and simulator through MCP. Native uses stdio, and Kubernetes uses independent HTTP services.
5. Compares measured OSI evidence with the plan and explicit requirements.
6. If needed, feeds actionable diagnostics into another attempt, subject to the configured attempt budget.

Repair includes measured actor data and duration when available. Full-XML attempts reuse the selected XML references while refreshing schema hints from the latest error. If grading fails, a runnable attempt with fewer failed checks takes priority over an earlier scored attempt. It remains available for review without a score.

The run directory retains the files for each attempt. A completed simulation remains available for inspection even if a later repair or model assessment does not succeed. Treat any draft that did not pass validation and simulation as unvalidated.

## Generation routes

### Typed scenes

The highway composer represents `Ego` and `Traffic1` through `Traffic16`. Lane 1 is the leftmost lane. Vehicles have an initial lane, speed, and signed longitudinal gap; a positive gap places a vehicle ahead of Ego. Timed actions can change speed, lane, or both. An action can also specify `within_m` and a relative actor, so that its trigger depends on a measured separation as well as its scheduled time.

Typed scenes are compiled to self-contained XML on the supported straight road. The simulator evidence is compared against the plan, including initial placement, speed, actor type, lane, action timing, and action endpoints.

In auto mode, a separate junction plan can compile supported straight-through traffic on the pinned Vector NCAP intersection map. The planner reports unsupported requests such as traffic lights, turns, pedestrians, or timed junction actions rather than treating them as implemented. Use full-XML mode for other topologies, while accounting for the validator profile and simulator's feature coverage.

### Full XML

Full-XML generation asks the model to author both documents. Use it for road layouts and actions that do not fit the typed representation:

```bash
scenario-studio generate "Describe the complete scenario" --mode xml
```

The route still uses the normal validation, simulation, and evidence pipeline. Its coverage depends on the selected model, the validator's standalone profile, and the simulator. Inspect the returned artifacts for important behaviors.

## Requirements and acceptance checks

[`checks.py`](checks.py) defines explicit measurable requirements and compares them to simulation evidence. New measurements should be implemented in the [simulation analyzer](../simulation/README.md); add a hard check here when the measured behavior must gate acceptance.

The agent recognizes written lane counts from one to eight per direction. For a brief specifying two cars ahead in different lanes and a hard stop by the left or right car, it checks the observed lead positions, braking side and any recognized minimum speed independently of the model's plan. These checks cover the bundled English briefs. Other phrasings may still require manual review.

Additional project checks can be registered using the `scenario_studio.checks` Python entry point group. A check receives a `Requirements` object and the complete analyzer evidence dictionary and returns a list of failed checks. An empty list means the plugin found no additional failures.

```python
def check(requirements, evidence):
    """Return actionable failures for one run."""
    if requirements.behavior == "free_drive":
        if not evidence["motion"]["free_drive"]:
            return ["Expected an Ego-only trace"]
    return []
```

Register the callable in the contributing package's `pyproject.toml`:

```toml
[project.entry-points."scenario_studio.checks"]
my_checks = "my_package.checks:check"
```

Install the package in the same environment as Scenario Studio and restart the process so its entry point is discovered. Add a focused regression test for each new acceptance rule.

## Model configuration and debugging

Model settings are read when the process starts. `STUDIO_MODEL_URL` selects the OpenAI-compatible endpoint, `STUDIO_MODEL` selects the model, and `STUDIO_API_KEY` supplies an optional credential. Set `STUDIO_JSON_MODE=object` only for providers that require JSON-object mode instead of the default structured-output mode. `STUDIO_MODEL_TIMEOUT` and `STUDIO_ATTEMPTS` control the request timeout and effective repair budget.

The web workspace can display the exact model messages recorded for a run. They may contain the original brief, retrieved excerpts, generated XML, or repair diagnostics; protect them as run data.

See [Configuration](../../docs/configuration.md) for model and timeout settings and [Installation](../../docs/install.md) for setup commands. For HTTP workflow and run-artifact behavior, see the [web workspace guide](../web/README.md).
