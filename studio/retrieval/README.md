# Corpus retrieval

## How RAG works

Retrieval-augmented generation (RAG) gives the language model relevant
examples when it handles a new request. For example, a brief that says
“a vehicle merges in front of Ego from the right” can retrieve a scenario
indexed as a right-side cut-in.

1. **Index.** Scenario Studio reads your OpenSCENARIO and OpenDRIVE files,
   extracts searchable descriptions and structure, and stores them in
   `STUDIO_DATA/index.sqlite` (normally `.studio/index.sqlite`).
2. **Retrieve.** When a brief arrives, the retriever ranks scenario examples
   and looks for a compatible road. It prefers a resolved map reference
   from the highest-ranked scenario when that map is compatible.
3. **Generate.** The agent supplies the brief and compact reference excerpts
   to the model. The same index can serve later requests without retraining
   the model. Validation and simulation still check the generated result.

The default backend combines SQLite FTS5 keyword search (BM25), normalized
sparse log-frequency term vectors, vocabulary aliases, and scenario/map
compatibility. The vectors represent terms, so clear English descriptions
and concrete maneuver vocabulary improve discoverability. The default CLI
search returns up to three scenarios and one map. The agent requests up to
one scenario and one map for model context.

SQLite ranks scenarios and maps separately with BM25. The agent reranks
up to 48 lexical scenario candidates with term vectors and metadata.
Exact protocol matches also enter this set, even when they fall below
the lexical cutoff. Python callers can raise the candidate count by
requesting more than 48 results from `search`. Cut-in, cut-out, and
junction turn requests favor matching maneuver tags. All maps remain
eligible so a linked road can win even
when its filename shares no query terms. Junction requests prioritize
junction topology before lane compatibility and linked paths.

With multiple indexed scenarios and no scenario match, the backend
returns only a matching road or an empty list. A single-scenario corpus
keeps its sole example as a default. An entirely empty index still
raises a configuration error. Reimporting one source updates its own
FTS entries in the same transaction. Existing SQLite indexes acquire
the lookup indexes automatically on first use.

SQLite schema v5 rebuilds vectors from existing tokens on first use.
Each term has weight `1 + ln(count)` before L2 normalization. The dot
product computes cosine similarity without hash collisions. Chinese
traffic phrases in [the vocabulary](vocabulary.py) add English search
cues. This covers specific phrases, not general translation. Unless the
query specifies a protocol, different base templates rank ahead of
repeated sweeps of the same template and protocol.

Reindex the original XML to import new annotation cues and joint
parameter distributions. The `payload.parameter_groups` arrays keep
each distribution separate and preserve its alternative rows. Flat
`key_parameters` are search summaries. Do not combine their values
independently. The prompt uses one intact joint row when it fits.
For large XML templates the agent selects a complete event within the
budget to keep its trigger and actions together.

## What is an example card?

An **example card** is a structured summary of one indexed reference. A
scenario card identifies the source, participants, start conditions,
maneuvers, and triggers. A map card summarizes road geometry and junctions.
The indexer extracts what it can from XML. You can handwrite additional
context in a YAML file beside the XML. This file is called a **sidecar**
because it shares the XML filename and adds a suffix.

> [!IMPORTANT]
> The built-in importer starts from `.xosc` and `.xodr` files. A YAML card
> or plain-text description on its own does not create an indexed
> scenario. For a manually curated library, provide your own XML and
> write each sidecar by hand. The same CLI used for the bundled corpora
> imports your files. No changes to Python code or to the bundled
> corpora are required.

Keep three identifiers distinct:

| Identifier | Example | Used for |
| --- | --- | --- |
| Source name | `my-lab` | Selects the group replaced when you re-index |
| Document ID | `my-lab/highway/right-cut-in/right-cut-in.xosc` | Finds the full indexed document with `scenario-studio document` |
| Card ID | `LAB-RIGHT-CUT-IN-001` | Human-assigned label inside the card |

## Index a corpus

Start with the [runnable corpus example](examples/README.md) to import a
scenario, its map, and a handwritten card into a temporary index. The steps
below show how to organize and maintain your own library.

### 1. Prepare your scenario and map files

Run bootstrap and activate the environment using the
[installation guide](../../docs/install.md). Run the following commands
from the repository root, using the same `STUDIO_DATA` as your web server
or generation CLI. A container deployment has its own data volume.

Choose a directory containing only the collection you want to maintain
under one source name. Start with one scenario and its road, then add
more scenarios once the first one retrieves correctly. Keep the
scenario's `RoadNetwork/LogicFile@filepath` relative to the scenario XML
and preserve that layout when copying the library.

For example, put the following files under `~/my-scenario-library`.
Here, `right-cut-in.xosc` refers to `road.xodr` in the same directory.

```text
my-scenario-library/
└── highway/
    └── right-cut-in/
        ├── right-cut-in.xosc
        ├── right-cut-in.xosc.yaml
        ├── right-cut-in.xosc.txt
        └── road.xodr
```

The two sidecars are optional. Indexing the XML alone already produces
automatically extracted cards. Keep licenses and attribution with files
you import or share. For a runnable example in the standalone profile,
check the pair before indexing. That profile expects the road reference
`road.xodr` and has additional rules for external assets.

```bash
case_dir="$HOME/my-scenario-library/highway/right-cut-in"
scenario-studio validate "$case_dir/right-cut-in.xosc" "$case_dir/road.xodr"
```

Indexing is a retrieval operation. A successful import establishes that the
indexer could read the source files. Use the validator and simulator
separately to check syntax, profile rules, and observed behavior.

### 2. Write an example card by hand

Open the scenario XML. Check the actor name in `Entities`, its start
position and speed in `Storyboard/Init`, and the action and trigger under
the relevant event. Write descriptions that match those values. Units
belong in parameter keys or in the description.

For a car named `Traffic1` that starts 100 m ahead in the right lane
and begins moving into Ego's lane after 5 seconds at 92 km/h, create
`right-cut-in.xosc.yaml` next to `right-cut-in.xosc`:

```yaml
id: LAB-RIGHT-CUT-IN-001
standard: OpenSCENARIO XML 1.2
source: highway/right-cut-in/right-cut-in.xosc
search_text: "Highway right-side cut-in. An adjacent car merges in front of Ego."
actor: Traffic1
initial_relation: "100 m ahead of Ego in the adjacent right lane at 92 km/h."
target: "Ego's middle lane."
trigger_meaning: "Begin the lane change after 5 s of simulation time."
example_parameters:
  initial_gap_m: 100
  traffic_speed_kmh: 92
  lane_change_trigger_s: 5
symbols:
  - LaneChangeAction
  - AbsoluteTargetLane
  - SimulationTimeCondition
```

Use this as a pattern and adapt the values to your files. Start with
`search_text` and add fields that help explain the example. The full
supported field list is below.

| Field | What to write |
| --- | --- |
| `id` | A stable label for the card in your collection |
| `source`, `standard` | Optional declared provenance and version. The indexed path and XML header remain authoritative. |
| `search_text` | A short English description that pairs natural phrasing with domain terms |
| `actor` | The actor responsible for the maneuver, ideally using the XML entity name |
| `initial_relation` | How that actor starts relative to Ego, the road, or another actor |
| `target` | The intended lane, position, speed, or other relevant end state |
| `trigger_meaning` | When the event starts, expressed in plain English |
| `example_parameters` | A mapping of names to numbers or strings that describe the example |
| `symbols` | Relevant OpenSCENARIO element names as a YAML list |
| `verified_on`, `evidence` | Optional simulator/version description and evidence reference. Set both together or omit both. |

Handwritten parameters annotate the reference and can override values in
its card metadata. They do not update the actual XML. Verification claims
are stored as contributor-reported. The indexer does not fetch or verify
the cited evidence.

### 3. Add optional search terms

Create `right-cut-in.xosc.txt` if users may describe the same maneuver
using additional words or protocol terms. One phrase per line makes the
file easy to review.

```text
right side merge in front of ego
adjacent car changes into ego lane
right lane cut-in on a motorway
```

Use the full filename as the prefix for both sidecars. A file named
`right-cut-in.yaml` would not annotate `right-cut-in.xosc`. The same
suffix convention applies when annotating a map, such as `road.xodr.yaml`.
The importer derives lane counts, geometry, and junction metadata from
the map itself. Use `road.xodr.txt` to add searchable names or terms for
the map. Edit the OpenDRIVE file if the road geometry needs to change.

### 4. Import into the existing index

Choose a stable source name you own, such as `my-lab`. Avoid the stock
source names `alks` and `ncap`, since the indexer replaces every existing
row for the supplied source name in one transaction. Other source names
are preserved.

```bash
scenario-studio index "$HOME/my-scenario-library" --source my-lab
```

The command prints the number of indexed XML documents. For the example
above, expect two: one scenario and one map. Sidecars enrich those
documents and do not count as separate imported records. The importer
walks the directory recursively. OpenSCENARIO catalogs and parameter
distributions whose base scenarios cannot be resolved are skipped as
scenario records.

### 5. Verify the card and linked road

Search using both ordinary words and the technical maneuver name:

```bash
scenario-studio search "a car merges in front of Ego from the right"
scenario-studio search "right-side highway cut-in"
```

In the JSON results, look for `source: my-lab` and the relative XML
`path`. Inspect the scenario's `card.id`, `card.search_text`, and
`card.resolved_roads`. Check the returned road hit as well. If a
different library has a closer match, try a query with details unique to
your case. A contributed example competes with the rest of the corpus
for rank.

Use `document` for the indexed document metadata and scenario template.
For this source, the document ID is the source name followed by the
path relative to the library directory:

```bash
scenario-studio document my-lab/highway/right-cut-in/right-cut-in.xosc
```

A sidecar `id` labels the card. The XML filename, source name, and source
mapping determine the indexed document ID. The `scenario_index` and
`map_index` SQLite views expose the JSON documents and vectors.

For an executable reference, run the pair independently and verify the
recorded behavior:

```bash
scenario-studio simulate "$case_dir/right-cut-in.xosc" "$case_dir/road.xodr" \
  --prompt "A car in the right lane cuts in ahead of Ego after 5 seconds"
```

Generate a similar scene in the web workspace if you want to verify what
context reached the model. Expand **Model messages** in the result and
inspect the retrieved example. If the stock sources outrank your card,
refine the search wording or add a concise phrase that describes the
actual differentiating behavior.

### 6. Maintain or expand the library

Add more XML pairs and sidecars under the same library root. After
editing a card or XML file, or removing a case, run the same `index`
command on the **whole library**. Indexing a single subdirectory with
the same source name replaces the rest of that source. Use different
source names when collections need independent update cycles.

| Symptom | What to check |
| --- | --- |
| Zero documents imported | The directory must contain readable XML. A YAML file by itself cannot create a hit. For a scenario, check for a storyboard or a resolvable base scenario. |
| Sidecar text is missing | Confirm the full filename, such as `right-cut-in.xosc.yaml`, and re-index the source. |
| Indexing rejects a sidecar | Check YAML indentation, field names, value types, and whether both verification fields are supplied. |
| The linked road is missing or another road ranks higher | Check the scenario's `LogicFile` path, that the road was indexed under the same source, and that it meets the scenario's map requirements. |
| The CLI finds it but the web app does not | Check that both use the same `STUDIO_DATA` and backend. |

## Add a retrieval backend

Implement a factory that returns an object with `ingest` and `search` methods:

```python
from pathlib import Path

from studio.retrieval import RetrievalHit


class MyBackend:
    def ingest(self, root: Path, source: str) -> int:
        """Index a corpus and return the number of records stored."""
        ...

    def search(self, prompt: str, limit: int) -> list[RetrievalHit]:
        """Return ranked records with their source context."""
        ...


def create_backend():
    return MyBackend()
```

Register the factory in the backend package's `pyproject.toml`:

```toml
[project.entry-points."scenario_studio.retrievers"]
my-backend = "my_package.retrieval:create_backend"
```

Select it by setting `STUDIO_RETRIEVER=my-backend` before starting the application. Each [`RetrievalHit`](contracts.py) requires `source` and `path`. Include `xml` for a compact structural excerpt and `card`, `profile`, and `metadata` when available. External backends can supply `xosc_template` for full source XML. The agent bounds it before including it in a model request. The backend ranks hits and chooses the compatible map. Preserve source identity and licensing information when transforming or rehosting corpora.

See [Configuration](../../docs/configuration.md) for backend selection and [Installation](../../docs/install.md) to seed the stock corpora.
