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

from studio.settings import DATA
from studio.validation import parse

ALIASES = {
    "emergency break": "emergency brake braking deceleration",
    "emergency braking": "emergency brake deceleration",
    "hard braking": "emergency brake deceleration",
    "highway": "motorway",
    "cutin": "cut in",
    "following": "follow lead",
}


def tokens(text):
    words = re.findall(r"[a-z0-9]+", text.lower(), re.ASCII)
    phrase = " " + " ".join(words) + " "
    for alias, terms in ALIASES.items():
        if f" {alias} " in phrase:
            words.extend(terms.split())
    return words


def vector(words):
    counts = Counter(
        int.from_bytes(hashlib.blake2s(w.encode(), digest_size=2).digest(), "big") % 1024
        for w in words
    )
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1
    return {str(k): v / norm for k, v in counts.items()}


def connect(db):
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS docs(source TEXT, path TEXT, kind TEXT, tags TEXT, vec TEXT, excerpt TEXT, PRIMARY KEY(source,path))"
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
            conn.execute("INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs")
            conn.execute("PRAGMA user_version=1")
    return conn


class RetrievalBackend(Protocol):
    def ingest(self, root: Path, source: str) -> int: ...
    def search(self, prompt: str, limit: int) -> list[dict]: ...


def backend():
    name = os.getenv("STUDIO_RETRIEVER", "sqlite")
    if name != "sqlite":
        plugins = entry_points(group="scenario_studio.retrievers", name=name)
        return next(iter(plugins)).load()()
    return None


def ingest(root: Path, source: str, db=DATA / "index.sqlite"):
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
        title = " ".join(
            xml.xpath("FileHeader/@description|header/@name|RoadNetwork/LogicFile/@filepath")
        )
        actions = sorted(
            {str(n.tag) for n in xml.iter() if isinstance(n.tag, str) and n.tag.endswith("Action")}
        )
        tags = " ".join(
            tokens(
                rel
                + " "
                + title
                + " "
                + " ".join(actions)
                + " "
                + (annotation.read_text() if annotation.exists() else "")
            )
        )
        snippets = xml.xpath(
            "//LaneChangeAction|//SpeedAction|//LanePosition|//laneSection|//CatalogReference"
        )
        from lxml.etree import tostring

        excerpt = "\n".join(tostring(n, encoding="unicode")[:450] for n in snippets[:6])
        rows.append((source, rel, path.suffix, tags, json.dumps(vector(tags.split())), excerpt))
    with connect(db) as conn:
        conn.execute("DELETE FROM docs WHERE source=?", (source,))
        conn.executemany("INSERT INTO docs VALUES(?,?,?,?,?,?)", rows)
        conn.execute("DELETE FROM terms")
        conn.execute("INSERT INTO terms(rowid,tags) SELECT rowid,tags FROM docs")
    return len(rows)


def search(prompt, db=DATA / "index.sqlite", limit=3):
    if plugin := backend():
        return plugin.search(prompt, limit)
    words = tokens(prompt)
    q = vector(words)
    with connect(db) as conn:
        if not conn.execute("SELECT 1 FROM docs LIMIT 1").fetchone():
            raise ValueError("Empty corpus. Run scenario-studio index first.")
        lexical = {}
        if words:
            for rank, (i,) in enumerate(
                conn.execute(
                    "SELECT rowid FROM terms WHERE terms MATCH ? ORDER BY rank LIMIT 100",
                    (" OR ".join(set(words)),),
                )
            ):
                lexical[i] = 1 / (1 + rank / 10)
        ranked = []
        for i, source, path, kind, tags, vec, excerpt in conn.execute("SELECT rowid,* FROM docs"):
            boost = 0.8 if "cut" in words and "in" in words and "cut_in" in path.lower() else 0
            score = (
                boost
                + sum(q.get(k, 0) * v for k, v in json.loads(vec).items())
                + 0.4 * lexical.get(i, 0)
            )
            ranked.append(
                (score, kind, {"source": source, "path": path, "tags": tags[:240], "xml": excerpt})
            )
    ranked.sort(key=lambda r: -r[0])
    return [r[2] for r in ranked if r[1] == ".xosc"][:limit] + [
        r[2] for r in ranked if r[1] == ".xodr"
    ][:1]
