# Simulation and evidence

The simulator executes validated XML and records OSI GroundTruth. The analyzer converts that trace into JSON-serializable evidence used by the generation agent's acceptance checks.

Run a supplied pair, inspect an existing trace, or start the simulator MCP service:

```bash
scenario-studio simulate scenario.xosc road.xodr \
  --prompt "A car follows a lead vehicle"
scenario-studio analyze trace.osi road.xodr
scenario-studio mcp simulator
```

The stdio `run_trace` tool reads an attempt from `STUDIO_DATA/runs/<run-id>/<attempt>/`, validates its XML, runs the configured simulator, and returns observations. The default esmini adapter uses a fixed 0.05-second step, a 45-second wall-clock timeout, native DAT replay, and OSI 3.5 GroundTruth. Override the simulator timeout with `STUDIO_SIM_TIMEOUT`.

The [simulation service](service.py) implements `run_trace` independently
of FastMCP registration. The HTTP `simulate_xml` tool accepts XML directly and returns evidence and SHA-256 recording references after simulating in a temporary directory. Both HTTP MCP peers use the same recording exchange volume. See [MCP tool contracts](../../docs/contributing-mcp.md#tool-contracts).

## Add a simulator adapter

Register a factory under `scenario_studio.simulators` and select it with `STUDIO_SIMULATOR`. The adapter implements `run(directory, timeout)`, which returns the produced OSI trace path, and `replay(directory)` for its viewer:

```toml
[project.entry-points."scenario_studio.simulators"]
my-simulator = "my_package.simulation:create_adapter"
```

The web replay bundle expects `trace.osi`, `replay.dat`, and `road.xodr` in the attempt directory. A custom adapter may use its own replay representation in `replay.dat`; implement the replay method consistently for the desktop launcher. Install the plugin in the same environment and configure the same adapter wherever the web app or launcher runs.

## Add an analyzer

Register an analyzer factory under `scenario_studio.analyzers`. The analyzer receives each decoded protobuf GroundTruth frame through `observe(frame)` and returns JSON-serializable evidence from `result()`:

```toml
[project.entry-points."scenario_studio.analyzers"]
my-analyzer = "my_package.analysis:create_analyzer"
```

Keep evidence stable and explicit: include actor identity, units, and the measurement interval needed by any acceptance check. Analyzer plugins add measurements; add hard acceptance requirements in [`checks.py`](../agent/checks.py) when a measurement must gate a run. Add tests with representative traces, including negative cases where similar-looking motion should not count as the requested behavior.

## Built-in measurement boundaries

The built-in motion analysis retains actor summaries across frames, projects positions into Ego coordinates, tracks lane assignments, counts vehicles, and measures initial and final speeds. Existing checks use scenario-specific assumptions that should be preserved or deliberately updated alongside tests:

- Cut-in onset uses 0.1 m lateral displacement and a 1-second timing tolerance. A traffic vehicle must enter a lane occupied by Ego in both samples; Ego moving toward the traffic vehicle is a negative case.
- Following requires a lead vehicle in the same lane throughout the measured interval. Free drive currently means an Ego-only trace.
- Road lane counts use OpenDRIVE driving lanes on both sides per section.
- Slight slowdown uses `STUDIO_SLOWDOWN_MIN` and `STUDIO_SLOWDOWN_MAX`, in km/h; defaults are 1 and 15.
- Lead braking requires a requested lead to accumulate at least 0.25 seconds of deceleration at 5 m/s² or stronger.
- Typed plans compare initial lane, signed gap, speed, action timing, and action endpoints against the observed track.

These checks are tuned for short, mostly straight scenes. Bends, intersections, non-vehicle actors, and protocol-specific certification need additional scenario-specific measurements and tests.

See [Configuration](../../docs/configuration.md) for simulation settings and [Contributing](../../docs/contributing.md) for acceptance testing.
