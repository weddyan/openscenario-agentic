# Contributing

## Where to start

| Contribution | Guide |
| --- | --- |
| Add or improve indexed scenarios and roads | [Corpus contribution](../studio/retrieval/README.md#index-a-corpus) |
| Write or process natural-language briefs | [Prompt contribution](contributing-prompts.md) |
| Extend XML validation, simulation, or evidence | [MCP service contribution](contributing-mcp.md) |

## Development checks

Contributions should include focused tests for behavior changes, update related documentation, and preserve the upstream license/attribution for any new data or code. Python is linted and format-checked with Ruff using Google-style docstrings and an 80-column limit. Shell scripts are checked with ShellCheck and format-checked with shfmt using two-space indentation. For design boundaries and extension points, start with the [agent](../studio/agent/README.md), [retrieval](../studio/retrieval/README.md), [validator](../studio/validation/README.md), and [simulation](../studio/simulation/README.md) module guides.

Run unit tests with:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Run bootstrap first so the local schemas, simulator assets, and indexed collections required by integration tests are available.

The end-to-end acceptance script requires a running web service, a working model endpoint, and the simulator assets:

```bash
.venv/bin/python scripts/acceptance.py \
  --origin http://127.0.0.1:8000 \
  --case cut-in
```

Other named cases include `bus-deceleration`, `convoy`, `open-road`, and `lead-braking`. See `scripts/acceptance.py --help` for all options.

## Contribute scenario and road data to retrieval

Follow the [corpus contribution walkthrough](../studio/retrieval/README.md#index-a-corpus) to prepare XML, write sidecar cards, import a named corpus, and verify retrieval. The [example corpus](../studio/retrieval/examples/README.md) contains a ready-to-import scenario and road.

## Contribute validation rules

Use the [XML validator guide](../studio/validation/README.md#add-project-specific-xml-rules) for structural and cross-file checks. For measured behavior, use the [MCP extension guide](contributing-mcp.md#choose-the-extension-point) to find the analyzer or acceptance-check interface.

## CI layers

The [pre-merge workflow](../.github/workflows/pre-merge.yml) runs pinned
Python and shell lint tools and an asset-free unit-test selection in
`quick`. The `test` job runs the documented fixed cut-in with pinned esmini
assets, then the full no-model regression suite. Its failure artifact contains only logs, evidence and XML for the synthetic fixed fixture.
The [real-model acceptance cases](evaluation.md#model-evaluation) run on
demand and do not gate ordinary pull requests.
