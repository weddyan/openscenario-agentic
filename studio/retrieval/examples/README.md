# Import a local corpus

This example uses an existing Scenario Studio highway cut-in and its matching
OpenDRIVE map. Ego starts in the middle lane. A car starts 100 m ahead in the
right lane and begins merging into Ego's lane after 5 seconds.

| File | Role |
| --- | --- |
| [right-cut-in.xosc](right-cut-in.xosc) | Scenario XML with actors, actions, and triggers |
| [road.xodr](road.xodr) | Map referenced by the scenario's `LogicFile` |
| [right-cut-in.xosc.yaml](right-cut-in.xosc.yaml) | Handwritten example card based on the scenario |
| [right-cut-in.xosc.txt](right-cut-in.xosc.txt) | Additional phrases people might use to search for the maneuver |

## Try it in a temporary index

Complete [bootstrap](../../../docs/install.md#install-python-dependencies-and-runtime-assets).
Run this block from the repository root. The subshell uses the default
SQLite backend and a temporary data directory for the example.

```bash
(
  export STUDIO_RETRIEVER=sqlite
  export STUDIO_DATA="$(mktemp -d)"
  corpus=studio/retrieval/examples
  .venv/bin/scenario-studio index "$corpus" --source retrieval-demo
  .venv/bin/scenario-studio search "a car merges in front of Ego from the right"
  .venv/bin/scenario-studio document retrieval-demo/right-cut-in.xosc
)
```

The index command reports **2** documents. In the search output, look for
`card.id: DEMO-RIGHT-CUT-IN-001` on the scenario hit and `road.xodr` on the
map hit. The document command prints the selected document's metadata and
OpenSCENARIO template.

## Add it to the database used by your app

With the same working directory and `STUDIO_DATA` as your SQLite-backed
app, run:

```bash
.venv/bin/scenario-studio index studio/retrieval/examples --source retrieval-demo
```

Re-running the command replaces the `retrieval-demo` source. To use your
own library, substitute your corpus directory and give it a distinct
source name. Keep each sidecar beside its XML file and run the index
command again when you update the library. [Corpus contribution guide](../README.md#index-a-corpus)
