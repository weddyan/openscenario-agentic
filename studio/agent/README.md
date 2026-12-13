# Generation agent

The CLI and HTTP worker use the same persistent run directory. Retrieval precedes model calls. The model extracts explicit requirements, then fills a typed highway XML tool or supplies both XML documents. The validator and simulator run as separate MCP stdio child processes. Each attempt keeps its own XML, DAT, OSI and logs. A score equal to the threshold triggers repair. Single-actor maneuvers match all actor constraints against one observed vehicle. The paired-lead braking check compares both cars, their initial lanes and their lateral ordering before testing the requested braking actor.

Add measurable requirements in checks.py and expose their measurements through a simulation analyzer. Extend the highway tool only for scenarios it can represent exactly. Use raw XML for other topologies. Model settings are operator-owned and loaded at process startup.

Additional hard acceptance rules can be registered under scenario_studio.checks as callables taking the Requirements object and the complete analyzer evidence dictionary. Return a list of failed checks; an empty list means the checks passed.
