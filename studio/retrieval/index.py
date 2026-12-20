# SPDX-License-Identifier: MPL-2.0

"""Persistent hybrid retrieval over XML and user annotations."""

import json
import math
import os
import re
import sqlite3
from collections import Counter
from importlib.metadata import entry_points
from pathlib import Path

from studio.retrieval.cards import make_card
from studio.retrieval.contracts import RetrievalBackend, RetrievalHit
from studio.retrieval.documents import (
    CODE_RE,
    base_scenario,
    document,
    parameter_groups,
    variations,
)
from studio.retrieval.vocabulary import (
    excludes_lane_change,
    expand,
    maneuver_weights,
)
from studio.settings import DATA
from studio.validation import parse

ALIASES = {
    "emergency break": "emergency brake braking deceleration",
    "emergency brake": "emergency brake deceleration",
    "hard brake": "emergency brake deceleration",
    "highway": "motorway",
    "cutin": "cut in",
    "following": "follow lead",
}


def tokens(text):
    """Normalize text into searchable terms and protocol aliases."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", expand(text))
    words = re.findall(r"[a-z0-9]+", text.lower(), re.ASCII)
    inflections = {
        "brakes": "brake",
        "braking": "brake",
        "changes": "change",
        "changing": "change",
        "lanes": "lane",
        "slows": "deceleration",
        "merges": "merge",
        "cars": "car",
    }
    words = [
        inflections.get(w, w)
        for w in words
        if w not in {"a", "the", "and", "is", "of", "at", "on", "to", "then"}
    ]
    phrase = " " + " ".join(words) + " "
    for alias, terms in ALIASES.items():
        if f" {alias} " in phrase:
            words.extend(terms.split())
    return words


def vector(words):
    """Build a deterministic sparse vector from normalized terms."""
    weights = {word: 1 + math.log(n) for word, n in Counter(words).items()}
    norm = math.sqrt(sum(w * w for w in weights.values())) or 1
    return {term: weight / norm for term, weight in weights.items()}


def _revector(conn, *, seed_only=False):
    """Rebuild sparse vectors from the exact terms stored by FTS."""
    query = "SELECT rowid, tags FROM docs"
    if seed_only:
        query += " WHERE source IN (SELECT source FROM seed.docs)"
    for rowid, tags in conn.execute(query):
        conn.execute(
            "UPDATE docs SET vec=? WHERE rowid=?",
            (json.dumps(vector(tags.split())), rowid),
        )


def connect(db):
    """Open and migrate the SQLite retrieval index."""
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS docs("
        "source TEXT, path TEXT, kind TEXT, tags TEXT, vec TEXT, excerpt TEXT, "
        "PRIMARY KEY(source,path))"
    )
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(tags)")
    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
        with conn:
            for rowid, tags in conn.execute("SELECT rowid, tags FROM docs"):
                words = re.findall(r"[a-z0-9]+", tags.lower(), re.ASCII)
                conn.execute(
                    "UPDATE docs SET tags=?, vec=? WHERE rowid=?",
                    (" ".join(words), json.dumps(vector(words)), rowid),
                )
            conn.execute("DELETE FROM terms")
            conn.execute(
                "INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs"
            )
            conn.execute("PRAGMA user_version=1")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 2:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if "card" not in {
                row[1] for row in conn.execute("PRAGMA table_info(docs)")
            }:
                conn.execute(
                    "ALTER TABLE docs ADD COLUMN card TEXT NOT NULL "
                    "DEFAULT '{}'"
                )
            conn.execute("PRAGMA user_version=2")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 3:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if "document" not in {
                row[1] for row in conn.execute("PRAGMA table_info(docs)")
            }:
                conn.execute("ALTER TABLE docs ADD COLUMN document TEXT")
            for name in ("scenario_index", "map_index"):
                conn.execute(
                    f"CREATE VIEW IF NOT EXISTS {name} AS "
                    "SELECT json_extract(document, '$.doc_id') AS doc_id, "
                    "document, vec FROM docs "
                    f"WHERE json_extract(document, '$.collection')='{name}'"
                )
            conn.execute("PRAGMA user_version=3")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 4:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE INDEX IF NOT EXISTS docs_kind ON docs(kind)")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS docs_protocol ON docs("
                "json_extract(document, '$.metadata.protocol_code') "
                "COLLATE NOCASE)"
            )
            conn.execute("PRAGMA user_version=4")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 5:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            _revector(conn)
            conn.execute("PRAGMA user_version=5")
    return conn


def backend() -> RetrievalBackend | None:
    """Load the configured retrieval backend plug-in, if any."""
    name = os.getenv("STUDIO_RETRIEVER", "sqlite")
    if name != "sqlite":
        plugins = entry_points(group="scenario_studio.retrievers", name=name)
        return next(iter(plugins)).load()()
    return None


def ingest(root: Path, source: str, db=DATA / "index.sqlite"):
    """Index scenario and road XML documents from a corpus directory."""
    if plugin := backend():
        return plugin.ingest(root, source)
    if not root.is_dir():
        raise ValueError(f"Missing corpus {root}")
    rows = []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in {".xosc", ".xodr"}:
            continue
        xml = parse(path.read_text(encoding="utf-8-sig"))
        rel = path.relative_to(root).as_posix()
        annotation = path.with_suffix(path.suffix + ".txt")
        base, base_path = base_scenario(xml, path, root)
        card, excerpt = make_card(base, path, source, rel)
        overrides = variations(xml)
        card["example_parameters"].update(overrides)
        doc = document(base, path, root, source, card, overrides)
        if (
            doc is None
        ):  # Catalogs and unresolved distributions are not executable.
            continue
        meta = doc["metadata"]
        if base_path != path:
            meta["template_path"] = base_path.relative_to(
                root.resolve()
            ).as_posix()
        if doc["collection"] == "scenario_index":
            if groups := parameter_groups(xml):
                # Flat columns remain searchable, but only real rows are
                # examples. Never cross product values from a joint sweep.
                doc["payload"]["parameter_groups"] = groups
                card["joint_parameter_rows"] = [group[0] for group in groups]
            road = meta["referenced_xodr"] or ""
            literal = (
                card["example_parameters"].get(road.removeprefix("$"), road)
                if road.startswith("$")
                else road
            )
            card["resolved_roads"] = [
                os.path.normpath(
                    str(Path(meta.get("template_path", rel)).parent / candidate)
                )
                for candidate in str(literal).split(" | ")
                if candidate
            ]
        aliases = " ".join(
            str(card[k])
            for k in (
                "actor",
                "initial_relation",
                "target",
                "trigger_meaning",
                "symbols",
            )
        )
        text = doc["embedding_text"]
        # Keep large parameter tables in the document so natural-language cues
        # receive more weight.
        terms = text.split(" | Key Parameters:")[0].split(" Initial states:")[0]
        if doc["collection"] == "scenario_index":
            terms += " " + " ".join(meta["key_parameters"])
        tags = " ".join(
            tokens(
                " ".join(
                    [
                        terms,
                        rel,
                        aliases,
                        annotation.read_text() if annotation.exists() else "",
                    ]
                )
            )
        )
        rows.append(
            (
                source,
                rel,
                path.suffix.lower(),
                tags,
                json.dumps(vector(tags.split())),
                excerpt,
                json.dumps(card),
                json.dumps(doc),
            )
        )
    with connect(db) as conn:
        conn.execute(
            "DELETE FROM terms WHERE rowid IN "
            "(SELECT rowid FROM docs WHERE source=?)",
            (source,),
        )
        conn.execute("DELETE FROM docs WHERE source=?", (source,))
        conn.executemany("INSERT INTO docs VALUES(?,?,?,?,?,?,?,?)", rows)
        conn.execute(
            "INSERT INTO terms(rowid,tags) "
            "SELECT rowid,tags FROM docs WHERE source=?",
            (source,),
        )
    return len(rows)


def _candidates(conn, words, code, limit):
    """Shortlist lexical matches while retaining maps and exact protocols."""
    lexical = {}
    ids = set()
    if words:
        query = " OR ".join(f'"{w}"' for w in sorted(set(words)))
        # A large map collection must not crowd out scenario candidates.
        for kind in (".xosc", ".xodr"):
            matches = conn.execute(
                "SELECT terms.rowid FROM terms "
                "JOIN docs ON docs.rowid=terms.rowid "
                "WHERE terms MATCH ? AND kind=? "
                "ORDER BY rank, source, path LIMIT ?",
                (query, kind, max(48, limit)),
            )
            for rank, (i,) in enumerate(matches):
                lexical[i] = 1 / (1 + rank / 10)
                if kind == ".xosc":
                    ids.add(i)
    if code:
        ids.update(
            i
            for (i,) in conn.execute(
                "SELECT rowid FROM docs WHERE "
                "json_extract(document, '$.metadata.protocol_code') = ? "
                "COLLATE NOCASE",
                (code,),
            )
        )
    if not ids:
        # A single-example library has an unambiguous default. Avoid
        # injecting an arbitrary scenario from a larger unrelated corpus.
        rows = conn.execute(
            "SELECT rowid FROM docs WHERE kind='.xosc' LIMIT 2"
        ).fetchall()
        if len(rows) == 1:
            ids.add(rows[0][0])
    return lexical, ids


def search(prompt, db=DATA / "index.sqlite", limit=3) -> list[RetrievalHit]:
    """Rank scenario examples and a compatible linked road for a prompt."""
    if limit < 1:
        raise ValueError("Provide a positive scenario limit")
    if plugin := backend():
        return plugin.search(prompt, limit)
    no_lane_change = excludes_lane_change(prompt)
    words = tokens(prompt)
    if no_lane_change:
        words = [w for w in words if w not in {"change", "lane"}]
    vocabulary = {
        "darting": "obstructed",
        "occluded": "obstructed",
        "hidden": "obstructed",
        "kid": "child",
        "bike": "bicycle",
        "biker": "cyclist",
        "walker": "pedestrian",
        "ttc": "collision",
        "swerve": "swerving",
        "merging": "merge",
        "stopped": "stationary",
        "intersection": "junction",
        "turns": "turn",
        "turning": "turn",
    }
    words += [vocabulary[w] for w in words if w in vocabulary]
    query_code = CODE_RE.search(prompt)
    junction = "junction" in words
    cues = set(words)
    weights = maneuver_weights(prompt, cues)
    q = vector(words)
    with connect(db) as conn:
        conn.execute("BEGIN")
        if not conn.execute("SELECT 1 FROM docs LIMIT 1").fetchone():
            raise ValueError("Empty corpus. Run scenario-studio index first.")
        lexical, ids = _candidates(
            conn, words, query_code[0] if query_code else None, limit
        )
        if not ids and not lexical:
            return []
        ranked = []
        for (
            i,
            source,
            path,
            kind,
            tags,
            vec,
            excerpt,
            metadata,
            summary,
            meta,
        ) in conn.execute(
            "SELECT rowid, source, path, kind, tags, vec, excerpt, card, "
            "json_extract(document, '$.embedding_text'), "
            "json_extract(document, '$.metadata') FROM docs "
            "WHERE kind='.xodr' OR rowid IN (SELECT value FROM json_each(?))",
            (json.dumps(list(ids)),),
        ):
            card = json.loads(metadata)
            boost = 0.15 if card.get("events") else 0
            if kind == ".xosc" and card and not card.get("actors"):
                boost -= 0.5
            info = json.loads(meta) if meta else {}
            if (
                query_code
                and (info.get("protocol_code") or "").lower()
                == query_code[0].lower()
            ):
                boost += 5
            if (
                junction
                and info.get("map_requirements", {}).get("road_type")
                == "Junction"
            ):
                boost += 0.45
            maneuvers = set(info.get("maneuver_tags", []))
            if no_lane_change and maneuvers & {"LaneChange", "CutIn", "CutOut"}:
                continue
            boost += sum(weights.get(tag, 0) for tag in maneuvers)
            if cues & {"cyclist", "bicycle"} and "Cyclist" in info.get(
                "actor_types", []
            ):
                boost += 0.3
            score = (
                boost
                + sum(q.get(k, 0) * v for k, v in json.loads(vec).items())
                + 0.4 * lexical.get(i, 0)
            )
            ranked.append(
                (
                    score,
                    kind,
                    {
                        "source": source,
                        "path": path,
                        "tags": tags[:240],
                        "xml": excerpt,
                        "card": card,
                        "profile": (summary or "").split(" | Key Parameters:")[
                            0
                        ],
                        "metadata": info,
                    },
                )
            )
    ranked.sort(key=lambda r: (-r[0], r[2]["source"], r[2]["path"]))
    # Independent parameter sweeps of one template should not crowd out
    # other maneuvers. Preserve distinct protocol variants (e.g. CCRb / CCRs).
    scenarios = []
    remaining = []
    seen = set()
    for _, kind, hit in ranked:
        if kind != ".xosc":
            continue
        meta = hit["metadata"]
        key = (
            hit["source"],
            meta.get("template_path", hit["path"]),
            meta.get("protocol_code"),
        )
        if not query_code and key in seen:
            remaining.append(hit)
        else:
            seen.add(key)
            scenarios.append(hit)
    scenarios = (scenarios + remaining)[:limit]
    maps = [r[2] for r in ranked if r[1] == ".xodr"]
    # Prefer the exact linked map where the source uses a literal reference.
    if scenarios:
        scenario = scenarios[0]
        linked = set(scenario["card"].get("resolved_roads", []))
        requirements = scenario["metadata"].get("map_requirements", {})

        def map_rank(item):
            info = item["metadata"]
            compatible = info.get(
                "max_lanes_same_direction", 0
            ) >= requirements.get("min_lanes_same_direction", 1)
            required = set(requirements.get("required_features", []))
            if "Straight" in required:
                compatible &= "Straight" in info.get("geometry_types", [])
            needs_junction = (
                junction or requirements.get("road_type") == "Junction"
            )
            return (
                not needs_junction or bool(info.get("has_junction")),
                compatible,
                item["source"] == scenario["source"] and item["path"] in linked,
            )

        maps.sort(key=map_rank, reverse=True)
    return scenarios + maps[:1]


def indexed_document(doc_id, db=DATA / "index.sqlite"):
    """Read the JSON ingestion document and complete scenario template."""
    with connect(db) as conn:
        row = conn.execute(
            "SELECT document FROM docs WHERE "
            "json_extract(document,'$.doc_id')=?",
            (doc_id,),
        ).fetchone()
    if not row:
        raise ValueError(f"Unknown indexed document: {doc_id}")
    return json.loads(row[0])


def upgrade_seed(seed):
    """Backfill stock rows without replacing custom sources on the PVC."""
    with connect(DATA / "index.sqlite") as db:
        db.execute("ATTACH DATABASE ? AS seed", (str(seed),))
        db.execute(
            "DELETE FROM docs WHERE source IN "
            "(SELECT DISTINCT source FROM seed.docs)"
        )
        db.execute("INSERT INTO docs SELECT * FROM seed.docs")
        if db.execute("PRAGMA seed.user_version").fetchone()[0] < 5:
            _revector(db, seed_only=True)
        db.execute("DELETE FROM terms")
        db.execute("INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs")


def xml_reference(
    hit: RetrievalHit,
    prompt: str,
    budget: int = 3200,
    *,
    db=DATA / "index.sqlite",
) -> str:
    """Use source subtrees when the full reference exceeds the prompt budget."""
    if budget <= 0:
        return ""
    template = hit.get("xosc_template")
    if template is None:
        info = hit.get("metadata") or {}
        if (
            os.getenv("STUDIO_RETRIEVER", "sqlite") != "sqlite"
            or not info.get("source_repo")
            or not hit["path"].lower().endswith(".xosc")
        ):
            return hit.get("xml", "")[:budget]
        # Different source names can map to the same canonical repository.
        # Look up the selected row by its primary key, even after reindexing.
        with connect(db) as conn:
            row = conn.execute(
                "SELECT json_extract(document, '$.payload.xosc_template') "
                "FROM docs WHERE source=? AND path=? "
                "AND json_extract(card, '$.digest') IS ?",
                (hit["source"], hit["path"], hit.get("card", {}).get("digest")),
            ).fetchone()
        if not row or not row[0]:
            return hit.get("xml", "")[:budget]
        template = row[0]
    if len(template) <= budget:
        return template
    from lxml.etree import tostring

    root = parse(template)
    query = set(tokens(prompt))
    pieces = []
    for xpath, allowance in [
        # Select a complete event first. Mixing independent triggers and
        # actions across events can teach a maneuver the source never defined.
        ("//Event", budget),
        ("Entities/ScenarioObject", 600),
        ("Storyboard/Init/Actions/Private/PrivateAction", 650),
    ]:
        allowance = min(allowance, budget - sum(len(p) + 1 for p in pieces))
        if allowance <= 0:
            break
        candidates = []
        for node in root.xpath(xpath):
            part = tostring(node, encoding="unicode", with_tail=False)
            if len(part) <= allowance:
                # A matching event name breaks ties with incidental attributes.
                score = (
                    len(query.intersection(tokens(part))),
                    len(query.intersection(tokens(node.get("name", "")))),
                )
                candidates.append((score, part))
        if candidates:
            pieces.append(max(candidates, key=lambda pair: pair[0])[1])
    return "\n".join(pieces)
