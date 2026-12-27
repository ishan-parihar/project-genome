# ---------------------------------------------------------------- index and graph
# `atlas` and `place --file` walk the tree; 18b is concatenated after 09b, but a re-export is not a contract.
import os

# `.genome/index.db` is a cache: sections (FTS5, BM25), entities and typed edges, rebuilt incrementally from content
# hashes. Delete it and the next command rebuilds it identically. Nothing here is a source of truth.

INDEX_VERSION = 1

# Front-matter keys that name a typed cross-link, normalized to the edge `rel` stored.
# A record that says `supersedes: AD-004` or `depends_on: EN-0002` is declaring topology;
# reading it here is what turns the index from a text cache into a graph.
REL_FIELD = {
    "supersedes": "supersedes", "superseded_by": "superseded_by", "superseded-by": "superseded_by",
    "depends_on": "depends_on", "depends-on": "depends_on", "governs": "governs",
    "synthesizes": "synthesizes", "relates_to": "relates_to", "relates-to": "relates_to",
    "related": "relates_to", "references": "references", "requires": "requires",
    "blocks": "blocks", "implements": "implements", "part_of": "part_of",
    "owned_by": "owned_by", "owns": "owns", "cites": "cites",
}
# An entity-id-shaped token: PREFIX-WORD-NNNN (AD-001, JE-AD-001, EN-0002, TL-0001).
_IDISH = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-\d{1,6}$")
_MENTION = re.compile(r"\b[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-\d{1,6}\b")
_MAX_FILE_EDGES = 60
_MAX_FILE_MENTIONS = 25


def index_path(cfg: Cfg) -> Path:
    return cfg.root / ".genome" / "index.db"


def open_index(cfg: Cfg):
    import sqlite3
    p = index_path(cfg)
    p.parent.mkdir(exist_ok=True)
    # WAL + a long busy timeout: without them a reader that holds the DB while another
    # agent writes raises `database is locked` at once, and the default rollback journal
    # makes the `ask --index` and the parallel `refresh_index` writers mutually exclusive
    # for the whole index. Measured 2026-12-02 on this repo: index.db is ~200 kB, 8 repos.
    con = sqlite3.connect(p, timeout=30.0)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    con.execute("PRAGMA busy_timeout=30000")
    if con.execute("pragma user_version").fetchone()[0] != INDEX_VERSION:
        for t in ("docs", "sec", "ent", "ent_fts", "edges"):
            con.execute(f"drop table if exists {t}")
        con.execute(f"pragma user_version = {INDEX_VERSION}")
    con.executescript("""
        create table if not exists docs(path text primary key, sha text, kind text);
        create virtual table if not exists sec using fts5(path unindexed, heading, body, a unindexed, b unindexed,
                                                           tokenize='porter unicode61');
        create table if not exists ent(id text primary key, kind text, state text, title text, path text);
        create virtual table if not exists ent_fts using fts5(id unindexed, kind unindexed, title, body, tokenize='porter unicode61');
        create table if not exists edges(src text, rel text, dst text, path text);
        create table if not exists vec(sid integer primary key, v text);
        create index if not exists edges_src on edges(src);
        create index if not exists edges_dst on edges(dst);
    """)
    return con


def file_sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


def refresh_index(cfg: Cfg, con) -> dict:
    """Bring the cache in line with the working tree.

    Rebuild under the index's own lock: a second `ask --index` while the first is
    refreshing opens the DB between its `DROP` and its `INSERT` and reads an empty
    answer with no error, which reads as "nothing matches" rather than "I raced".
    """
    with Guarded(index_path(cfg)):
        return _refresh_index_locked(cfg, con)


def _refresh_index_locked(cfg: Cfg, con) -> dict:
    """Bring the cache in line with the working tree. Only changed files are re-read."""
    stats = {"sections": 0, "entities": 0, "removed": 0, "embedded": 0}
    have = dict(con.execute("select path, sha from docs"))
    live: dict[str, tuple[Path, str]] = {}
    for f in corpus(cfg):
        live[cfg.rel(f)] = (f, "doc")
    specs = kind_specs(cfg)
    for k in specs.values():
        d = kind_dir(cfg, k)
        for f in ([d] if k["store"] == "jsonl" and d.is_file() else sorted(d.glob("*.md")) if d.is_dir() else []):
            live[cfg.rel(f)] = (f, f"kind:{k['name']}")
    # Record roots are knowledge even when the `records` module is off or the files sit
    # outside the doc corpus (a department's `core/decisions`): they index as docs so
    # their front-matter entities and cross-links reach the graph.
    for role in ("decisions", "regressions"):
        for d in cfg.record_dirs(role):
            for f in sorted(d.glob("*.md")):
                live.setdefault(cfg.rel(f), (f, "doc"))
    derived: list[tuple[str, dict]] = []
    for rel in set(have) - set(live):
        drop_doc(con, rel)
        stats["removed"] += 1
    for rel, (f, kind) in live.items():
        sha = file_sha(f)
        if have.get(rel) == sha:
            continue
        drop_doc(con, rel)
        if kind == "doc":
            for h, a, b, body in chunks(f):
                con.execute("insert into sec(path, heading, body, a, b) values (?,?,?,?,?)", (rel, h, body, a, b))
                stats["sections"] += 1
        else:
            k = specs[kind.split(":", 1)[1]]
            es = list(fold_jsonl(k, f)[0].values()) if k["store"] == "jsonl" else [e for e in [parse_dir_entity(k, f)] if e]
            for e in es:
                body = " ".join([e["title"], *map(str, e["fields"].values())]) + " " + (read(f) if k["store"] == "dir" else e["body"])
                con.execute("insert or replace into ent values (?,?,?,?,?)", (e["id"], e["kind"], e["state"], e["title"], rel))
                con.execute("insert into ent_fts(id, kind, title, body) values (?,?,?,?)", (e["id"], e["kind"], e["title"], body))
                for r, tos in e["rels"].items():
                    con.executemany("insert into edges values (?,?,?,?)", [(e["id"], r, t, rel) for t in tos])
                stats["entities"] += 1
        if kind == "doc":
            ent = _doc_entity(cfg, f, rel)
            if ent is not None:
                derived.append((rel, ent))
        con.execute("insert or replace into docs values (?,?,?)", (rel, sha, kind))
    _index_derived(cfg, con, derived, stats)
    if cfg.get("index", "embed"):  # embed every section that has no vector yet (new, changed, or the hook was just set)
        todo = con.execute("select sec.rowid, sec.body from sec left join vec on vec.sid = sec.rowid "
                           "where vec.sid is null").fetchall()
        for sid, vec in embed_texts(cfg, [(str(s), b) for s, b in todo]).items():
            con.execute("insert into vec(sid, v) values (?, ?)", (int(sid), json.dumps([round(x, 5) for x in vec])))
            stats["embedded"] += 1
    con.commit()
    return stats


def drop_doc(con, rel: str) -> None:
    con.execute("delete from vec where sid in (select rowid from sec where path = ?)", (rel,))
    con.execute("delete from sec where path = ?", (rel,))
    ids = [r[0] for r in con.execute("select id from ent where path = ?", (rel,))]
    for i in ids:
        con.execute("delete from ent_fts where id = ?", (i,))
    con.execute("delete from ent where path = ?", (rel,))
    con.execute("delete from edges where path = ?", (rel,))
    con.execute("delete from docs where path = ?", (rel,))


def fts_query(text: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9]+", text) if w.lower() not in STOP and (len(w) > 2 or w.isupper() or w.isdigit())]
    return " OR ".join(f'"{w}"' for w in dict.fromkeys(words))


def embed_texts(cfg: Cfg, items: list[tuple[str, str]]) -> dict[str, list[float]]:
    """The optional `[index] embed` hook: a command that reads JSON lines {"id","text"} on stdin and answers JSON lines
    {"id","vec"} on stdout, one per input. The kernel stays stdlib-only; without the hook the index is lexical."""
    cmd = cfg.get("index", "embed", "")
    if not cmd or not items:
        return {}
    inp = "".join(json.dumps({"id": i, "text": t}) + "\n" for i, t in items)
    r = subprocess.run(cmd, shell=True, cwd=cfg.root, input=inp, capture_output=True, text=True)
    if r.returncode != 0:
        die(f"[index] embed hook failed ({r.returncode}): {r.stderr.strip()[:300]}", ERR)
    out = {}
    for line in r.stdout.splitlines():
        if line.strip():
            o = json.loads(line)
            out[o["id"]] = o["vec"]
    if any(i not in out for i, _ in items):
        die(f"[index] embed hook returned no vector for {sum(i not in out for i, _ in items)} input(s)", ERR)
    return out


def cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def _doc_entity(cfg: Cfg, f: Path, rel: str) -> dict | None:
    """A front-matter or record-shaped file becomes a first-class index entity.

    Returns {id, kind, state, title, path, fts_body, edge_specs, mentions} or None when the
    file declares no identity worth a node. Edge specs are (rel, raw-target) pairs from
    front-matter; mentions are id-shaped tokens in the body — both resolved to entity ids
    in `_index_derived`, after every changed file's entities are known.
    """
    text = read(f)
    fm = frontmatter(text)
    rid = fm.get("id") or fm.get("ID")
    stem = f.stem
    m = re.match(r"^([A-Za-z]+(?:-[A-Za-z]+)*-\d{1,6})\b", stem)
    if not rid and m:
        rid = m.group(1)
    in_record = any(rel.startswith(cfg.rel(d).rstrip("/") + "/")
                    for role in ("decisions", "regressions") for d in cfg.record_dirs(role))
    if not rid and not in_record:
        return None
    eid = rid or f"doc:{rel}"
    kind = (fm.get("kind") or fm.get("type") or "").strip().lower()
    if not kind:
        kind = ("decision" if re.search(r"(^|-)AD-", eid) else
                "regression" if re.search(r"(^|-)RG-", eid) else "doc")
    state = (fm.get("status") or fm.get("Status") or fm.get("state") or "active").strip().lower()
    title = (fm.get("Title") or fm.get("title") or fm.get("name") or "").strip()
    if not title:
        h = re.search(r"^#\s+(.+)$", text, re.M)
        title = h.group(1).strip() if h else stem
    edge_specs = []
    for k, v in fm.items():
        relname = REL_FIELD.get(str(k).strip().lower().replace(" ", "_"))
        if relname and v:
            edge_specs += [(relname, t.strip("`'\"")) for t in re.split(r"[,\s]+", str(v)) if t.strip("`'\"")]
    mentions = list(dict.fromkeys(t for t in _MENTION.findall(text[:40000]) if t != eid))[:_MAX_FILE_MENTIONS]
    body = text.split("---", 2)[-1][:1200] if text.startswith("---") else text[:1200]
    return {"id": eid, "kind": kind, "state": state, "title": title, "path": rel,
            "fts_body": f"{title} {' '.join(map(str, fm.values()))} {body[:800]}",
            "edge_specs": edge_specs, "mentions": mentions}


def _resolve_dst(cfg: Cfg, src_rel: str, tok: str, ids: set[str]) -> str | None:
    """A front-matter target is an entity id, a repo-relative path, or a sibling path."""
    tok = tok.strip().rstrip(".,;")
    if not tok:
        return None
    if tok in ids:
        return tok
    cand = Path(tok)
    if not cand.is_absolute() and ("/" in tok or tok.endswith(".md")):
        for base in (cfg.root, cfg.root / Path(src_rel).parent):
            try:
                rel = cfg.rel((base / cand).resolve())
            except (OSError, ValueError):
                continue
            if f"doc:{rel}" in ids:
                return f"doc:{rel}"
    return tok if _IDISH.match(tok) and tok in ids else None


def _index_derived(cfg: Cfg, con, derived: list[tuple[str, dict]], stats: dict) -> None:
    """Insert the collected doc/record entities and resolve their edges against the
    now-complete id set (kind entities plus every derived one)."""
    if not derived:
        return
    ids = {r[0] for r in con.execute("select id from ent")}
    accepted = []
    for rel, ent in derived:
        row = con.execute("select path from ent where id=?", (ent["id"],)).fetchone()
        if row and row[0] != rel:
            continue  # a declared-kind entity already owns this id; the cache yields
        con.execute("insert or replace into ent values (?,?,?,?,?)",
                    (ent["id"], ent["kind"], ent["state"], ent["title"], rel))
        con.execute("delete from ent_fts where id=?", (ent["id"],))
        con.execute("insert into ent_fts(id, kind, title, body) values (?,?,?,?)",
                    (ent["id"], ent["kind"], ent["title"], ent["fts_body"]))
        ids.add(ent["id"])
        accepted.append((rel, ent))
        stats["entities"] += 1
    budget = _MAX_FILE_EDGES * max(1, len(accepted))
    edges = 0
    for rel, ent in accepted:
        seen = set()
        specs = ent["edge_specs"] + [("relates_to", t) for t in ent["mentions"]]
        for rname, tok in specs:
            dst = _resolve_dst(cfg, rel, tok, ids)
            if dst is None or dst == ent["id"] or (ent["id"], rname, dst) in seen:
                continue
            seen.add((ent["id"], rname, dst))
            con.execute("insert into edges values (?,?,?,?)", (ent["id"], rname, dst, rel))
            edges += 1
            if edges >= budget:
                break
        if edges >= budget:
            break
    stats["edges"] = con.execute("select count(*) from edges").fetchone()[0]


def graph_context(con, ids: list[str], per: int = 8, total: int = 8) -> list[dict]:
    """Bounded 1-hop neighbourhood of the matched entities: the graph answer beside BM25."""
    out, seen = [], set()
    for i in ids[:4]:
        for s, r, d in con.execute("select src, rel, dst from edges where src=? or dst=? limit ?",
                                   (i, i, per * 2)):
            other = d if s == i else s
            key = (i, r, other)
            if key in seen:
                continue
            seen.add(key)
            out.append({"id": i, "rel": r, "other": other})
            if len(out) >= total:
                return out
    return out


def index_ask(cfg: Cfg, question: str, k: int = 6, depth: int = 0) -> tuple[list[tuple[float, Path, str, int, int, str]], list[dict]]:
    """BM25 over sections (heading weighted 3x) plus the nearest entities. With an embed hook, the BM25 pool is
    re-ranked by cosine. Same tuple shape as `ask_rank`. A `[genome] parent` scope contributes its
    own index hits at reduced weight — a child inherits, never outranks."""
    con = open_index(cfg)
    refresh_index(cfg, con)
    q = fts_query(question)
    if not q:
        return [], []
    rows = con.execute("select rowid, bm25(sec, 0.0, 3.0, 1.0), path, heading, a, b, body from sec where sec match ? "
                       "order by 2 limit ?", (q, max(k * 8, 40) if cfg.get("index", "embed") else k)).fetchall()
    hits = [(-s, cfg.root / p, h, int(a), int(b), body) for _, s, p, h, a, b, body in rows]
    if cfg.get("index", "embed") and rows:
        qv = embed_texts(cfg, [("q", question)])["q"]
        vecs = dict(con.execute(f"select sid, v from vec where sid in ({','.join('?' * len(rows))})",
                                [r[0] for r in rows]).fetchall())
        ranked = sorted(((cosine(qv, json.loads(vecs[r[0]])), h) for r, h in zip(rows, hits) if r[0] in vecs),
                        key=lambda t: -t[0])
        hits = [(round(c, 4), *h[1:]) for c, h in ranked[:k]]
    ents = [{"id": i, "kind": kd, "title": t, "score": round(-s, 1)} for s, i, kd, t in con.execute(
        "select bm25(ent_fts, 0.0, 0.0, 4.0, 1.0), id, kind, title from ent_fts where ent_fts match ? order by 1 limit ?", (q, k))]
    if ents:
        nb = graph_context(con, [e["id"] for e in ents])
        for e in ents:
            e["neighbors"] = [n for n in nb if n["id"] == e["id"]]
            e["origin"] = cfg.root.name
    if depth < 3:
        pc = parent_cfg(cfg)
        if pc is not None and pc.root != cfg.root:
            try:
                ph, pe = index_ask(pc, question, k, depth + 1)
            except Exception:
                ph, pe = [], []
            hits = sorted(hits + [(round(s * 0.9, 4), *rest) for s, *rest in ph], key=lambda t: -t[0])[:k]
            ents += [{**e, "origin": e.get("origin", pc.root.name)} for e in pe]
    return hits, ents


# ---- graph (undirected unless noted; edges are stored forward once)

def load_graph(cfg: Cfg) -> tuple[dict[str, dict], dict[str, set[str]], dict[str, set[str]], list[tuple[str, str, str]]]:
    """(entity info by id, undirected adjacency, directed adjacency, edges) from the index."""
    con = open_index(cfg)
    refresh_index(cfg, con)
    info = {i: {"kind": k, "state": s, "title": t} for i, k, s, t in con.execute("select id, kind, state, title from ent")}
    specs = kind_specs(cfg)

    def rel(s: str, r: str) -> dict:
        return specs.get(info[s]["kind"], {}).get("relations", {}).get(r, {})
    # a quarantined entity (retracted, tainted: not its initial state) is not relied on, so it bridges nothing
    dead = {i for i, v in info.items() if (k := specs.get(v["kind"], {})).get("quarantine")
            and v["state"] == k["quarantine"] and v["state"] != k.get("initial")}
    # `graph = false` edges (membership, provenance) are stored and linted but are not topology
    edges = [(s, r, d) for s, r, d in con.execute("select src, rel, dst from edges")
             if s in info and d in info and s not in dead and d not in dead and rel(s, r).get("graph", True) is not False]
    und: dict[str, set[str]] = {i: set() for i in info}
    out: dict[str, set[str]] = {i: set() for i in info}
    for s, r, d in edges:
        und[s].add(d); und[d].add(s)
        if not rel(s, r).get("symmetric"):  # a symmetric relation has no direction, so it cannot close a loop
            out[s].add(d)
    return info, und, out, edges


def project(info: dict[str, dict], und: dict[str, set[str]], out: dict[str, set[str]], kind: str):
    """The graph seen from one kind: two K nodes are adjacent when linked directly or through one non-K node
    (concept — claim — concept). The usual input to ABC discovery."""
    keep = {i for i in info if info[i]["kind"] == kind}

    def hop(adj, a):
        near = {b for b in adj[a] if b in keep}
        near |= {b for m in adj[a] if m not in keep for b in adj[m] if b in keep}
        return near - {a}
    return ({i: info[i] for i in keep}, {a: hop(und, a) for a in keep}, {a: hop(out, a) for a in keep})


def namespaces(cfg: Cfg, info: dict[str, dict], across: str) -> dict[str, str]:
    """Each node's namespace: the first target of relation `across` (a node that is such a target is its own
    namespace), else the value of field `across`. Nodes with neither have none and never count as crossing."""
    specs = kind_specs(cfg)
    if any(across in k["relations"] for k in specs.values()):
        ns: dict[str, str] = {}
        for s, d in open_index(cfg).execute("select src, dst from edges where rel = ? order by rowid", (across,)):
            ns.setdefault(s, d)
            ns.setdefault(d, d)
        return ns
    if not any(across in k["fields"] for k in specs.values()):
        die(f"--across `{across}` is neither a relation nor a field of any kind")
    ents, _ = load_entities(cfg)
    return {i: e["fields"][across] for i, e in ents.items() if i in info and e["fields"].get(across)}


def bfs_path(adj: dict[str, set[str]], a: str, b: str) -> list[str] | None:
    prev, queue = {a: None}, [a]
    for n in queue:
        if n == b:
            path = []
            while n is not None:
                path.append(n); n = prev[n]
            return path[::-1]
        for m in sorted(adj.get(n, ())):
            if m not in prev:
                prev[m] = n; queue.append(m)
    return None


def betweenness(adj: dict[str, set[str]]) -> dict[str, float]:
    """Brandes. Exact up to a few thousand nodes; callers cap the node count."""
    bc = {v: 0.0 for v in adj}
    for s in adj:
        stack, pred, sigma, dist, q = [], {v: [] for v in adj}, dict.fromkeys(adj, 0), dict.fromkeys(adj, -1), [s]
        sigma[s], dist[s] = 1, 0
        for v in q:
            stack.append(v)
            for w in adj[v]:
                if dist[w] < 0:
                    dist[w] = dist[v] + 1; q.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]; pred[w].append(v)
        delta = dict.fromkeys(adj, 0.0)
        for w in reversed(stack):
            for v in pred[w]:
                delta[v] += sigma[v] / sigma[w] * (1 + delta[w])
            if w != s:
                bc[w] += delta[w]
    return {v: b / 2 for v, b in bc.items()}


def find_bridges(adj: dict[str, set[str]]) -> list[tuple[str, str]]:
    """Edges whose removal disconnects their component (iterative Tarjan low-link)."""
    disc, low, out, t = {}, {}, [], 0
    for root in adj:
        if root in disc:
            continue
        disc[root] = low[root] = t = t + 1
        stack = [(root, None, iter(sorted(adj[root])))]
        while stack:
            v, parent, it = stack[-1]
            for w in it:
                if w == parent:
                    continue
                if w in disc:
                    low[v] = min(low[v], disc[w])
                else:
                    disc[w] = low[w] = t = t + 1
                    stack.append((w, v, iter(sorted(adj[w]))))
                    break
            else:
                stack.pop()
                if stack:
                    u = stack[-1][0]
                    low[u] = min(low[u], low[v])
                    if low[v] > disc[u]:
                        out.append((u, v))
    return out


def find_cycles(out: dict[str, set[str]]) -> list[list[str]]:
    """Strongly connected components of size > 1 (and self-loops) in the directed graph: knots that feed themselves."""
    index, low, on, stack, res, counter = {}, {}, set(), [], [], [0]

    def strong(v):
        work = [(v, iter(sorted(out[v])))]
        index[v] = low[v] = counter[0]; counter[0] += 1; stack.append(v); on.add(v)
        while work:
            u, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]; counter[0] += 1; stack.append(w); on.add(w)
                    work.append((w, iter(sorted(out[w]))))
                    break
                elif w in on:
                    low[u] = min(low[u], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[u])
                if low[u] == index[u]:
                    comp = []
                    while True:
                        w = stack.pop(); on.discard(w); comp.append(w)
                        if w == u:
                            break
                    if len(comp) > 1 or u in out[u]:
                        res.append(sorted(comp))

    for v in sorted(out):
        if v not in index:
            strong(v)
    return res


def open_triads(und: dict[str, set[str]], limit: int, keep=None, max_degree: int = 0) -> list[tuple[str, str, list[str]]]:
    """Pairs (A, C) with no edge between them that share neighbours B: the unseen connection worth testing (ABC discovery).
    `max_degree` drops a hub B (degree above the cap) as a via-node: a mechanism that touches everything
    explains everything and predicts nothing."""
    shared: dict[tuple[str, str], list[str]] = {}
    for b, ns in und.items():
        if max_degree and len(ns) > max_degree:
            continue
        ns = sorted(ns)
        for i, a in enumerate(ns):
            for c in ns[i + 1:]:
                if c not in und[a] and (keep is None or keep(a, c)):
                    shared.setdefault((a, c), []).append(b)
    ranked = sorted(shared.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [(a, c, bs) for (a, c), bs in ranked[:limit]]


def label(info: dict[str, dict], i: str) -> str:
    return f"{i} {info[i]['title'][:50]}".rstrip() if i in info else i


def ontology_only(und: dict[str, set[str]], edges: list[tuple[str, str, str]]) -> set[str]:
    """Taxonomy parents: `is_a`/`part_of` targets that carry NO claim edge of their own.

    WHY. A category parent ("Neurological substrate") is a `concept` like any other, so it enters the
    graph and pairs against every sibling through one child. MEASURED 2026-11-25 on a throwaway copy:
    three `is_a` edges left the triad count at 10 while introducing
    `IIEF-EF ?—? Neurological substrate via Pudendal nerve compression` — a taxonomy artifact `lint`
    cannot see and a reader cannot tell from a real bridge.

    THE TEST IS STRUCTURAL, AND THE FIRST TWO FORMS WERE WRONG IN OPPOSITE DIRECTIONS:
      * source-side only → excluded all 21 children, 10 triads → 0 (a false negative from the flag);
      * target + ancestor closure → pulled in real concepts, also 10 → 0.
    A parent is a node that is POINTED AT by `is_a`/`part_of` and has no `claim` edge: it was minted to
    hold the taxonomy, so nothing was ever observed about it. A child has a claim edge and stays.
    """
    claim_n = {a for a, r, _ in edges if r == "claim"}
    parents = {d for _, r, d in edges if r in ("is_a", "part_of") and d in und}
    return {n for n in parents if n not in claim_n}


def polarity(cfg: Cfg, und: dict[str, set[str]]) -> dict[tuple[str, str], str]:
    """direction of each edge, from the `claim` entities that carry it. An edge with no claim behind it is
    absent from the map, so `--signed` treats it as compatible rather than as a conflict."""
    if "claim" not in kind_specs(cfg):
        return {}
    ents, _ = load_entities(cfg)
    out: dict[tuple[str, str], str] = {}
    opposing: dict[tuple[str, str], set[str]] = {}
    for e in ents.values():
        if e["kind"] != "claim":
            continue
        d = e["fields"].get("direction")
        if not d or d in ("unclear", "mixed", "associated"):
            continue
        # KEY ON THE CONCEPT PAIR, not on the claim id. The `--signed` filter in cmd_graph
        # looks up `pol.get((a, b))` / `pol.get((b, c))` where a, b, c are all concept ids from
        # `open_triads` — so a key of (claim_id, concept) is never read and the flag silently
        # filtered nothing (measured 2026-12-01: `graph gaps --kind concept --signed` returned
        # the same 180 triads and dropped no via-node, the only difference being via-list order).
        # subject → object IS the direction of that claim's assertion, and it is the pair the
        # filter needs.
        for s in e["rels"].get("subject", []):
            for t in e["rels"].get("object", []):
                opposing.setdefault((s, t), set()).add(d)
    # A pair that two claims assert in OPPOSITE directions is not one direction. Overwriting by
    # iteration order would silently pick whichever claim loaded last, so a corpus with a real
    # disagreement would look resolved (measured 2026-12-01: 9 concept pairs carry conflicting
    # directions, e.g. CO-0001→CO-0002 both `no-effect` and `increases`). `mixed` is the enum value
    # `polarity()`'s own skip-list already treats as "no polarity asserted", and the filter in
    # cmd_graph then keeps the triad instead of dropping it on an artefact of file order.
    for (s, t), ds in opposing.items():
        out[(s, t)] = ds.pop() if len(ds) == 1 else "mixed"
    return out


def cmd_graph(args) -> None:
    # Wave-3: `genome graph install|update|check-update|status|rollup` is the
    # Graphify cache surface (16i_graphify.py); the entity-graph queries below
    # own every other subcommand. The names do not collide.
    if args.query in GRAPHIFY_SUBCMDS:
        return cmd_graphify(args)
    cfg = find_cfg()
    info, und, out, edges = load_graph(cfg)
    if not info:
        die("no entities in the index — declare [kinds.*] in genome.toml or give records front-matter ids")
    if args.kind:
        if args.kind not in kind_specs(cfg):
            die(f"no kind `{args.kind}`")
        info, und, out = project(info, und, out, args.kind)
    ns = namespaces(cfg, info, args.across) if args.across else {}

    def crosses(a: str, b: str) -> bool:
        return not args.across or (a in ns and b in ns and ns[a] != ns[b])
    q = args.query
    res: object
    if q in ("neighbors", "path"):
        if args.a not in info:
            die(f"no entity `{args.a}`" + (f" of kind `{args.kind}`" if args.kind else ""))
    if q == "neighbors":
        seen, frontier, layers = {args.a}, [args.a], []
        for _ in range(args.depth):
            nxt = sorted({m for n in frontier for m in und[n]} - seen)
            seen |= set(nxt); frontier = nxt
            layers.append(nxt)
        res = {"id": args.a, "layers": layers}
        text = [f"depth {d + 1}: " + ", ".join(label(info, i) for i in ly) for d, ly in enumerate(layers) if ly] or ["(isolated)"]
    elif q == "path":
        if not args.b or args.b not in info:
            die("path needs two entity ids: graph path <a> <b>")
        p = bfs_path(und, args.a, args.b)
        res, text = {"path": p}, [" → ".join(label(info, i) for i in p) if p else "no path"]
    elif q == "hubs":
        # Betweenness is Brandes, O(V·E); past HUB_NODE_CAP it would block for many seconds on a large
        # map, so degree still ranks the hubs and the column reports 0.0 rather than blocking. Saying so
        # matters: a silent 0.0 reads as "nothing passes through here", which is a different claim from
        # "not computed". The flag rides along in the JSON rows too, so a caller cannot read the zero
        # as a measurement.
        capped = len(und) > HUB_NODE_CAP
        bc = dict.fromkeys(und, 0.0) if capped else betweenness(und)
        cross = {i: sum(1 for m in und[i] if crosses(i, m)) for i in und}
        pool = [i for i in und if cross[i]] if args.across else [i for i in und if und[i]]  # a node with no edges is no hub
        rows = sorted(pool, key=lambda i: (-cross[i], -len(und[i]), -bc[i], i) if args.across else (-len(und[i]), -bc[i], i))[:args.top]
        res = [{"id": i, "degree": len(und[i]), "betweenness": round(bc[i], 1), **({"across": cross[i]} if args.across else {}), **({"capped": True} if capped else {})} for i in rows]
        # `--kind` only helps when the projection actually shrinks: on a map that is one kind it does
        # not, so name the two ways that do rather than promising the one that may not.
        hint = (f"narrow it: `--kind <k>` (if several kinds are present) or `--across <relation>`, "
                f"or raise HUB_NODE_CAP") if capped else ""
        note = f"{len(und)} nodes: betweenness not computed above {HUB_NODE_CAP} — ranked by degree only; " + hint
        text = [note] if capped else []
        text += [(f"across {cross[i]:3} " if args.across else "") + f"deg {len(und[i]):3} btw {bc[i]:7.1f}  {label(info, i)}" for i in rows]
    elif q == "cycles":
        cs = [c for c in find_cycles(out) if not args.across or len({ns.get(i) for i in c} - {None}) > 1]
        res, text = cs, [" ⟲ ".join(c) for c in cs] or ["no cycles"]
    elif q == "bridges":
        bs = [(a, b) for a, b in find_bridges(und) if crosses(a, b)]
        res, text = bs, [f"{label(info, a)} — {label(info, b)}" for a, b in bs] or ["no bridges"]
    elif q == "gaps":
        pool = und
        if getattr(args, "exclude_ontology", False):
            drop = ontology_only(und, edges)
            if drop:
                # EXCLUDE FROM BOTH SIDES, not just the via-node pool. `open_triads` indexes
                # `und[a]` for its endpoints, so leaving a dropped node as an endpoint raises a
                # KeyError (measured 2026-11-25 on the C4a probe). A taxonomy parent is not an
                # endpoint either: "IIEF-EF ?—? Neurological substrate" is not a bridge.
                pool = {n: (ns - drop) for n, ns in und.items() if n not in drop}
                note_ont = [f"{len(drop)} taxonomy-only node(s) excluded: "
                             f"{', '.join(sorted(drop)[:4])}{'…' if len(drop) > 4 else ''}"]
            else:
                note_ont = ["no taxonomy-only node found — nothing excluded"]
        else:
            note_ont = []
        tr = open_triads(pool, args.top, crosses if args.across else None, args.max_degree)
        if args.signed:
            pol = polarity(cfg, und)
            kept = []
            for a, c, bs in tr:
                ok = [b for b in bs if not pol.get((a, b)) or not pol.get((b, c)) or pol[(a, b)] == pol[(b, c)]]
                if ok:
                    kept.append((a, c, ok))
            tr = kept
        res = [{"a": a, "c": c, "via": bs} for a, c, bs in tr]
        note = note_ont
        if args.max_degree:
            note += [f"via-nodes above degree {args.max_degree} suppressed as hubs"]
        if args.signed:
            note += ["signed: a via-node whose two edges point opposite ways is dropped (an inhibitor and an activator of the same pathway are not the same bridge)"]
        text = note + ([f"{label(info, a)}  ?—?  {label(info, c)}   via {', '.join(bs[:4])}" for a, c, bs in tr] or ["no open triads"])
    else:
        die("graph query: neighbors | path | hubs | cycles | bridges | gaps")
    if args.json:
        jprint(res)
    else:
        print("\n".join(text))


def _place_doc(cfg, args, *, _index_ask=index_ask, _con=None) -> dict:
    """The `place` document: file-placement rows for `--file`, else candidate
    kinds / nearest entities / sections / proposed edges for text.

    Same computation `cmd_place`/`_place_file` always ran, returned as a dict so
    the MCP `genome_place` tool shares it. `_index_ask` and `_con` are injectable:
    the read-only MCP path passes a `mode=ro` sqlite connection and a no-refresh
    index query, so a tool call never rebuilds `.genome/index.db`. `_con=None`
    keeps the CLI's open+refresh behaviour byte-for-byte.
    """
    if _arg(args, "file", None):
        name = str(_arg(args, "file"))
        return {"name": name, "candidates": place_file_rows(cfg, name)[:4],
                "near_duplicates": place_duplicates(cfg, name)}
    text = _join_query(_arg(args, "text", _arg(args, "question", "")))
    own_con = _con is None
    con = _con if _con is not None else open_index(cfg)
    if own_con:
        refresh_index(cfg, con)
    q = fts_query(text)
    near = [(round(-s, 1), i, kd, st, t) for s, i, kd, st, t in con.execute(
        "select bm25(ent_fts, 0.0, 0.0, 4.0, 1.0), ent_fts.id, ent_fts.kind, ent.state, ent_fts.title from ent_fts "
        "join ent on ent.id = ent_fts.id where ent_fts match ? order by 1 limit ?",
        (q, int(_arg(args, "k", 8) or 8)))] if q else []
    res = _index_ask(cfg, text, 2) if q else ([], [])
    secs = [(cfg.rel(p), a, h) for _, p, h, a, _, _ in (res[0] if res else [])]
    kinds: dict[str, float] = {}
    for s, _, kd, _, _ in near:
        kinds[kd] = kinds.get(kd, 0) + s
    specs = kind_specs(cfg)
    ranked = sorted(kinds, key=lambda x: -kinds[x])
    # proposed edges: for each declared kind, relations whose allowed targets include a nearby entity's kind
    props = []
    for name, k in specs.items():
        for r, rs in k["relations"].items():
            allowed = [t for t in str(rs.get("to", "*")).split("|") if t]
            for s, i, kd, _, t in near[:5]:
                if "*" in allowed or kd in allowed:
                    props.append({"if_new_kind": name, "relation": r, "target": i, "target_title": t})
    return {"candidate_kinds": ranked or list(specs),
            "nearest": [{"id": i, "kind": kd, "state": st, "title": t, "score": s}
                        for s, i, kd, st, t in near],
            "sections": [{"path": p, "line": a, "heading": h} for p, a, h in secs],
            "proposed_edges": [p for p in props if not ranked or p["if_new_kind"] == ranked[0]][:8]}


def cmd_place(args) -> None:
    """Where does this land. Two questions, one command: `place "<text>"` places a THING (kinds,
    nearest entities, proposed edges) and `place --file <name>` places a FILE (which directory
    owns it, what it must be named, and when something like it already exists). Nothing is written."""
    if getattr(args, "file", None):
        return _place_file(args)
    cfg = find_cfg()
    out = _place_doc(cfg, args)
    if args.json:
        jprint(out)
        return
    print("candidate kinds: " + ", ".join(out["candidate_kinds"]))
    for n in out["nearest"]:
        print(f"  near {n['score']:6.1f}  {n['id']} [{n['state']}] {n['title'][:60]}")
    for s in out["sections"]:
        print(f"  doc  {s['path']}:{s['line']}  § {s['heading'][:60]}")
    by_target: dict[tuple, list[str]] = {}
    for p in out["proposed_edges"]:  # one line per nearby entity, the candidate relations joined
        by_target.setdefault((p["if_new_kind"], p["target"], p["target_title"]), []).append(p["relation"])
    for (kd, tid, ttl), rels in by_target.items():
        print(f"  edge: new {kd} → {tid} ({ttl[:40]}) via {' | '.join(rels)}")
    print("then: `genome new <kind> …` and `genome link <new> <relation> <target>`")

# `place --file` answers "where does a file named `plan` belong", a different question from
# "where does this text land". Both are where-does-this-go, so they share a command: `--file`
# picks the branch rather than adding one.
ROLE_HINTS = {          # role → (what belongs there, how it must be named)
    "plans": ("a dated plan: what will be attempted, and what would falsify it", "{YYYY-MM-DD}-{slug}.md"),
    "audits": ("a dated audit: what was found, and the evidence for each finding", "{YYYY-MM-DD}-{slug}.md"),
    "decisions": ("a decision record: the ruling, the alternative rejected, and why", "{PREFIX}-NNN.md (e.g. AD-001)"),
    "regressions": ("a defect that must never come back, with the check that catches it", "{PREFIX}-NNN.md (e.g. RG-001)"),
    "asks": ("an open question the operator must answer", "Q-NN.md"),
    "hypotheses": ("a hypothesis with its falsifier declared before the run", "{PREFIX}-NNN.md"),
    "prereg": ("a frozen pre-registration: the spec, before the data exists", "{PREFIX}-NNN.md"),
    "scripts": ("a command an operator or a check runs", "{slug}.py, {slug}.sh"),
    "docs": ("prose a reader needs: what a thing is, or how to operate it", "{slug}.md"),
    "state": ("the durable handoff: what is true now", "STATE.md (generated, never hand-edited)"),
    "worklog": ("an append-only dated entry", "the worklog file itself (never a new file)"),
}
_SUFFIX_ROLES = ((".py", "scripts"), (".sh", "scripts"), (".ps1", "scripts"), (".md", "docs"), (".toml", "root"))


def _tok(text: str) -> set[str]:
    """Words of a name, camelCase and snake_case split: `validateXML` is two words, not one."""
    return {t for t in text.lower().replace("-", " ").replace("_", " ").replace(".", " ").split() if len(t) >= 3}


def place_file_rows(cfg, name: str) -> list[dict]:
    """The directories that own a file named `name`, ranked by how well they fit.

    Ranked, not deduced: a `validate-xml.py` matches both `scripts` (it is a command) and
    `docs` (its name says nothing about either), so the answer is a list with the fit named.
    A repo with no directory policy still gets its [paths] roles ranked for it, because
    `dir_roles` merges the derived roles under the declared ones.
    """
    roles = dir_roles(cfg)
    toks = _tok(name)
    rows: list[dict] = []
    for rel, role in sorted(roles.items()):
        if not rel:
            continue
        rtoks = {role} | (_tok(role) or _tok(rel))
        hit = len(toks & rtoks)
        why = f"holds {role}" if hit else f"role `{role}`"
        hint = ROLE_HINTS.get(role) or ROLE_HINTS.get(rel) or ("—", "{slug}.md")
        rows.append({"dir": rel + "/", "role": role, "score": hit, "why": why,
                     "naming": hint[1], "content": hint[0]})
    # the file's own extension names a kind: a .py is a command, a .md is prose. That is the
    # strongest signal there is, so it outranks every name coincidence.
    for ext, kind in _SUFFIX_ROLES:
        if name.lower().endswith(ext):
            for r in rows:
                if r["role"] == kind:
                    r["score"] += 4
                    r["why"] += f" (a {ext} file is {kind})"
                    break
    return sorted(rows, key=lambda r: (-r["score"], r["dir"]))


def place_duplicates(cfg, name: str) -> list[str]:
    """Files that already answer what this one would: at least half of one side's words shared."""
    toks = _tok(name)
    if not toks:
        return []
    out: list[str] = []
    for f in _files_under(cfg, ""):
        b = _tok(f.rsplit("/", 1)[-1])
        if b and (len(toks & b) * 2 >= min(len(toks), len(b))):
            out.append(cfg.rel(cfg.root / f))
    return sorted(out)[:3]


def _place_file(args) -> None:
    cfg = find_cfg()
    doc = _place_doc(cfg, args)
    name, rows, dupes = doc["name"], doc["candidates"], doc["near_duplicates"]
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(f"where does a file named `{name}` belong")
    for r in rows:
        print(f"  {r['dir']:24} {r['role']:12} {r['score']:>2}  {r['why']}")
    if rows:
        print(f"  name it {rows[0]['naming']}, and it holds {rows[0]['content']}")
    for d in dupes:
        print(f"  near-duplicate: `{d}` — link to it, or say in the new file why both exist")
    if not cfg.get("ops", "dir_roles"):
        print("  (no ops.dir_roles declared: add it to name the directory that owns this picture)")



def cmd_index(args) -> None:
    cfg = find_cfg()
    if args.rebuild:
        index_path(cfg).unlink(missing_ok=True)
    con = open_index(cfg)
    st = refresh_index(cfg, con)
    n = {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in ("docs", "sec", "ent", "edges")}
    print(f"index: {n['docs']} files · {n['sec']} sections · {n['ent']} entities · {n['edges']} edges "
          f"(this run: +{st['sections']} sections, +{st['entities']} entities, -{st['removed']} files"
          + (f", {st['embedded']} embedded" if st["embedded"] else "") + f") — {cfg.rel(index_path(cfg))}")


def cmd_impact(args) -> None:
    """What would moving <id> into a taint state flag? Follows the cascade one hop at a time: a pointer that lint would
    flag is assumed quarantined before the next hop, which is how the cascade runs in life. Reads only; writes nothing."""
    cfg = find_cfg()
    specs, (ents, _) = kind_specs(cfg), load_entities(cfg)
    if args.id not in ents:
        die(f"no entity `{args.id}`")
    root_kind = ents[args.id]["kind"]
    pointing = [(k, r, rs) for k in specs.values() for r, rs in k["relations"].items()
                if rs.get("taint") and (root_kind in str(rs.get("to", "")).split("|") or "*" in str(rs.get("to", "")))]
    state = args.to
    if not state:
        options = sorted({s for _, _, rs in pointing for s in rs["taint"] if s in specs[root_kind]["states"]})
        if len(options) != 1:
            die(f"`{root_kind}` can be tainted into {options or 'no state'}; say which: `genome impact {args.id} --to <state>`")
        state = options[0]
    elif specs[root_kind]["states"] and state not in specs[root_kind]["states"]:
        die(f"`{state}` is not a state of `{root_kind}` ({', '.join(specs[root_kind]['states'])})")
    hops, seen, frontier = [], {args.id}, [(args.id, state)]
    while frontier:
        found: dict[tuple[str, str], list[str]] = {}  # (state to move into, tainting id) → pointers
        nxt = []
        for tid, st in frontier:
            for e in ents.values():
                k = specs[e["kind"]]
                if e["id"] in seen or e["state"] == k.get("quarantine"):
                    continue
                if any(tid in e["rels"].get(r, []) and st in rs.get("taint", []) for r, rs in k["relations"].items()):
                    seen.add(e["id"])
                    found.setdefault((k.get("quarantine") or "(no quarantine state: unlink it)", tid), []).append(e["id"])
                    if k.get("quarantine"):
                        nxt.append((e["id"], k["quarantine"]))
        if not found:
            break
        hops.append(found)
        frontier = nxt
    if args.json:
        jprint({"id": args.id, "to": state, "hops": [[{"move_to": s, "evidence": t, "ids": ids} for (s, t), ids in h.items()] for h in hops]})
        return
    n = sum(len(i) for h in hops for i in h.values())
    print(f"impact of {args.id} → {state}: " + (f"{n} entit{'y' if n == 1 else 'ies'} flagged over {len(hops)} hop(s); nothing is changed by this command" if n else "nothing depends on it"))
    for i, h in enumerate(hops, 1):
        print(f"hop {i}" + ("" if i == 1 else f" (after hop {i - 1} is quarantined)"))
        for (s, t), ids in h.items():
            print(f"  {','.join(ids)}  →  genome move {','.join(ids)} {s} --evidence {t}" if s[0] != "(" else f"  {','.join(ids)}  {s}")


def dir_roles(cfg) -> dict[str, str]:
    """ops.dir_roles as {subtree → role}, with the derived roles merged UNDER it.

    The declared map wins: a repo that has written a policy gets exactly the policy it
    wrote, the way `legal_root_files` honours ops.root_files. The derived half adds the
    genome's own role directories, so `atlas` still says what a role dir IS on a repo
    that never heard of dir_roles.
    """
    out: dict[str, str] = {}
    for r, p in cfg.paths.items():
        if not p:
            continue
        rel = cfg.rel(Path(str(p))).rstrip("/")
        # a FILE role (AGENTS.md for `agents`) names a file, not a directory: putting it in
        # this map makes `atlas` list `AGENTS.md/` as a directory and `place --file` rank a
        # file as a home. Only a role that IS a directory belongs here.
        if rel and "/" not in rel and rel and (cfg.root / rel).is_dir():
            out[rel] = r
    # `scripts` is a place every repo has and `place --file` must answer for, yet no genome
    # [paths] role claims it — the roles describe what genome manages, not every directory a
    # build lives in. Without this, `place --file validate-xml.py` ranks only the [paths]
    # dirs, names docs/ for a script, and its own naming hint ("{slug}.py") points nowhere.
    # Read it from what the repo already declared: ops.code_roots when written, else the
    # conventional dir when it exists on disk. A declared dir_roles entry overrides both.
    src_root = None
    for c in (cfg.get("ops", "code_roots") or []):
        rel = cfg.rel(Path(str(c))).rstrip("/")
        if rel and (cfg.root / rel).is_dir():
            src_root = rel
            break
    if src_root is None and (cfg.root / "scripts").is_dir():
        src_root = "scripts"
    if src_root:
        out.setdefault(src_root, "scripts")
    out.update({k: v for k, v in (cfg.get("ops", "dir_roles") or {}).items()})
    return out


def _owner_of(cfg, rel: str, roles: dict[str, str], globs) -> str:
    """Who owns this subtree: ops.owner_globs wins, then the nearest declaring role."""
    if globs:
        for g, owner in globs.items():
            if gmatch(rel, str(g), cfg):
                return str(owner)
    for d in [rel] + ["/".join(rel.split("/")[:i]) for i in range(len(rel.split("/")) - 1, 0, -1)]:
        if d in roles:
            return roles[d]
    return "—"


def _files_under(cfg, rel: str) -> list[str]:
    if not rel:
        return [f for f in sh(cfg.root, "git", "ls-files", "-co", "--exclude-standard", "-z").split("\0") if f]
    f = sh(cfg.root, "git", "ls-files", "-co", "--exclude-standard", "-z", "--", rel).replace("\0", "\n")
    return [x for x in f.splitlines() if x and (cfg.root / x).exists() and not x.lower().endswith(tuple(HEAVY_DIRS))]


def role_homes(cfg) -> set[Path]:
    return {Path(str(cfg.path(r))).resolve() for r in cfg.paths}


def atlas_rows(cfg, base: str, depth: int) -> list[dict]:
    """One row per directory under `base`, to `depth`: role, live files, entrypoints, owner.

    Read-only and derived: the role is what the repo DECLARED (ops.dir_roles or a role
    path), the owner is who answers for it (ops.owner_globs), and the counts come from
    `git ls-files` so an ignored build dir never inflates them. Nothing here is stored,
    so there is no zone to drift.
    """
    roles = dir_roles(cfg)
    globs = cfg.get("ops", "owner_globs") or {}
    auto = cfg.get("ops", "code_globs") or []
    root = (cfg.root / base).resolve() if base else cfg.root.resolve()
    rows: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # a dot dir is state (`.pytest_cache`, `.venv`) or tool output (`dist/` is not, so
        # it stays): a map that lists every cache dir hides the directories a reader
        # actually asks about.
        dirnames[:] = sorted(d for d in dirnames
                             if d not in HEAVY_DIRS and not d.startswith((".", "__")))
        d = Path(dirpath)
        rel = cfg.rel(d) if d != cfg.root else ""
        # how deep, counted FROM `base`: `--path docs --depth 1` asks for docs' children,
        # so the bound is the depth inside the subtree, not the depth of the whole path.
        sub = "" if not base else rel[len(base.rstrip("/")):].lstrip("/")
        if sub.count("/") >= depth - (1 if base else 0) and not (base and rel == base.rstrip("/")):
            dirnames[:] = []
            continue    # `--path names its own row always, then `depth` levels under it
        if rel and (d.resolve() in role_homes(cfg) or rel in roles) and base and rel != base.rstrip("/"):
            continue    # asked for a subtree: a role dir inside it is a column, not a folder
        # the root row counts files AT the root, not the whole tree: a "198" under a dot
        # is the repo total, and a reader comparing two rows would compare a sum to a part.
        files = _files_under(cfg, rel) if rel else [f for f in _files_under(cfg, "") if "/" not in f]
        rows.append({
            "path": (rel + "/") if rel else ".",
            "role": roles.get(rel, "—") if rel else "root",
            "files": len(files),
            "entrypoints": sum(1 for f in files if f.lower().endswith((".py", ".sh", ".ps1"))
                               and any(gmatch(f, g, cfg) for g in auto)) if auto else 0,
            "owner": _owner_of(cfg, rel, roles, globs),
        })
    return rows


def cmd_atlas(args) -> None:
    """The directory map: one line per directory, the role it plays and who owns it. Nothing is written."""
    cfg = find_cfg()
    rows = atlas_rows(cfg, getattr(args, "path", "") or "", args.depth or 2)
    if args.json:
        jprint({"root": cfg.root.name, "rows": rows})
        return
    print(f"{'directory':32} {'role':12} {'files':>6} {'entry':>6}  owner")
    for r in rows:
        print(f"{r['path'][:32]:32} {r['role'][:12]:12} {r['files']:>6} {r['entrypoints']:>6}  {r['owner']}")
    print(f"{len(rows)} director{'y' if len(rows) == 1 else 'ies'} — roles come from ops.dir_roles and the "
          f"[paths] role map, owners from ops.owner_globs; `genome place --file <path>` names a canonical home")
