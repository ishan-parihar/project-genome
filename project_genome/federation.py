"""Read-only, stdlib-only multi-repo graph federation API for project-genome.

Never writes into any repository's `.genome/index.db`. Opens indexes with SQLite
`mode=ro` URI and merges entities and edges in memory using qualified IDs
`<namespace>:<id>`.
"""

from __future__ import annotations

import sqlite3
import urllib.parse
from pathlib import Path
from typing import Mapping


def open_index_ro(repo_root: str | Path) -> sqlite3.Connection:
    """Open `<repo_root>/.genome/index.db` strictly read-only (zero writes)."""
    root = Path(repo_root)
    db_path = root / ".genome" / "index.db"
    if not db_path.is_file():
        raise FileNotFoundError(f"genome index not found: {db_path}")
    encoded = urllib.parse.quote(str(db_path.resolve()), safe="/")
    conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _resolve_target(ns: str, dst: str, known_ns: set[str], local_ids: set[str]) -> tuple[str, bool]:
    """Return `(qualified_dst, is_cross_repo)` for an edge target."""
    if ":" in dst:
        prefix, _, _ = dst.rpartition(":")
        if prefix in known_ns:
            return dst, prefix != ns
        # Also handle `<ns>:<id>` even when target namespace is not in repo_map
        return dst, True
    if dst in local_ids:
        return f"{ns}:{dst}", False
    return f"{ns}:{dst}", False


def federate_graph(repo_map: Mapping[str, str | Path]) -> dict:
    """Merge `ent` and `edges` across multiple genome repos in memory (read-only).

    Returns:
      - `repos`: sorted list of namespaces requested
      - `missing_indexes`: namespaces whose `.genome/index.db` was absent
      - `entities`: `{ "<ns>:<id>": {id, qid, ns, kind, state, title, path} }`
      - `edges`: list of `{src, rel, dst, ns, path, cross_repo}`
      - `cross_repo_edges`: subset of `edges` crossing namespace boundaries
      - `dangling_refs`: edges whose `dst` is absent from `entities`
      - `reverse_deps`: `{ "<qdst>": [{rel, src, ns}] }`
      - `orphans`: sorted list of entity `qid`s with no incoming or outgoing edges
    """
    known_ns = set(repo_map.keys())
    entities: dict[str, dict] = {}
    local_ids_by_ns: dict[str, set[str]] = {}
    raw_edges: list[tuple[str, str, str, str, str]] = []
    missing_indexes: list[str] = []

    for ns in sorted(known_ns):
        root = Path(repo_map[ns])
        local_ids: set[str] = set()
        try:
            conn = open_index_ro(root)
        except FileNotFoundError:
            missing_indexes.append(ns)
            local_ids_by_ns[ns] = local_ids
            continue
        try:
            for row in conn.execute("SELECT id, kind, state, title, path FROM ent"):
                eid = row["id"]
                qid = f"{ns}:{eid}"
                local_ids.add(eid)
                entities[qid] = {
                    "id": eid,
                    "qid": qid,
                    "ns": ns,
                    "kind": row["kind"],
                    "state": row["state"],
                    "title": row["title"],
                    "path": row["path"],
                }
            for row in conn.execute("SELECT src, rel, dst, path FROM edges"):
                raw_edges.append((ns, row["src"], row["rel"], row["dst"], row["path"]))
        finally:
            conn.close()
        local_ids_by_ns[ns] = local_ids

    edges: list[dict] = []
    cross_repo_edges: list[dict] = []
    dangling_refs: list[dict] = []
    reverse_deps: dict[str, list[dict]] = {}
    connected: set[str] = set()

    for ns, src, rel, dst, path in raw_edges:
        qsrc = src if (":" in src and src.rpartition(":")[0] in known_ns) else f"{ns}:{src}"
        qdst, is_cross = _resolve_target(ns, dst, known_ns, local_ids_by_ns.get(ns, set()))
        rec = {
            "src": qsrc,
            "rel": rel,
            "dst": qdst,
            "ns": ns,
            "path": path,
            "cross_repo": is_cross,
        }
        edges.append(rec)
        connected.add(qsrc)
        connected.add(qdst)
        if is_cross:
            cross_repo_edges.append(rec)
        if qdst not in entities:
            dangling_refs.append(rec)
        reverse_deps.setdefault(qdst, []).append({"rel": rel, "src": qsrc, "ns": ns})

    orphans = sorted(qid for qid in entities if qid not in connected)
    return {
        "repos": sorted(known_ns),
        "missing_indexes": missing_indexes,
        "entities": entities,
        "edges": edges,
        "cross_repo_edges": cross_repo_edges,
        "dangling_refs": dangling_refs,
        "reverse_deps": reverse_deps,
        "orphans": orphans,
    }
