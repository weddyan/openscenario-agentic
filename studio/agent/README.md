# Generation agent

The CLI and HTTP worker use the same persistent run directory. Retrieval precedes model calls. The model composes a Scene with actor-specific timed actions and optional longitudinal distance conditions. Actor names are Ego and Traffic1 through Traffic16. Lane 1 is leftmost. Positive gap_m places an actor ahead. Each action can target a speed, lane or both. within_m adds a distance condition relative to another named actor, combined with at_s. Conditional scenes allow 30 extra simulated seconds. The full XML route handles layouts and actions beyond this representation.

The validator and simulator run as separate MCP stdio child processes. Each attempt keeps its own files. The assessor compares OSI samples to the plan, checks selected explicit constraints and asks the model to judge agreement with the original prompt. Numeric quantities and restrictive language increase the internal retry target. A completed simulation survives a failed repair, weak grade or assessment outage. Only recorded runs are replayable. Failed runs expose any draft pair for inspection.

Use `scenario-studio generate "BRIEF" --weather rain --version 1.3` for a rainy night. Other weather options are auto, day, fog and night. Pass `--mode xml` to bypass composition.

Add measurable requirements in checks.py and expose their measurements through a simulation analyzer. Extend the highway tool only for scenarios it can represent exactly. Use raw XML for other topologies. Model settings are operator-owned and loaded at process startup.

Additional hard acceptance rules can be registered under scenario_studio.checks as callables taking the Requirements object and the complete analyzer evidence dictionary. Return a list of failed checks; an empty list means the checks passed.

For a generic request to choose an intersection test, auto mode uses the pinned
Vector NCAP X-Intersection map. It composes two perpendicular straight-through
routes with staggered arrivals and checks both exits against the OSI trace.
The map's unchanged topology is validated against the standalone OpenDRIVE 1.7
schema with a matching version header.
