# Changelog

## Unreleased

### Added

- Recognized ambiguous briefs return `needs_input` before retrieval. HTTP clients receive a question in `summary`. CLI generation returns `question` and exit code 2.
- Retrieval recognizes selected Chinese traffic phrases and preserves joint parameter sets on import.

### Changed

- SQLite schema 5 replaces hashed vector keys with normalized term weights and refreshes full-text entries per source. See [upgrade instructions](docs/upgrading.md) for custom corpora and polling clients.
- Ranking accounts for junction topology, maneuver tags and duplicate template variations. XML excerpts prioritize complete events.
- Generation checks additional lane and lead-braking requirements, rejects explicit unsupported junction turns earlier and uses observed actor data in repairs.

[Changes since v0.1.0](https://github.com/weddyan/openscenario-agentic/compare/v0.1.0...main)

## [v0.1.0](https://github.com/weddyan/openscenario-agentic/tree/v0.1.0)

- Generate and inspect OpenSCENARIO and OpenDRIVE from English driving briefs using the CLI or Web workspace.
- Validate standalone XML, run esmini, and review OSI measurements, replay, and model messages.
- Verify a deterministic cut-in without a model using the shipped fixture.
- Run locally or deploy Studio and its two MCP services on k3d or Kubernetes. HTTP simulation exchanges recording references verified with SHA-256.

See the [release notes](docs/release-v0.1.0.md) for support and limitations.
