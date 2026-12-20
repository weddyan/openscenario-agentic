# Troubleshooting Scenario Studio

Start with the command or run stage that failed. If generation is involved, try the [fixed cut-in](../README.md#1-verify-a-fixed-cut-in-without-a-model) first. It exercises the local schemas, simulator and trace reader independently of the model.

## Setup and retrieval

| Symptom | Check | Next step |
| --- | --- | --- |
| `scenario-studio` is missing | Run `.venv/bin/scenario-studio --help` from the repository root. | If it works, activate the environment. Otherwise run [bootstrap](install.md). |
| Bootstrap reports a Python version mismatch | Compare `.venv/bin/python -V` with the interpreter selected by `PYTHON`. | Reuse the same Python major and minor version for fixture and full setup. |
| `no such module: fts5` | Check the SQLite library linked to the active Python interpreter. | Use a Python build with SQLite FTS5 support and recreate the project environment with it. |
| `Empty corpus` | Fixture-only setup omits the stock index. Also check the working directory and `STUDIO_DATA`. | Run the [full bootstrap](install.md#install-python-dependencies-and-runtime-assets) or [import a library](../studio/retrieval/README.md#index-a-corpus). |
| Search returns no scenario or the wrong road | Compare `source`, `path`, `card.resolved_roads` and `metadata` in the [search output](cli.md#inspect-a-corpus). | Try a protocol code or a specific maneuver. Check the relative road link and reimport the complete source after editing it. |
| A new parameter field is missing | Check whether the index was migrated from old terms. | [Reimport original XML](upgrading.md#upgrade-the-built-in-index) to extract joint parameter rows. |

## Run results

| Symptom | What to do |
| --- | --- |
| The client keeps polling | Stop on `needs_input`, `failed` or `complete`. On `needs_input`, display the question and resubmit the whole revised brief. |
| Generation stops before writing XML | Check the prompt, selected planner and index. In auto mode the junction planner supports straight-through traffic. See [route limits](../studio/agent/README.md#generation-routes). |
| Model timed out or rejected a request | Check the [endpoint and model ID](configuration.md#model-endpoint) from the worker environment. An explicit `STUDIO_MODEL_URL` skips automatic Ollama startup. Check provider support for structured output. |
| Validation rejects `LogicFile` | Set the literal road reference to `road.xodr`. Validate both files together using the [standalone profile](../studio/validation/README.md#supported-profile). |
| Simulation fails | Check the selected attempt's `simulation.log` for native runs. For HTTP simulation, check simulator service logs and the [shared recording volume](../deploy/README.md). |
| The result is `review` | Read `failures` and `grade` from the evidence endpoint. Compare actor identity, signed gaps, speed and timing with the brief. If grading or analysis failed, inspect the recording directly. |
| No replay button or download | Check `replayable` and `files` in run status. A draft can contain XML without a valid recording. See [replay setup](../studio/web/README.md#replay). |

## Report a reproducible problem

Include the commit, OS and architecture, Python version, deployment mode, command, expected behavior and a minimal synthetic example. For a retrieval problem, include the expected and returned protocol or path. For a simulation mismatch, include the measured value, unit and time.

Use the [bug form](https://github.com/weddyan/openscenario-agentic/issues/new?template=bug_report.yml). Remove credentials, private prompts, identifying paths and customer data. Follow the [security policy](../SECURITY.md) for vulnerabilities.
