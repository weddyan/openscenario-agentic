# Corpus retrieval

Run `scenario-studio index DIRECTORY --source NAME` to replace one named source in a transaction. The indexer walks .xosc and .xodr files, records relative source paths, headers, map references, actions and XML excerpts. Add a UTF-8 annotation alongside the XML, e.g. merge.xosc.txt, for custom keywords. Re-ingest after edits or removals. Each source retains its upstream license.

The default uses normalized 1024-dimensional hashed term-frequency vectors, bilingual term expansion, cosine similarity, FTS5 BM25 rank and maneuver keywords. It runs offline and stores vectors and searchable metadata in one SQLite database. This lexical vector representation has limited synonym coverage. search() can be replaced at the orchestration boundary for a learned embedding backend. Results include three scenarios and one map when available. Run `scenario-studio search PROMPT` to inspect ranking.

For an alternate database, implement RetrievalBackend.ingest and search, register a factory in the scenario_studio.retrievers entry point group, and set STUDIO_RETRIEVER to its name. Return dictionaries with source, path, tags and xml fields so citations and model context remain available.
