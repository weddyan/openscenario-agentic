# Verification and model evaluation

## Reproduce the fixed fixture

From the repository root, after [fixture-only bootstrap](install.md#install-the-fixed-example):

```bash
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/fixed-cut-in
.venv/bin/scenario-studio analyze .studio/fixed-cut-in/trace.osi .studio/fixed-cut-in/road.xodr
```

The acceptance command validates the shipped XML pair and checks it against the [expected behavior and tolerances](../README.md#1-verify-a-fixed-cut-in-without-a-model). The separate CLI invocation independently reads the recorded OSI and road again. Neither command needs a model. Inspect `simulation.log` for esmini diagnostics and `evidence.json` for individual measurements if acceptance fails.

The fixture car starts and finishes at 92 km/h. The default generated [cut-in brief](../examples/cut-in.txt) starts both cars at 100 km/h and asks the traffic car to slow slightly. They have separate acceptance criteria.

## Retrieval regression

After a full bootstrap, run the ranking checks with the pinned corpora.

```bash
.venv/bin/python -m unittest discover -s tests -p test_retrieval.py -v
```

The [test](../tests/test_retrieval.py) builds a temporary index from both stock corpora. It skips this check if either corpus directory is absent.

| Query set | What is checked |
| --- | --- |
| Seven stock briefs and protocol codes | Top scenario family, linked map, source and junction topology |
| Twelve English and Chinese development queries | Top protocol family and selected braking distinctions |
| Four additional paraphrases | Maneuver tags for following, longitudinal motion, obstruction and cut-in |

These examples informed tuning. They cannot estimate held-out accuracy. A retrieval match also does not establish that the planner supports a maneuver.

## Model evaluation

Start the [native workspace](install.md#start-the-native-web-workspace). The model evaluation is opt-in and runs separately from PR checks:

```bash
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case cut-in
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case lead-braking
```

Use synthetic or redacted briefs. The runner downloads the selected result and independently reads its XML and OSI trace. A Studio result marked ready for review does not itself meet the behavioral acceptance criteria.

## Verification matrix

The table records local observations for specific revisions. Check the [pre-merge workflow runs](https://github.com/weddyan/openscenario-agentic/actions/workflows/pre-merge.yml) for the status of a particular commit. The [developer guide](contributing.md#development-checks) lists the reproduction commands.

| Revision | Environment | Observed result |
| --- | --- | --- |
| [PR #9 merge](https://github.com/weddyan/openscenario-agentic/pull/9) | macOS arm64, Python 3.12.16, esmini 3.12.2 | All 46 model-free tests passed. The fixed fixture passed and its trace was read back separately. |
| v0.1.0 verification | macOS 27.2.1 arm64, Python 3.12.16, esmini 3.12.2 | Clean full and fixture-only bootstraps, local wheel build, fixed fixture and 35 tests passed. |
| v0.1.0 verification | Debian 12.15 arm64 container, x86-64 esmini under QEMU, Python 3.12.16 | Fixed fixture and 35 tests passed using the local project image. |

The fixed cut-in measured Ego at **100 km/h**, the right-side car starting **100 m** ahead at **92 km/h**, measured onset at **5.35 s**, entry into Ego's lane at **6.60 s** and duration **13.05 s**. Lateral motion becomes measurable after the configured 5 s action trigger.

The workflow defines Linux x86-64 and macOS arm64 jobs. The local results above do not establish native Linux ARM64, Intel macOS, Windows or managed Kubernetes support.

## Model evaluation results

These historical v0.1.0 results predate the retrieval and planner changes in [PR #9](https://github.com/weddyan/openscenario-agentic/pull/9). The model-free checks above do not establish current live-model performance.

One run per brief on macOS arm64 with Python 3.12.16, Ollama 0.40.22, `qwen2.5-coder:3b` (digest prefix `f72c60cabf62`) and esmini v3.12.2. The default attempt budget was three. Retries are the final attempt number minus one in the run's `status.json`.

| Acceptance case | XML validity | Simulation completed | Behavioral or expected-rejection check | Retries |
| --- | --- | --- | --- | --- |
| `cut-in` | Pass | Yes | Pass. Independent OSI readback matched the brief. | 0 |
| `lead-braking` | Pass | Yes | Fail. The retained trace had no qualifying left-lead emergency braking. Studio returned the recording for review. | 2 |
| `junction-turn` | Not reached | No | Fail. The turn and signal request produced no scene, but the model returned an invalid approach/gap combination instead of an explicit unsupported-constraint result. | 2 |

Run the third case with:

```bash
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case junction-turn
```

These are individual observations, not estimates of model reliability.

For historical CI diagnostics and the original release checklist, see the [v0.1.0 evaluation notes](https://github.com/weddyan/openscenario-agentic/blob/v0.1.0/docs/evaluation.md). Review [distribution boundaries](../THIRD_PARTY_NOTICES.md#release-distribution-boundaries) before publishing images.

## Reporting a new evaluation

Record the Git commit, corpus revisions, OS and architecture, Python and simulator versions, model identifier and digest when available, attempt budget and exact synthetic brief. Report XML validity, simulation completion, measured behavior, requests for clarification and unsupported requests separately. Include failures and timeouts in the totals.

For retrieval comparisons, isolate related parameter variations by base template and keep evaluation queries separate from tuning examples. For model comparisons, hold the corpus, checks and retry budget fixed. Share redacted summaries in place of raw model messages or private run data.
