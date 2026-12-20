# Upgrading from v0.1.0 to main

[PR #9](https://github.com/weddyan/openscenario-agentic/pull/9) changes the built-in SQLite index and introduces a terminal run state. The Python package version alone cannot distinguish these revisions. Record the deployed Git commit or image digest.

## Before opening the new index

1. Stop writers, including the web worker and any indexing jobs. For native installations started with the launcher, run `bash scripts/local.sh native stop`.
2. Take a consistent backup of `STUDIO_DATA` or a snapshot of its volume. Keep the original XML directories, sidecars and source names. The SQLite database alone cannot reconstruct every source file.
3. Update clients that wait for generation results. A client that waits only for `complete` or `failed` can poll indefinitely on a request for clarification.

## Update clients

| Interface | Change | Client action |
| --- | --- | --- |
| HTTP | `stage: needs_input` ends the run | Show `summary` and POST a revised, complete prompt to create a new run. |
| CLI | `generate` can exit 2 with JSON containing `question` | Read the JSON stage. Invalid command syntax can also exit 2. |
| Search | Multiple scenarios with no matching terms can yield only a map or an empty list | Inspect each hit's path before assuming the first result is a scenario. |
| SQLite views | `vec` keys now contain terms instead of bucket numbers | Rebuild downstream caches that interpret these vectors. |

The new request has its own ID and options. Include the whole brief, including any details from the previous request. See the [API example](../studio/web/README.md#submit-and-poll-a-run).

## Upgrade the built-in index

The first database connection migrates the v0.1.0 index from schema 3 to schema 5 and recomputes vectors from stored terms. Allow write access even for the first search. The migration cannot recover joint parameter rows or new annotations from old terms.

For native installations, run the [full bootstrap](install.md#install-python-dependencies-and-runtime-assets) to refresh the pinned `alks` and `ncap` sources. Use the same `STUDIO_DATA` as the application. For container installations, the [startup script](../deploy/start.sh) refreshes sources included in the image seed. Use distinct names for custom sources.

Reimport each custom collection from its original directory to pick up the new fields. **Indexing replaces every document under the supplied source name.** Check the directory and name first. Importing an empty directory removes that source's entries.

```bash
# Replace both example values with the existing directory and source name.
.venv/bin/scenario-studio index "$HOME/my-scenario-library" --source my-lab
.venv/bin/scenario-studio search "a vehicle cuts in from the right"
```

Check the returned source, path and linked map. Inspect a known variation with [the document command](cli.md#inspect-a-corpus). For a source with joint parameter sets, look for `payload.parameter_groups`. Third-party retrieval plugins manage their own migrations.

## Verify or roll back

Run the [fixed fixture](evaluation.md#reproduce-the-fixed-fixture) and [retrieval checks](evaluation.md#retrieval-regression), then try the [clarification example](cli.md#generate-a-scenario). Check custom sources separately because the ranking tests use a temporary index.

To roll back, stop the new worker, preserve any new runs, and restore the previous application revision and its matching index snapshot together. Avoid sharing the same writable database between old and new processes.
