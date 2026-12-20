# Scenario Studio v0.2.0 — Better scenario retrieval and clearer feedback

Scenario Studio now asks for clarification on selected ambiguous requests, retrieves more relevant driving examples, and uses measured actor behavior to guide repairs. If you automate generation, **update your client to handle `needs_input` before upgrading**.

## Highlights

- **Clarification before generation.** Try “Emergency braking” or “急刹车”. Studio asks whether Ego or the lead vehicle should brake before calling a model or running a simulation. Submit the full revised brief to start a new run.
- **More relevant examples.** The SQLite retriever combines BM25, normalized sparse term vectors and maneuver metadata. It recognizes selected Chinese traffic phrases, prioritizes junction topology when requested and reduces repeated parameter variations in search results.
- **More faithful XML references.** When a template exceeds the prompt budget, Studio prioritizes a complete event so its actions stay with their trigger. The importer also preserves correlated parameter values as rows.
- **Stronger behavior checks.** Studio recognizes written lane counts and checks which of two lead cars brakes in supported scenarios. A high model score cannot override a failed check. If grading times out, a recording with fewer failed checks can still be retained for review.
- **Clearer planner limits.** Auto mode detects explicit unsupported junction turns earlier. The typed junction planner still supports straight-through traffic only.

## Upgrading from v0.1.0

| Interface | What to change |
| --- | --- |
| HTTP API | Stop polling on `complete`, `failed` or `needs_input`. For `needs_input`, display `summary` and submit a new request with the complete revised prompt and options. |
| CLI | `generate` exits with code 2 and a JSON `question` when clarification is needed. Check `stage` because command syntax errors can also exit 2. |
| SQLite | Back up the data directory before first use. The index migrates automatically from schema 3 to 5. Reimport custom XML sources to populate joint parameter groups. Refresh any caches that use the old hashed vector keys. |
| Search | A query can return only a map or an empty list. Check the returned paths before selecting a scenario. |

See the [upgrade and rollback guide](https://github.com/weddyan/openscenario-agentic/blob/v0.2.0/docs/upgrading.md) and [HTTP client example](https://github.com/weddyan/openscenario-agentic/blob/v0.2.0/studio/web/README.md#submit-and-poll-a-run).

## Try it without a model

After installing the [native prerequisites](https://github.com/weddyan/openscenario-agentic/blob/v0.2.0/docs/install.md#native-prerequisites), run these commands from the repository root. Full bootstrap downloads the pinned simulator and stock corpora. Use a fresh output directory for the fixed cut-in.

```bash
PYTHON=python3.12 bash scripts/bootstrap.sh
.venv/bin/scenario-studio search "前车突然急刹"
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/cut-in-v020
```

The search shows the selected scenario and road references. The acceptance command independently verifies a shipped cut-in using esmini and OSI GroundTruth.

## Verification and scope

All 46 model-free regression tests and the fixed cut-in passed locally on Apple Silicon macOS with Python 3.12.16 and esmini 3.12.2. The standalone profile remains OpenSCENARIO XML 1.2 or 1.3 with OpenDRIVE 1.7. Chinese support covers selected phrases. Live-model generation accuracy was not re-evaluated for this release.

[Documentation](https://github.com/weddyan/openscenario-agentic/blob/v0.2.0/docs/README.md) · [Evaluation](https://github.com/weddyan/openscenario-agentic/blob/v0.2.0/docs/evaluation.md) · [Full changelog](https://github.com/weddyan/openscenario-agentic/compare/v0.1.0...v0.2.0)
