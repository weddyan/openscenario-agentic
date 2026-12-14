"""Persistent hybrid retrieval over XML and user annotations."""

import hashlib
import json
import math
import os
import re
import sqlite3
from collections import Counter
from importlib.metadata import entry_points
from pathlib import Path
from typing import Protocol

from studio.retrieval.cards import make_card
from studio.retrieval.documents import (
    CODE_RE,
    base_scenario,
    document,
    variations,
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
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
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
    counts = Counter(
        int.from_bytes(
            hashlib.blake2s(w.encode(), digest_size=2).digest(), "big"
        )
        % 1024
        for w in words
    )
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1
    return {str(k): v / norm for k, v in counts.items()}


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
    return conn


class RetrievalBackend(Protocol):
    """Interface implemented by pluggable corpus retrieval backends."""

    def ingest(self, root: Path, source: str) -> int:
        """Index a corpus and return the number of documents stored."""
        ...

    def search(self, prompt: str, limit: int) -> list[dict]:
        """Return the highest-ranked matching source documents."""
        ...


def backend():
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
        conn.execute("DELETE FROM docs WHERE source=?", (source,))
        conn.executemany("INSERT INTO docs VALUES(?,?,?,?,?,?,?,?)", rows)
        conn.execute("DELETE FROM terms")
        conn.execute(
            "INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs"
        )
    return len(rows)


def search(prompt, db=DATA / "index.sqlite", limit=3):
    """Rank scenario examples and a compatible linked road for a prompt."""
    if plugin := backend():
        return plugin.search(prompt, limit)
    words = tokens(prompt)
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
    }
    words += [vocabulary[w] for w in words if w in vocabulary]
    query_code = CODE_RE.search(prompt)
    q = vector(words)
    with connect(db) as conn:
        if not conn.execute("SELECT 1 FROM docs LIMIT 1").fetchone():
            raise ValueError("Empty corpus. Run scenario-studio index first.")
        lexical = {}
        if words:
            for rank, (i,) in enumerate(
                conn.execute(
                    "SELECT rowid FROM terms WHERE terms MATCH ? "
                    "ORDER BY rank LIMIT 100",
                    (" OR ".join(f'"{w}"' for w in sorted(set(words))),),
                )
            ):
                lexical[i] = 1 / (1 + rank / 10)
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
            "json_extract(document, '$.metadata') FROM docs"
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
                boost += 2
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
    ranked.sort(key=lambda r: -r[0])
    scenarios = [r[2] for r in ranked if r[1] == ".xosc"][:limit]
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
            if requirements.get("road_type") == "Junction":
                compatible &= bool(info.get("has_junction"))
            return compatible, item["source"] == scenario["source"] and item[
                "path"
            ] in linked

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
        db.execute("DELETE FROM terms")
        db.execute("INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs")


def xml_reference(hit, prompt, budget=3200):
    """Use source subtrees when the full reference exceeds the prompt budget."""
    info = hit.get("metadata") or {}
    if not info.get("source_repo") or not hit["path"].endswith(".xosc"):
        return hit.get("xml", "")[:budget]
    doc = indexed_document(f"{info['source_repo']}/{hit['path']}")
    template = doc["payload"]["xosc_template"]
    if len(template) <= budget:
        return template
    from lxml.etree import tostring

    root = parse(template)
    query = set(tokens(prompt))
    pieces = []
    for xpath, allowance in [
        ("Entities/ScenarioObject", 600),
        ("Storyboard/Init/Actions/Private/PrivateAction", 650),
        ("//Event/StartTrigger/ConditionGroup/Condition", 800),
        ("//Event/Action", 1150),
    ]:
        candidates = [
            tostring(n, encoding="unicode", with_tail=False)
            for n in root.xpath(xpath)
        ]
        candidates = [part for part in candidates if len(part) <= allowance]
        if candidates:
            pieces.append(
                max(
                    candidates,
                    key=lambda part: len(query.intersection(tokens(part))),
                )
            )
    return "\n".join(pieces)
