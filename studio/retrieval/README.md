# Corpus retrieval

The default retriever builds a local SQLite index from OpenSCENARIO and OpenDRIVE XML. It keeps source paths, structured metadata, compact XML excerpts, and JSON documents so generated work can cite and inspect its examples. The database lives at `STUDIO_DATA/index.sqlite`.

## Index a corpus

Index `.xosc` and `.xodr` files from a directory with a stable source name:

```bash
scenario-studio index /path/to/corpus --source my-lab
scenario-studio search "a lead vehicle brakes on a highway"
```

Indexing replaces the existing rows for that source in a transaction. Re-run it after adding, changing, or deleting files. Other source names are left intact. The corpus must contain XML that the indexer can parse; executable scenario records exclude unresolved catalogs and parameter distributions.

### Optional sidecars

Use a `.yaml` sidecar for structured example-card fields and a `.txt` sidecar for additional search terms. Append the suffix to the full XML filename:

```text
merge.xosc
merge.xosc.yaml
merge.xosc.txt
```

The YAML sidecar supports `id`, `source`, `standard`, `search_text`, `actor`, `initial_relation`, `target`, `trigger_meaning`, `example_parameters`, `symbols`, `verified_on`, and `evidence`. For example:

```yaml
id: EX-017
standard: OpenSCENARIO XML 1.3
source: examples/merge.xosc
search_text: highway cut-in from the right
actor: Lead
initial_relation: Ahead of Ego in the adjacent right lane
target: Ego's lane
trigger_meaning: Start merging when the longitudinal separation drops below the threshold
example_parameters:
  gap_m: 20
  lead_speed_kmh: 90
symbols:
  - LaneChangeAction
  - RelativeTargetLane
  - RelativeDistanceCondition
```

The indexed filename and XML header remain authoritative for source path and standard version; sidecar values are contributor-supplied descriptions. `verified_on` and `evidence` must either both be present or both be absent. The index labels such claims as contributor-reported; it does not fetch evidence or certify a scenario. Keep any imported corpus's license and attribution with the source files.

### What gets indexed

Cards summarize participants, initial conditions, parameter declarations, events, triggers, maneuver symbols, and map geometry. Scenario documents include metadata such as referenced roads and parameter variations. Map profiles summarize road geometry, junctions, lane counts, and available speed limits. The `scenario_index` and `map_index` SQLite views expose the JSON document and its vector.

Inspect a complete indexed document using its `doc_id`:

```bash
scenario-studio document DOC_ID
```

The indexed `doc_id` combines the repository identifier and relative file path. A sidecar `id` labels the example card.

## Ranking

Search combines:

- deterministic, normalized 1024-bucket hashed term vectors;
- SQLite FTS5 with BM25 ranking;
- curated term aliases for common language and protocol terminology; and
- scenario/map compatibility and explicit road references.

These are lexical features, not learned dense embeddings. The default search returns up to three scenario examples and one compatible map. The default agent requests up to one scenario and one compatible map for model context.

## Verify a corpus contribution

Run `search` with a brief using natural-language terms and another using the
protocol terminology. Inspect the returned `source`, `path`, card, and road
match. For runnable examples, validate the XML pair and simulate it against
the claimed behavior. Record the simulator version and evidence only when
you have them. [CLI reference](../../docs/cli.md)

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
