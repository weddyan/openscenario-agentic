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

The default SQLite index is built from XML corpora. Add OpenSCENARIO `.xosc` and OpenDRIVE `.xodr` files to a source directory and index it with a stable source name:

```bash
scenario-studio index /path/to/my-corpus --source my-lab
scenario-studio search "the maneuver or protocol terms to find"
```

Optional `<file>.xosc.yaml` sidecars add structured example-card metadata; `<file>.xosc.txt` sidecars add free-text terms to retrieval. The same suffix convention applies to `.xodr` files. Re-index the source after adding, changing, or removing files; indexing replaces that source's rows. Keep upstream license and attribution files with contributed corpora. For schema fields, plugin interfaces, and the distinction between term vectors and learned embeddings, see the [retrieval contribution guide](../studio/retrieval/README.md).

## Contribute validation rules

The standalone validator checks XML schemas and project-specific safety and cross-file constraints. Add project rules as a callable under the `scenario_studio.xml_checks` Python entry point group. The callable receives the parsed scenario and road as lxml roots; raise `ValueError` with a diagnostic that helps a generator or developer correct the XML. Add a regression test for each new rule.

For measured behavioral requirements, contribute an analyzer or an acceptance check instead of an XML-only rule. The [validator guide](../studio/validation/README.md) and [simulation guide](../studio/simulation/README.md) explain the distinction.
