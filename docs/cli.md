# Command-line reference

After bootstrap, the installed `scenario-studio` command exposes these operations:

| Command                                                            | Purpose                                                  |
|--------------------------------------------------------------------|----------------------------------------------------------|
| `scenario-studio index DIRECTORY --source NAME`                    | Index or replace one named XML corpus.                   |
| `scenario-studio document DOC_ID`                                  | Inspect an indexed JSON document.                        |
| `scenario-studio search PROMPT`                                    | See which scenarios and road are retrieved.              |
| `scenario-studio validate SCENARIO.xosc ROAD.xodr`                 | Validate a local XML pair.                               |
| `scenario-studio simulate SCENARIO.xosc ROAD.xodr --prompt PROMPT` | Run and analyze a supplied pair.                         |
| `scenario-studio analyze TRACE.osi ROAD.xodr`                      | Analyze an existing OSI recording.                       |
| `scenario-studio generate PROMPT`                                  | Generate, validate, simulate, and assess a new scenario. |
| `scenario-studio web --host HOST --port PORT`                      | Start the browser workspace and API.                     |
| `scenario-studio mcp validator` or `simulator`                     | Start one MCP service over stdio.                        |
| `scenario-studio launch URI`                                       | Open an artifact using the registered desktop launcher.  |

For example:

```bash
scenario-studio search "lead vehicle emergency braking"
scenario-studio generate "A car cuts in from the right and slows slightly"
scenario-studio validate scenario.xosc road.xodr
scenario-studio simulate scenario.xosc road.xodr \
  --prompt "A car follows a lead vehicle"
scenario-studio analyze trace.osi road.xodr
```

The generation options include `--version` (`1.2` or `1.3`), `--weather` (`auto`, `day`, `rain`, `fog`, or `night`), and `--mode` (`auto` or `xml`). `auto` selects the typed route when the brief is representable; `xml` asks the model to author the pair directly.

See [Installation](install.md) for model setup and [Configuration](configuration.md) for defaults.
