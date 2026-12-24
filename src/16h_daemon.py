# ---------------------------------------------------------------- daemon: mcp / serve / hooks
#
# Wave-3 P2-3. Three surfaces over the same read-only core:
#
#   genome mcp            newline-delimited JSON-RPC on stdio — the 7 read-only/
#                         plan-only tools an MCP host calls. Every failure is
#                         {"error": {"code", "message"}}; a traceback never
#                         reaches the wire.
#   genome serve          loopback-only ThreadingHTTPServer (127.0.0.1, [daemon]
#                         port default 47613): GET /health, POST /mcp (the same
#                         JSON-RPC dispatcher), GET /events (the watch feed).
#                         Optional bearer token from ~/.config/genome/daemon.token.
#                         The daemon NEVER writes repo files — it opens the
#                         index read-only and its watch loop only stats.
#   genome hooks install  post-commit / post-checkout hooks running
#                         `genome index --incremental` (+ `genome graph update`
#                         when [graph] enabled). Dry-run by default; --apply
#                         writes, preserving any existing hook body.

DAEMON_DEFAULT_PORT = 47613
MCP_PROTOCOL_VERSION = "2024-11-05"
_MCP_TOOLS = (
    "genome_status", "genome_lint", "genome_typology_check",
    "genome_remediate_plan", "genome_card", "genome_index_status",
    "genome_guard_decide", "genome_wake", "genome_ask", "genome_context",
    "genome_place",
)

# Retrieval telemetry tiers (Contract B.2): L0 orientation, L1 pointer, L2 body.
# The OpenViking #1549 collapse signature is an all-L0 call mix — this map is
# what makes it visible in hits.jsonl and genome_status.retrieval.
_MCP_TIERS = {
    "genome_status": "L0", "genome_lint": "L0", "genome_typology_check": "L0",
    "genome_remediate_plan": "L0", "genome_card": "L0", "genome_index_status": "L0",
    "genome_guard_decide": "L0", "genome_wake": "L0",
    "genome_ask": "L1", "genome_place": "L1", "genome_context": "L2",
}


# ---------------------------------------------------------------- shared read-only core

def _daemon_cfg() -> Cfg:
    cfg = find_cfg()
    cfg.need("daemon")
    return cfg


def _tool_error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def _mcp_status(cfg: Cfg, _args: dict) -> dict:
    tcfg = resolve_typology(cfg)
    return {"repo": repo_id(cfg), "root": str(cfg.root), "version": VERSION,
            "modules": sorted(cfg.modules), "git": is_git(cfg),
            "typology": {"enabled": tcfg["enabled"], "profile": tcfg["profile"]},
            "guard": {"module": "guard" in cfg.modules,
                      "mode": str(cfg.get("guard", "mode", "warn"))},
            "retrieval": _retrieval_summary(cfg)}


def _mcp_lint(cfg: Cfg, args: dict) -> dict:
    only = args.get("only") if isinstance(args.get("only"), str) else None
    found = run_lint(cfg, only=only, include_app=not bool(args.get("fast", True)))
    cap = int(args.get("limit", 200) or 200)
    return {"total": len(found), "findings": found[:cap],
            "truncated": len(found) > cap}


def _mcp_typology(cfg: Cfg, _args: dict) -> dict:
    out = lint_typology_profile(cfg)
    tcfg = resolve_typology(cfg)
    if tcfg["enabled"]:
        out += lint_typology(cfg)
    return {"enabled": tcfg["enabled"], "profile": tcfg["profile"],
            "findings": out, "total": len(out)}


def _mcp_remediate(cfg: Cfg, args: dict) -> dict:
    found = run_lint(cfg, only=args.get("only") if isinstance(args.get("only"), str) else None,
                     include_app=not bool(args.get("fast", True)))
    cap = int(args.get("limit", 200) or 200)
    groups: dict[str, list] = {}
    for f in found[:cap]:
        code = f[:4]
        cls = classify(code)
        groups.setdefault(cls, []).append(
            {"code": code, "class": cls, "agent_may_act": cls in AGENT_MAY_ACT,
             "meaning": CLASS_MEANING.get(cls, ""), "text": f})
    return {"total": len(found), "truncated": len(found) > cap,
            "classes": {k: v for k, v in sorted(groups.items())},
            "class_meanings": CLASS_MEANING}


def _mcp_card(cfg: Cfg, _args: dict) -> dict:
    return build_card(cfg)


def _mcp_index_status(cfg: Cfg, _args: dict) -> dict:
    p = index_path(cfg)
    if not p.is_file():
        return {"exists": False, "path": cfg.rel(p)}
    try:
        import sqlite3
        st = p.stat()
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
        try:
            counts = {t: con.execute(f"select count(*) from {t}").fetchone()[0]
                      for t in ("docs", "sec", "ent", "edges")}
        finally:
            con.close()
    except Exception as e:
        return {"exists": True, "path": cfg.rel(p), "error": str(e)}
    return {"exists": True, "path": cfg.rel(p), "bytes": st.st_size,
            "mtime": st.st_mtime, **counts}


def _mcp_guard_decide(cfg: Cfg, args: dict) -> dict:
    payload = args.get("tool_call")
    if not isinstance(payload, dict) and (
            args.get("tool_name") or args.get("tool_input")):
        payload = args  # a bare tool-call payload is accepted too
    if not isinstance(payload, dict):
        return _tool_error("bad_params", "genome_guard_decide needs {tool_call: {...}}")
    return guard_decide(payload)


# ---------------------------------------------------------------- read-only retrieval (Contract B)
#
# The four retrieval tools share one rule the rest of the daemon already keeps:
# NEVER write repo state. `.genome/index.db` is opened `mode=ro` and never
# refreshed — `genome index` owns rebuilds, and a missing index answers
# `{hits: [], index: "none", hint: "run genome index"}` instead of building one.


def _mcp_index_con(cfg: Cfg):
    """A read-only sqlite handle on .genome/index.db, or None when absent/broken."""
    p = index_path(cfg)
    if not p.is_file():
        return None
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
        con.execute("select count(*) from sec")
        return con
    except Exception:
        return None


def _mcp_index_ask(cfg: Cfg, question: str, k: int = 6, con=None):
    """`index_ask`'s read-only twin: BM25 over `sec` plus `ent_fts` entities with
    their 1-hop neighbours — no refresh, no embed hook, no parent scope (both can
    write or run repo-configured commands). Returns (hits, ents), or None when the
    index cannot be opened, so callers can answer `index: "none"`."""
    own = con is None
    if con is None:
        con = _mcp_index_con(cfg)
        if con is None:
            return None
    try:
        q = fts_query(question)
        if not q:
            return [], []
        rows = con.execute("select bm25(sec, 0.0, 3.0, 1.0), path, heading, a, b, body "
                           "from sec where sec match ? order by 1 limit ?", (q, k)).fetchall()
        hits = [(-s, cfg.root / p, h, int(a), int(b), body)
                for s, p, h, a, b, body in rows[:k]]
        ents = [{"id": i, "kind": kd, "title": t, "score": round(-s, 1)} for s, i, kd, t in con.execute(
            "select bm25(ent_fts, 0.0, 0.0, 4.0, 1.0), id, kind, title from ent_fts "
            "where ent_fts match ? order by 1 limit ?", (q, k))]
        if ents:
            nb = graph_context(con, [e["id"] for e in ents])
            for e in ents:
                e["neighbors"] = [n for n in nb if n["id"] == e["id"]]
                e["origin"] = cfg.root.name
        return hits, ents
    finally:
        if own:
            con.close()


def _index_none_doc(kind: str, **extra) -> dict:
    shapes = {
        "ask": {"routing": [], "entities": [], "hits": []},
        "context": {"entities": [], "hits": [], "truncated": False},
        "place": {"candidate_kinds": [], "nearest": [], "sections": [],
                  "proposed_edges": []},
    }
    return {**shapes[kind], "index": "none", "hint": "run genome index", **extra}


def _mcp_int(args: dict, name: str, default: int, lo: int, hi: int):
    """(value, error): an int in [lo, hi], or a bad_params message."""
    v = args.get(name, default)
    if v is None:
        return default, None
    if isinstance(v, bool):
        return None, f"{name} must be an integer"
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None, f"{name} must be an integer"
    if not lo <= n <= hi:
        return None, f"{name} must be between {lo} and {hi}"
    return n, None


def _mcp_bool(args: dict, name: str):
    v = args.get(name, False)
    return (v, None) if isinstance(v, bool) else (None, f"{name} must be a boolean")


def _mcp_reject_extra(args: dict, allowed: set[str], tool: str):
    extra = sorted(set(args) - allowed)
    if extra:
        return _tool_error("bad_params",
                           f"{tool}: unknown argument(s): {', '.join(extra)}")
    return None


def _cap_result(doc: dict, limit: int) -> dict:
    """Pop trailing items off the document's list fields until the serialized
    result fits `limit` bytes; `truncated: true` marks that it did."""
    def size() -> int:
        return len(json.dumps(doc, ensure_ascii=False, default=str).encode())
    if size() <= limit:
        return doc
    lists = [k for k in ("hits", "sections", "entities", "routing", "nearest",
                         "candidate_kinds", "proposed_edges", "worklog_tail",
                         "near_duplicates", "candidates")
             if isinstance(doc.get(k), list)]
    dropped = False
    while size() > limit:
        progressed = False
        for k in lists:
            if doc.get(k):
                doc[k].pop()
                dropped = progressed = True
                if size() <= limit:
                    break
        if not progressed:
            break
    if dropped:
        doc["truncated"] = True
    return doc


def _mcp_wake(cfg: Cfg, args: dict) -> dict:
    err = _mcp_reject_extra(args, set(), "genome_wake")
    if err:
        return err
    doc = _wake_doc(cfg, {})
    return _cap_result(doc, 16 * 1024)


def _mcp_ask(cfg: Cfg, args: dict) -> dict:
    err = _mcp_reject_extra(args, {"question", "k", "include_archive", "all"},
                            "genome_ask")
    if err:
        return err
    q = args.get("question")
    if not isinstance(q, str) or not q.strip():
        return _tool_error("bad_params", "genome_ask requires `question` (string)")
    k, err = _mcp_int(args, "k", 6, 1, 12)
    if err:
        return _tool_error("bad_params", err)
    for b in ("include_archive", "all"):
        v, err = _mcp_bool(args, b)
        if err:
            return _tool_error("bad_params", err)
    if args.get("all"):
        return _cap_result(_public_doc(_ask_doc(cfg, {"question": q, "k": k,
                                                      "all": True})), 32 * 1024)
    if _mcp_index_con(cfg) is None:
        return _index_none_doc("ask", question=q)
    doc = _public_doc(_ask_doc(
        cfg, {"question": q, "k": k, "index": True, "_index": True,
              "include_archive": bool(args.get("include_archive")), "all": False},
        _index_ask=_mcp_index_ask))
    doc["index"] = "fts5"
    return _cap_result(doc, 32 * 1024)


def _mcp_context(cfg: Cfg, args: dict) -> dict:
    err = _mcp_reject_extra(
        args, {"question", "path", "budget", "k", "for", "include_archive"},
        "genome_context")
    if err:
        return err
    q = args.get("question")
    has_q = isinstance(q, str) and bool(q.strip())
    p = args.get("path")
    has_p = isinstance(p, str) and bool(p.strip())
    if has_q == has_p:
        return _tool_error(
            "bad_params",
            "genome_context needs exactly one of `question` or `path`")
    budget, err = _mcp_int(args, "budget", 6000, 500, 24000)
    if err:
        return _tool_error("bad_params", err)
    k, err = _mcp_int(args, "k", 6, 1, 12)
    if err:
        return _tool_error("bad_params", err)
    fname = args.get("for")
    if fname is not None and not isinstance(fname, str):
        return _tool_error("bad_params", "`for` must be a string")
    inc_arch, err = _mcp_bool(args, "include_archive")
    if err:
        return _tool_error("bad_params", err)
    path = p.strip() if has_p else ""
    fpath = None
    if path:
        fp = path.split(":", 1)[0]
        fpath = _context_repo_file(cfg, fp)
        if fpath is None:
            return _tool_error("bad_params", f"{fp} is outside this repo")
        if ":" in path and not fpath.is_file():
            return _tool_error("bad_params", f"{fp} is not a file in this repo")
    range_mode = ":" in path
    file_mode = bool(path) and not range_mode and fpath is not None and fpath.is_file()
    need_index = not (range_mode or file_mode)
    query = q.strip() if has_q else ""
    if need_index and _mcp_index_con(cfg) is None:
        return _index_none_doc("context", query=query or path, budget=budget)
    doc = _context_doc(cfg, {"query": [], "question": query, "path": path,
                             "budget": budget, "k": k,
                             "for_name": (fname or "").strip().lower(),
                             "include_archive": inc_arch, "_index": True},
                       _index_ask=_mcp_index_ask)
    raw, ranked = doc.pop("_raw"), doc.pop("_hits")
    doc.pop("_for_unmatched", None)
    doc.pop("sections", None)
    hits, text_bytes, truncated = [], 0, len(ranked) > len(raw)
    for s, f, h, a, b, body in raw:
        t = body if isinstance(body, str) else ""
        n = len(t.encode())
        if text_bytes + n > 24 * 1024:  # hard cap on concatenated text
            truncated = True
            break
        text_bytes += n
        hits.append({"score": round(s, 1), "path": cfg.rel(f), "start": a,
                     "end": b, "heading": h, "bytes": n, "text": t})
    out = {"query": doc["query"], "budget": doc["budget"],
           "entities": doc["entities"], "hits": hits,
           "index": "fts5" if need_index else "na",
           "truncated": truncated}
    return _cap_result(out, 40 * 1024)


def _mcp_place(cfg: Cfg, args: dict) -> dict:
    err = _mcp_reject_extra(args, {"text", "file", "k"}, "genome_place")
    if err:
        return err
    t, f = args.get("text"), args.get("file")
    has_t = isinstance(t, str) and bool(t.strip())
    has_f = isinstance(f, str) and bool(f.strip())
    if has_t == has_f:
        return _tool_error("bad_params",
                           "genome_place needs exactly one of `text` or `file`")
    k, err = _mcp_int(args, "k", 8, 1, 20)
    if err:
        return _tool_error("bad_params", err)
    if has_f:
        doc = _place_doc(cfg, {"file": f.strip()})
        doc["index"] = "na"
        return _cap_result(doc, 24 * 1024)
    con = _mcp_index_con(cfg)
    if con is None:
        return _index_none_doc("place", text=t.strip())
    try:
        doc = _place_doc(cfg, {"text": t.strip(), "k": k},
                         _index_ask=_mcp_index_ask, _con=con)
    finally:
        con.close()
    doc["index"] = "fts5"
    return _cap_result(doc, 24 * 1024)


# ---------------------------------------------------------------- retrieval telemetry
#
# One JSONL row per tools/call under $XDG_CACHE_HOME/genome/retrieval/<repo-id>/.
# Runtime state only — never repo-tracked. A telemetry failure is swallowed:
# observability must never break a tool call.

_RETRIEVAL_MAX_LINES = 20000
_RETRIEVAL_KEEP_LINES = 10000


def _retrieval_dir(cfg: Cfg) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "genome" / "retrieval" / repo_id(cfg)


def _retrieval_log(cfg: Cfg, name: str, args, result, ms: float) -> None:
    try:
        q = ""
        if isinstance(args, dict):
            for key in ("question", "text", "path", "file", "query"):
                v = args.get(key)
                if isinstance(v, str) and v.strip():
                    q = v.strip()
                    break
                if isinstance(v, (list, tuple)):
                    q = " ".join(str(x) for x in v if x).strip()
                    if q:
                        break
        hits, top = 0, None
        if isinstance(result, dict):
            for key in ("hits", "sections", "nearest"):
                v = result.get(key)
                if isinstance(v, list):
                    hits += len(v)
            for key in ("hits", "nearest"):
                for e in result.get(key) or []:
                    if isinstance(e, dict) and isinstance(e.get("score"), (int, float)):
                        top = e["score"] if top is None else max(top, e["score"])
        row = {"ts": time.time(), "tool": name, "tier": _MCP_TIERS.get(name, "L0"),
               "repo": repo_id(cfg),
               "q_sha256": hashlib.sha256(q.encode()).hexdigest(),
               "q_len": len(q), "hits": hits, "top_score": top,
               "bytes": len(json.dumps(result, ensure_ascii=False,
                                       default=str).encode()),
               "ms": round(ms, 1),
               "index": result.get("index", "na") if isinstance(result, dict) else "na"}
        p = _retrieval_dir(cfg) / "hits.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if p.stat().st_size > 2_000_000:  # ~20k rows; count before paying the rewrite
            lines = p.read_text().splitlines()
            if len(lines) > _RETRIEVAL_MAX_LINES:
                atomic_write(p, "\n".join(lines[-_RETRIEVAL_KEEP_LINES:]) + "\n")
    except Exception:
        pass


def _retrieval_summary(cfg: Cfg) -> dict:
    """The collapse detector, one MCP call away: calls in the last 24h by tier."""
    out = {"calls_24h": 0, "by_tier": {"L0": 0, "L1": 0, "L2": 0},
           "last_call_ts": None}
    try:
        p = _retrieval_dir(cfg) / "hits.jsonl"
        if not p.is_file():
            return out
        cutoff = time.time() - 86400
        last = None
        with open(p) as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                ts = r.get("ts")
                if not isinstance(ts, (int, float)):
                    continue
                last = ts if last is None else max(last, ts)
                if ts >= cutoff:
                    out["calls_24h"] += 1
                    t = r.get("tier")
                    if t in out["by_tier"]:
                        out["by_tier"][t] += 1
        out["last_call_ts"] = last
    except Exception:
        pass
    return out


_MCP_IMPL = {
    "genome_status": _mcp_status,
    "genome_lint": _mcp_lint,
    "genome_typology_check": _mcp_typology,
    "genome_remediate_plan": _mcp_remediate,
    "genome_card": _mcp_card,
    "genome_index_status": _mcp_index_status,
    "genome_guard_decide": _mcp_guard_decide,
    "genome_wake": _mcp_wake,
    "genome_ask": _mcp_ask,
    "genome_context": _mcp_context,
    "genome_place": _mcp_place,
}

_MCP_SCHEMAS = {
    "genome_status": {"type": "object", "properties": {}, "additionalProperties": False},
    "genome_lint": {"type": "object", "properties": {
        "only": {"type": "string"}, "fast": {"type": "boolean", "default": True},
        "limit": {"type": "integer", "default": 200}},
        "additionalProperties": False},
    "genome_typology_check": {"type": "object", "properties": {}, "additionalProperties": False},
    "genome_remediate_plan": {"type": "object", "properties": {
        "only": {"type": "string"}, "fast": {"type": "boolean", "default": True},
        "limit": {"type": "integer", "default": 200}},
        "additionalProperties": False},
    "genome_card": {"type": "object", "properties": {}, "additionalProperties": False},
    "genome_index_status": {"type": "object", "properties": {}, "additionalProperties": False},
    "genome_guard_decide": {"type": "object", "properties": {
        "tool_call": {"type": "object"}}, "required": ["tool_call"],
        "additionalProperties": False},
    "genome_wake": {"type": "object", "properties": {},
                    "additionalProperties": False},
    "genome_ask": {"type": "object", "properties": {
        "question": {"type": "string"},
        "k": {"type": "integer", "default": 6, "minimum": 1, "maximum": 12},
        "include_archive": {"type": "boolean", "default": False},
        "all": {"type": "boolean", "default": False}},
        "required": ["question"], "additionalProperties": False},
    "genome_context": {"type": "object", "properties": {
        "question": {"type": "string"}, "path": {"type": "string"},
        "budget": {"type": "integer", "default": 6000,
                   "minimum": 500, "maximum": 24000},
        "k": {"type": "integer", "default": 6, "minimum": 1, "maximum": 12},
        "for": {"type": "string"},
        "include_archive": {"type": "boolean", "default": False}},
        "additionalProperties": False},
    "genome_place": {"type": "object", "properties": {
        "text": {"type": "string"}, "file": {"type": "string"},
        "k": {"type": "integer", "default": 8, "minimum": 1, "maximum": 20}},
        "additionalProperties": False},
}


def _mcp_tools_list() -> list[dict]:
    desc = {
        "genome_status": "repo id, modules, typology profile, guard mode — one-call orientation",
        "genome_lint": "run the enabled-module lint and return findings (read-only)",
        "genome_typology_check": "typology profile checks + E601-E603/W603-W606 findings",
        "genome_remediate_plan": "lint findings joined to remediation classes (plan only, never acts)",
        "genome_card": "the repo's federation card (build_card, read-only)",
        "genome_index_status": ".genome/index.db presence, size, row counts (read-only sqlite)",
        "genome_guard_decide": "the guard pipeline verdict for one tool-call payload",
        "genome_wake": "orientation document (wake --json fields + worklog_tail), 16KB cap",
        "genome_ask": "question → pointer hits {score,path,start,end,heading}, no bodies, 32KB cap",
        "genome_context": "question or path → budget-packed section text, 24KB text cap",
        "genome_place": "text or file name → candidate kinds/entities/edges or dir placement",
    }
    return [{"name": n, "description": desc[n],
             "inputSchema": _MCP_SCHEMAS[n]} for n in _MCP_TOOLS]


def _mcp_call(cfg: Cfg, name: str, args: dict) -> dict:
    """One tools/call -> the tool result object. Errors are data, never tracebacks."""
    fn = _MCP_IMPL.get(name)
    if fn is None:
        return {"content": [{"type": "text",
                             "text": json.dumps(_tool_error("unknown_tool", name))}],
                "isError": True}
    if cfg is None:
        return {"content": [{"type": "text", "text": json.dumps(_tool_error(
            "E001", "no genome.toml upward of cwd — run `genome init` at the project root"))}],
            "isError": True}
    call_args = args if isinstance(args, dict) else {}
    t0 = time.monotonic()
    try:
        result = fn(cfg, call_args)
        ms = (time.monotonic() - t0) * 1000
        _retrieval_log(cfg, name, call_args, result, ms)
        if isinstance(result, dict) and "error" in result:
            return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": True}
        return {"content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False, default=str)}],
                "isError": False}
    except SystemExit as e:
        _retrieval_log(cfg, name, call_args,
                       _tool_error("tool_failed", f"command exited {e.code}"),
                       (time.monotonic() - t0) * 1000)
        return {"content": [{"type": "text",
                             "text": json.dumps(_tool_error("tool_failed",
                                                          f"command exited {e.code}"))}],
                "isError": True}
    except Exception as e:
        _retrieval_log(cfg, name, call_args, _tool_error("tool_failed", str(e)),
                       (time.monotonic() - t0) * 1000)
        return {"content": [{"type": "text",
                             "text": json.dumps(_tool_error("tool_failed", str(e)))}],
                "isError": True}


def _jsonrpc_error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _jsonrpc_result(rid, result) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def mcp_dispatch(cfg: Cfg, req: dict) -> dict | None:
    """One JSON-RPC message -> response dict, or None for notifications.
    Methods: initialize, ping, tools/list, tools/call. Everything else is a
    JSON-RPC error, and no path raises."""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
        return _jsonrpc_error(req.get("id") if isinstance(req, dict) else None,
                              -32600, "invalid JSON-RPC request")
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}
    if rid is None:  # notification — never answered
        return None
    try:
        if method == "initialize":
            pv = params.get("protocolVersion") if isinstance(params, dict) else None
            return _jsonrpc_result(rid, {
                "protocolVersion": pv or MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "genome-mcp", "version": VERSION}})
        if method == "ping":
            return _jsonrpc_result(rid, {})
        if method == "tools/list":
            return _jsonrpc_result(rid, {"tools": _mcp_tools_list()})
        if method == "tools/call":
            name = params.get("name") if isinstance(params, dict) else None
            args = params.get("arguments") if isinstance(params, dict) else {}
            if not isinstance(name, str):
                return _jsonrpc_error(rid, -32602, "tools/call needs params.name")
            return _jsonrpc_result(rid, _mcp_call(cfg, name, args))
        return _jsonrpc_error(rid, -32601, f"method not found: {method}")
    except Exception as e:
        return _jsonrpc_error(rid, -32603, f"internal error: {e}")


# ---------------------------------------------------------------- genome mcp (stdio)

def cmd_mcp(args) -> None:
    """Newline-delimited JSON-RPC stdio server. One request per line; responses
    are one JSON document per line. Read-only: every tool is a query or a plan.
    Outside a genome repo the server still answers: tools/list works and every
    tools/call returns the E001 error document (Contract B)."""
    try:
        cfg = find_cfg()
    except SystemExit:
        cfg = None
    if cfg is not None:
        cfg.need("daemon")
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            resp = _jsonrpc_error(None, -32700, "parse error")
        else:
            if isinstance(req, list):
                resps = [r for r in (mcp_dispatch(cfg, m) for m in req) if r is not None]
                if not resps:
                    continue
                out.write(json.dumps(resps, ensure_ascii=False) + "\n")
                out.flush()
                continue
            resp = mcp_dispatch(cfg, req)
        if resp is not None:
            out.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out.flush()


# ---------------------------------------------------------------- genome serve (loopback HTTP)

_SERVE_STATE = {"started": time.time(), "events": [], "seq": 0}


def _watch_ignore(cfg: Cfg) -> list[str]:
    p = cfg.root / ".genome" / "watch-ignore"
    pats = []
    for ln in read(p).splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            pats.append(ln)
    return pats


def _watch_scan(cfg: Cfg) -> dict[str, float]:
    """{relpath: mtime} over the repo, pruning heavy/hidden dirs. Read-only."""
    out: dict[str, float] = {}
    skip = set(HEAVY_DIRS) | {".genome"}
    for dirpath, dirs, files in os.walk(cfg.root):
        dirs[:] = sorted(d for d in dirs if d not in skip and not d.startswith("."))
        for fn in files:
            p = Path(dirpath) / fn
            try:
                out[cfg.rel(p)] = p.stat().st_mtime
            except OSError:
                continue
    return out


def _watch_loop(cfg: Cfg, interval: float) -> None:
    """Polling watch: diff mtimes, append change events to the ring buffer.
    The daemon writes NOTHING to the repo — .genome/index.db is refreshed by
    the git hooks (`genome hooks install`), not by serve."""
    snap = _watch_scan(cfg)
    ignores = _watch_ignore(cfg)
    while True:
        time.sleep(interval)
        try:
            cur = _watch_scan(cfg)
        except Exception:
            continue
        evs = []
        for rel, mt in cur.items():
            if rel not in snap or snap[rel] != mt:
                if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(Path(rel).name, pat)
                       for pat in ignores):
                    continue
                evs.append({"seq": 0, "op": "change" if rel in snap else "create",
                            "path": rel, "mtime": mt})
        for rel in set(snap) - set(cur):
            evs.append({"seq": 0, "op": "delete", "path": rel, "mtime": 0})
        if evs:
            for e in evs:
                _SERVE_STATE["seq"] += 1
                e["seq"] = _SERVE_STATE["seq"]
                e["ts"] = time.time()
            _SERVE_STATE["events"] = (_SERVE_STATE["events"] + evs)[-200:]
        snap = cur


def _watch_inotify(cfg: Cfg, interval: float) -> None:
    """ctypes inotify on the repo root + subdirs (non-recursive by kernel
    design — we add a watch per directory, capped). ANY failure falls back to
    the polling loop; inotify is an optimisation, never a requirement."""
    try:
        import ctypes
        import struct
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        IN_CLOSE_WRITE = 0x00000008
        IN_MOVED_TO = 0x00000080
        IN_CREATE = 0x00000100
        IN_DELETE = 0x00000200
        IN_MODIFY = 0x00000002
        MASK = IN_MODIFY | IN_CLOSE_WRITE | IN_CREATE | IN_DELETE | IN_MOVED_TO
        fd = libc.inotify_init1(0)
        if fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        wd_to_dir: dict[int, str] = {}
        dirs = [cfg.root]
        for dirpath, dns, _fns in os.walk(cfg.root):
            dns[:] = [d for d in dns if d not in HEAVY_DIRS and not d.startswith(".")]
            dirs += [Path(dirpath) / d for d in dns]
            if len(dirs) > 512:
                break
        for d in dirs[:512]:
            wd = libc.inotify_add_watch(fd, os.fsencode(d), MASK)
            if wd >= 0:
                wd_to_dir[wd] = str(d)
        ignores = _watch_ignore(cfg)
        evmap = {IN_MODIFY: "change", IN_CLOSE_WRITE: "change", IN_CREATE: "create",
                 IN_MOVED_TO: "create", IN_DELETE: "delete"}
        while True:
            try:
                buf = os.read(fd, 65536)
            except OSError:
                break
            if not buf:
                break
            i = 0
            while i < len(buf):
                wd, mask, _cookie, ln = struct.unpack_from("iIII", buf, i)
                name = buf[i + 16:i + 16 + ln].rstrip(b"\0").decode(errors="replace")
                i += 16 + ln
                d = wd_to_dir.get(wd)
                if not d or not name:
                    continue
                rel = cfg.rel(Path(d) / name)
                if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(name, pat) for pat in ignores):
                    continue
                _SERVE_STATE["seq"] += 1
                _SERVE_STATE["events"] = (_SERVE_STATE["events"] + [{
                    "seq": _SERVE_STATE["seq"], "op": evmap.get(mask & MASK, "change"),
                    "path": rel, "ts": time.time()}])[-200:]
    except Exception:
        _watch_loop(cfg, interval)


def _serve_handler(cfg: Cfg):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    token_file = Path.home() / ".config" / "genome" / "daemon.token"
    token = token_file.read_text().strip() if token_file.is_file() else ""

    class H(BaseHTTPRequestHandler):
        server_version = f"genome-serve/{VERSION}"

        def _auth_ok(self) -> bool:
            if not token:
                return True
            auth = self.headers.get("Authorization", "")
            return auth == f"Bearer {token}"

        def _json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # quiet: a daemon does not chat on stderr per request
            pass

        def do_GET(self):
            if self.path == "/health":
                return self._json(200, {"ok": True, "service": "genome-serve",
                                        "version": VERSION, "repo": repo_id(cfg),
                                        "uptime_s": round(time.time() - _SERVE_STATE["started"], 1)})
            if not self._auth_ok():
                return self._json(401, {"error": {"code": "unauthorized", "message": "bearer token required"}})
            if self.path == "/events":
                since = 0
                qs = self.path.partition("?")[2]
                for kv in qs.split("&"):
                    if kv.startswith("since="):
                        try:
                            since = int(kv.split("=", 1)[1])
                        except ValueError:
                            pass
                evs = [e for e in _SERVE_STATE["events"] if e["seq"] > since]
                return self._json(200, {"events": evs, "latest": _SERVE_STATE["seq"]})
            self._json(404, {"error": {"code": "not_found", "message": self.path}})

        def do_POST(self):
            if self.path != "/mcp":
                return self._json(404, {"error": {"code": "not_found", "message": self.path}})
            if not self._auth_ok():
                return self._json(401, {"error": {"code": "unauthorized", "message": "bearer token required"}})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._json(400, _jsonrpc_error(None, -32700, "parse error"))
            if isinstance(req, list):
                resps = [r for r in (mcp_dispatch(cfg, m) for m in req) if r is not None]
                return self._json(200, resps if resps else {})
            resp = mcp_dispatch(cfg, req)
            self._json(200, resp if resp is not None else {})

    return H


def cmd_serve(args) -> None:
    """`genome serve` — loopback-only read daemon. Binds 127.0.0.1 only; the
    repo is opened read-only (the index via mode=ro sqlite, the watch via stat).
    Ctrl-C stops it."""
    cfg = _daemon_cfg()
    port = int(cfg.get("daemon", "port", DAEMON_DEFAULT_PORT) or DAEMON_DEFAULT_PORT)
    interval = float(cfg.get("daemon", "watch_interval", 30) or 30)
    use_inotify = bool(cfg.get("daemon", "inotify", False))
    handler = _serve_handler(cfg)
    import threading
    from http.server import ThreadingHTTPServer
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=(lambda: (_watch_inotify(cfg, interval) if use_inotify
                                      else _watch_loop(cfg, interval))),
                     daemon=True).start()
    print(f"genome serve: http://127.0.0.1:{port}  repo={repo_id(cfg)} "
          f"(read-only; watch={'inotify' if use_inotify else f'poll {interval:g}s'})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


# ---------------------------------------------------------------- genome hooks install

_HOOK_BEGIN = "# >>> genome hooks (genome hooks install) >>>"
_HOOK_END = "# <<< genome hooks <<<"


def _hook_script(cfg: Cfg) -> str:
    lines = ["#!/bin/sh", _HOOK_BEGIN,
             "# Keep the search index fresh after ref moves; read-only apart from",
             "# .genome/index.db, which is the tool's own cache.",
             "genome index --incremental >/dev/null 2>&1 || true"]
    if cfg.get("graph", "enabled", False):
        lines.append("genome graph update >/dev/null 2>&1 || true")
    lines.append(_HOOK_END)
    return "\n".join(lines) + "\n"


def _install_hook(hook_path: Path, script: str, apply_it: bool) -> str:
    """Merge the marker block into an existing hook (replacing a prior genome
    block, preserving everything else) or append it. Returns a plan line."""
    existing = hook_path.read_text() if hook_path.is_file() else ""
    if _HOOK_BEGIN in existing:
        head = existing.split(_HOOK_BEGIN)[0]
        tail = existing.split(_HOOK_END, 1)[1] if _HOOK_END in existing else ""
        # keep any pre-genome content, drop the old block
        merged = head + script + tail.lstrip("\n")
        action = "replace genome block"
    elif existing.strip():
        merged = existing.rstrip("\n") + "\n\n" + script
        action = "append genome block"
    else:
        merged = script
        action = "create hook"
    if apply_it:
        hook_path.write_text(merged)
        os.chmod(hook_path, 0o755)
    return f"{action}: {hook_path}"


def cmd_hooks(args) -> None:
    """`genome hooks install [--apply]` — git post-commit/post-checkout hooks.
    Dry-run prints the plan; --apply writes into .git/hooks only."""
    if getattr(args, "hooks_cmd", None) != "install":
        die("hooks takes `install`", ERR)
    cfg = _daemon_cfg()
    if not is_git(cfg):
        die("hooks install needs a git repo (.git/hooks is the install target)", ERR)
    script = _hook_script(cfg)
    hook_dir = cfg.root / ".git" / "hooks"
    names = ["post-commit", "post-checkout"]
    if getattr(args, "json", False):
        jprint({"apply": bool(getattr(args, "apply", False)),
                "hooks": [str(hook_dir / n) for n in names],
                "graph_update": bool(cfg.get("graph", "enabled", False)),
                "script": script})
        return
    apply_it = bool(getattr(args, "apply", False))
    print(f"genome hooks install — {'APPLY' if apply_it else 'dry-run'} "
          f"(repo={repo_id(cfg)}, graph_update={cfg.get('graph', 'enabled', False)})")
    for n in names:
        print("  " + _install_hook(hook_dir / n, script, apply_it))
    if not apply_it:
        print("  (dry-run: nothing written — pass --apply to install)")
    else:
        print("  installed; `genome index --incremental" +
              (" && genome graph update" if cfg.get("graph", "enabled", False) else "") + "` runs on each commit/checkout")
