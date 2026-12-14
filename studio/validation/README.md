# XML validator

The validator checks an OpenSCENARIO/OpenDRIVE pair before the simulator loads it. Use the CLI or start the validator as an MCP stdio service:

```bash
scenario-studio validate scenario.xosc road.xodr
scenario-studio mcp validator
```

The MCP `validate` tool accepts the two XML documents as strings and returns the validated versions. Parser errors, schema errors, and profile diagnostics are surfaced to the caller.

The [validator module](validator.py) holds XML parsing, schema loading, and
profile checks. The `studio.validation` package exports those helpers.
See [MCP tool contracts](../../docs/contributing-mcp.md#tool-contracts).

## Supported profile

The standalone profile accepts OpenSCENARIO XML 1.2 or 1.3 and OpenDRIVE 1.7. The XSD files are loaded locally from `$STUDIO_RUNTIME/esmini-src/resources/schema`; validation does not fetch a schema from the network.

In addition to the XSD checks, the validator requires a self-contained pair:

- the scenario references `road.xodr`;
- `Ego` is the first declared scenario object, object names are unique, and entity/road references resolve;
- the storyboard has a finite stop condition; and
- external resources, catalogs, controllers, scripts, and other unsupported standalone-profile elements are rejected.

This is a supported project profile, not a complete conformance checker for every feature in the ASAM standards. Validate compatibility with your target simulator and protocol separately.

## Add project-specific XML rules

Register a callable using the `scenario_studio.xml_checks` Python entry point group. The callable receives the parsed OpenSCENARIO and OpenDRIVE lxml root elements. Raise `ValueError` with a concise, actionable message when a rule fails:

```python
def check_roads(scenario, road):
    """Reject project-specific road structures that are not supported."""
    if not road.xpath("road"):
        raise ValueError("The OpenDRIVE file must define at least one road")
```

Register the callable in the package that supplies it:

```toml
[project.entry-points."scenario_studio.xml_checks"]
road-rules = "my_package.validation:check_roads"
```

Install that package into the Scenario Studio environment and restart the process. Add tests for both passing input and the diagnostic produced by failing input. Keep XML-only rules separate from behavior requirements: a scenario can be structurally valid but still fail its measured behavior. Behavioral analyzers and acceptance checks are described in the [simulation guide](../simulation/README.md) and [agent guide](../agent/README.md).
