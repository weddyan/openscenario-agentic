# Command-line reference

Run commands from the repository root after [bootstrap](install.md). Activate the virtual environment once per shell with `source .venv/bin/activate`. Use `scenario-studio COMMAND --help` for the installed syntax.

## Inspect a corpus

```bash
scenario-studio search "a car cuts in from the right"
scenario-studio search "前车突然急刹"
```

Search uses the configured retrieval backend and needs no model. The SQLite backend returns a JSON array with up to three scenarios and one map. Each item includes `source` and `path`. Check the extension before selecting a reference. A populated index can return `[]` for an unfamiliar brief. An empty index raises an error.

Try the bundled pair in a separate SQLite database without changing the app's index.

```bash
(
  export STUDIO_DATA="$(mktemp -d)"
  export STUDIO_RETRIEVER=sqlite
  scenario-studio index studio/retrieval/examples --source retrieval-demo
  scenario-studio document retrieval-demo/right-cut-in.xosc
)
```

`index DIRECTORY --source NAME` replaces that entire source and prints its document count. Expect 2 for this example. `document DOC_ID` reads the built-in SQLite index and prints the full document. Use `metadata.source_repo` and `path` joined by a slash for stock document IDs. See [corpus identifiers](../studio/retrieval/README.md#what-is-an-example-card).

## Validate, simulate and analyze

After [fixture-only setup](install.md#install-the-fixed-example), these commands use the shipped pair without a model.

```bash
fixture=studio/retrieval/examples
scenario-studio validate "$fixture/right-cut-in.xosc" "$fixture/road.xodr"
scenario-studio simulate "$fixture/right-cut-in.xosc" "$fixture/road.xodr" \
  --prompt "A car cuts in from the right after five seconds."
```

Validation returns the accepted standard versions. Simulation returns a JSON object with `directory`, `prompt` and `evidence`. If analysis failed, check `analysis_error`. The prompt accompanies the simulation. Use [the acceptance runner](evaluation.md) to check a maneuver against specific tolerances.

To analyze a trace again, use the matching road from the same attempt. After the [quickstart](../README.md#1-verify-a-fixed-cut-in-without-a-model), run the following command.

```bash
scenario-studio analyze .studio/first-cut-in/trace.osi .studio/first-cut-in/road.xodr
```

## Generate a scenario

Use the full bootstrap and a [model endpoint](configuration.md#model-endpoint) for generation.

```bash
scenario-studio generate "$(cat examples/cut-in.txt)" --version 1.2 --mode auto
```

| Option | Default | Accepted values |
| --- | --- | --- |
| `--version` | `1.2` | `1.2`, `1.3` for OpenSCENARIO. OpenDRIVE stays at 1.7. |
| `--weather` | `auto` | `auto`, `day`, `rain` (wet night), `fog`, `night` |
| `--mode` | `auto` | `auto` selects a [generation route](../studio/agent/README.md#generation-routes). `xml` requests both XML documents from the model. |

### Generation exit codes

| Exit | JSON stage | Meaning |
| --- | --- | --- |
| 0 | `complete` | A simulation ran. Inspect `outcome` for `matched` or `review`. |
| 1 | `failed` | Check `diagnostic`, `events` and any draft files. |
| 2 | `needs_input` | Read `question`, revise the entire brief and start a new run. |

Try the clarification path without a model or corpus. This example deliberately exits 2.

```bash
scenario-studio generate "Emergency braking"
```

Expect the question “Should Ego brake or should the lead vehicle brake?” A revised prompt could be “A car starts 70 m ahead of Ego and brakes hard after 4 seconds.” Include any previous options when resubmitting.

These codes describe generation results. Argument parsing can also exit 2 without a run JSON object. Shell scripts using `set -e` should handle expected nonzero results explicitly.

Run data lives in `$STUDIO_DATA/runs/<id>/` (default `.studio/runs/`). Read `selected_attempt` from `status.json` before choosing a numbered directory. An earlier attempt can have a better recording than the last one. Treat the JSON output as sensitive because it can include model messages.

## Start services and replay

| Command | Defaults and options |
| --- | --- |
| `scenario-studio web` | `--host 127.0.0.1 --port 8000`. Starts the [workspace and HTTP API](../studio/web/README.md). |
| `scenario-studio mcp validator` or `scenario-studio mcp simulator` | `--transport stdio` by default. For `--transport streamable-http`, host and port default to `127.0.0.1` and `8001`. Assign distinct ports on the same host. |
| `scenario-studio launch URI` | Opens a `scenario-studio://replay/<run-id>` link using the [configured launcher origin](../deploy/README.md#interactive-replay-and-desktop-launcher). |

See [configuration](configuration.md) for storage paths, timeouts and MCP settings.
