# Corpus retrieval

Run `scenario-studio index DIRECTORY --source NAME` to replace one named source in a transaction. The indexer walks .xosc and .xodr files, records relative source paths, headers, map references, actions and XML excerpts. Add a UTF-8 annotation alongside the XML, e.g. merge.xosc.txt, for custom keywords. Re-ingest after edits or removals. Each source retains its upstream license.

The default uses normalized 1024-dimensional hashed term-frequency vectors, English term expansion, cosine similarity, FTS5 BM25 rank and maneuver keywords. It runs offline and stores vectors and searchable metadata in one SQLite database. This lexical vector representation has limited synonym coverage. search() can be replaced at the orchestration boundary for a learned embedding backend. Results include three scenarios and one map when available. Run `scenario-studio search PROMPT` to inspect ranking.

For an alternate database, implement RetrievalBackend.ingest and search, register a factory in the scenario_studio.retrievers entry point group, and set STUDIO_RETRIEVER to its name. Return dictionaries with source, path, tags and xml fields so citations and model context remain available.

## Indexed JSON documents

The SQLite views `scenario_index` and `map_index` expose a JSON document and its vector for each record. Stable document IDs combine the repository identifier and full relative path. The default corpora contain 162 scenario records (including parameter variations) and 12 road maps. Asset catalogs stay available upstream. Inspect a complete record with:

```bash
scenario-studio document 'vectorgrp-NCAP/OpenSCENARIO/NCAP/CA-FC_2026/CPNCO.xosc'
```

Scenario records pair protocol terms with everyday English. For example, CPNCO includes the obstructed nearside child crossing and a pedestrian emerging from behind a parked car. Metadata records actors, maneuvers, condition types, parameter defaults or variation values, and the original LogicFile reference. The payload retains the complete comment-free source template. A variation points back to its base scenario in `template_path` and carries its parameter overrides in metadata. Importing examples preserves their external catalog references. Generated bundles still pass through the standalone validator.

Map profiles report driving-lane counts by side, geometry, connection and approach counts, road length, furniture and available speed limits. Missing or mixed speed limits yield a null scalar. A missing road classification yields Any. Explicit file links (including parameterized paths) take priority among compatible maps. Profile text and selected actor/trigger evidence reach the model in routine generation. Full XML mode also retrieves structural examples from the stored template within a bounded prompt budget.

## Example cards

Each XML document gets a stable source/path ID, content digest and header version. Scenario cards collect participants, initialization, parameter declarations, maneuver targets, conditions and symbols. Map cards record geometry and junction counts. The generator receives the top scenario, a matching map where a literal reference resolves, and a compact summary prioritizing events that overlap the brief.

Place an optional English YAML file next to the scenario, e.g. `merge.xosc.yaml`.

```yaml
id: EX-017
standard: OpenSCENARIO XML 1.3.1
source: examples/merge.xosc
search_text: highway cut-in from the right
actor: Lead
initial_relation: Ahead of Ego in the adjacent right lane
target: Ego's lane
trigger_meaning: Start merging when the longitudinal separation drops below the threshold
example_parameters: {gap_m: 20, lead_speed_kmh: 90}
symbols: [LaneChangeAction, RelativeTargetLane, RelativeDistanceCondition]
```

Source and standard annotations are stored as declarations. The indexed path and XML header remain authoritative. Add `verified_on` and `evidence` together if you have a simulator build identifier and a recording or measurement report. Such claims are labeled contributor-reported. The indexer does not fetch reports or certify imported scenarios. Update claims whenever the XML changes.

Re-index existing collections to populate cards. Container startup refreshes both named stock sources from the newly built seed index. Existing custom rows remain searchable. Retriever plugins may include a `card` mapping following the structure returned by `search`.
