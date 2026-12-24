# ---------------------------------------------------------------- graphify: cache-local graphs + deterministic gap-fill
#
# Wave-3 P2-4/P2-5/P2-6. `genome graph <sub>` wraps Graphify 0.9.x WITHOUT ever
# letting it write into the repo or a host skill dir:
#
#   * every graphify invocation runs with GRAPHIFY_OUT=<state>/<repo-id> and
#     GRAPHIFY_NO_AUTO_REFRESH=1, so graph.json lands strictly under
#     $XDG_STATE_HOME/genome/graphify/<repo-id>/ (P1-2 repo-id, same ladder as
#     every other cache). Wave-5 F.1: graphs are mutable rebuildable state,
#     not cache — they moved from $XDG_CACHE_HOME/genome/graphs/ to
#     $XDG_STATE_HOME/genome/graphify/. The legacy cache dir stays a
#     READ-ONLY fallback for status/rollup so pre-move graphs remain visible
#     until rebuilt; nothing is ever written back into it;
#   * `genome graph install` deliberately does NOT run `graphify install` —
#     that subcommand copies skill files into host config dirs, which is the
#     one thing this wrapper exists to avoid. Install = locate the binary,
#     create the state dir, run the gap-fill extractors, first `update`;
#   * after every update/install the wrapper scans cfg.root for
#     `graphify-out/` or `.graphify*` entries graphify may have dropped into
#     the repo (0.9.132 honours absolute GRAPHIFY_OUT, but the check is
#     verify-don't-trust). Pollution is REPORTED (`repo_pollution`), never
#     deleted — lint E035 owns the tracked-file case;
#   * `.genome-graph-state.json` carries a `last_good` pointer updated only
#     on a successful update; a failed update preserves it, and `status`
#     then reports state="cache-only" with the last-good path;
#   * the gap-fill extractors are deterministic stdlib-only passes (zero LLM,
#     zero network) emitting graph-patch.json in the SAME NetworkX node-link
#     shape graphify's graph.json uses, for the file types graphify's AST
#     pass does not reach: .mq4/.mq5, .ipynb, .tex, Dockerfile, .csv, and
#     Markdown [[wikilinks]] + YAML frontmatter edges;
#   * `rollup` merges every cached per-repo graph via `graphify merge-graphs`
#     into <cache>/global-graph.json — cache-local, so `graphify global add`
#     (which writes ~/.graphify/) is deliberately not used.

GRAPHIFY_SUBCMDS = ("install", "update", "check-update", "status", "rollup")
GRAPHIFY_STATE_ROOT = "genome/graphify"
GRAPHIFY_LEGACY_CACHE_ROOT = "genome/graphs"
GRAPHIFY_MIN_VERSION = (0, 9, 0)

_MQ4_EXTS = (".mq4", ".mq5")
_FN_DEF_RE = re.compile(
    r"^\s*(?:int|void|double|bool|string|datetime|color|long|ulong|float|char|"
    r"short|ushort|uint|ushort)\s+([A-Za-z_]\w*)\s*\(", re.M)
_MQ_INPUT_RE = re.compile(r"^\s*input\s+(?:const\s+)?[\w\s]+?\s([A-Za-z_]\w*)\s*[=;]", re.M)
_MQ_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_]\w*)", re.M)
_MQ_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.M)
_IPYNB_IMPORT_RE = re.compile(r"^\s*(?:import\s+([\w.]+)|from\s+([\w.]+)\s+import)", re.M)
_IPYNB_DEF_RE = re.compile(r"^\s*(?:def\s+([A-Za-z_]\w*)|class\s+([A-Za-z_]\w*))", re.M)
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.M)
_TEX_SECTION_RE = re.compile(r"\\(?:section|subsection|subsubsection|chapter|part)\*?\s*\{([^}]*)\}")
_TEX_LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
_TEX_REF_RE = re.compile(r"\\(?:ref|eqref|pageref|autoref)\{([^}]+)\}")
_TEX_CITE_RE = re.compile(r"\\cite[tp]?\{([^}]+)\}")
_TEX_INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
_DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(\S+)", re.M | re.I)
_DOCKER_COPY_RE = re.compile(r"^\s*(?:COPY|ADD)\s+(?:--\S+\s+)*(\S+)\s+(\S+)", re.M | re.I)
_DOCKER_RUN_RE = re.compile(r"^\s*RUN\s+(.+)$", re.M | re.I)
_DOCKER_EXPOSE_RE = re.compile(r"^\s*EXPOSE\s+(\S+)", re.M | re.I)
_DOCKER_ENV_RE = re.compile(r"^\s*ENV\s+(\w+)=(\S+)", re.M | re.I)
_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
_FM_EDGE_KEYS = ("cites", "references", "links", "depends_on", "see_also", "related")


# ---------------------------------------------------------------- cache + binary

def _graphify_bin() -> str | None:
    return shutil.which("graphify")


def _graphs_state_root() -> Path:
    """$XDG_STATE_HOME/genome/graphify — the canonical per-repo graph root."""
    base = Path(os.environ.get("XDG_STATE_HOME")
                or (Path.home() / ".local" / "state")).expanduser()
    return base / GRAPHIFY_STATE_ROOT


def _graphs_legacy_root() -> Path:
    """$XDG_CACHE_HOME/genome/graphs — pre-Wave-5 location. READ-ONLY fallback:
    status/rollup still see these graphs, nothing new is ever written here."""
    base = Path(os.environ.get("XDG_CACHE_HOME")
                or (Path.home() / ".cache")).expanduser()
    return base / GRAPHIFY_LEGACY_CACHE_ROOT


def _graph_dir(cfg: Cfg) -> Path:
    return _graphs_state_root() / repo_id(cfg)


def _graph_dir_legacy(cfg: Cfg) -> Path:
    return _graphs_legacy_root() / repo_id(cfg)


def _graph_candidates(cfg: Cfg) -> list[Path]:
    """State dir first, legacy cache dir second — first hit wins for reads."""
    out = [_graph_dir(cfg)]
    leg = _graph_dir_legacy(cfg)
    if leg != out[0]:
        out.append(leg)
    return out


def _read_graph_state(cfg: Cfg) -> dict:
    """The .genome-graph-state.json next to the freshest graph dir (state dir
    preferred, legacy read-only). {} when absent or unparsable."""
    for d in _graph_candidates(cfg):
        p = d / ".genome-graph-state.json"
        if p.is_file():
            try:
                doc = json.loads(p.read_text(errors="replace"))
                if isinstance(doc, dict):
                    return doc
            except (OSError, json.JSONDecodeError):
                continue
    return {}


def _repo_pollution(cfg: Cfg) -> list[str]:
    """Top-level `graphify-out/` or `.graphify*` entries inside cfg.root that
    graphify dropped into the repo. Tracked entries are skipped (lint E035
    owns those); everything else is reported, NEVER deleted."""
    hits: list[str] = []
    try:
        names = sorted(os.listdir(cfg.root))
    except OSError:
        return hits
    suspects = [n for n in names
                if n == "graphify-out" or n.startswith(".graphify")]
    if not suspects:
        return hits
    tracked: set[str] = set()
    if (cfg.root / ".git").exists():
        try:
            r = subprocess.run(["git", "-C", str(cfg.root), "ls-files", "-z"],
                               capture_output=True, timeout=30)
            if r.returncode == 0:
                tracked = {p for p in r.stdout.decode(errors="replace").split("\0") if p}
        except (OSError, subprocess.TimeoutExpired):
            pass
    for n in suspects:
        if n in tracked or any(t == n or t.startswith(n + "/") for t in tracked):
            continue
        hits.append(n)
    return hits


def _graphify_env(cfg: Cfg) -> dict:
    """The env every graphify call runs under: output strictly inside the
    genome cache, auto-refresh off (a hook must never spawn a rebuild)."""
    # GRAPHIFY_OUT must stay ABSOLUTE: graphify watch joins it as
    # `watch_path / GRAPHIFY_OUT`, and only an absolute right operand escapes
    # the repo dir (relative values land inside the repo — repo pollution).
    return {**os.environ,
            "GRAPHIFY_OUT": str(_graph_dir(cfg).resolve()),
            "GRAPHIFY_NO_AUTO_REFRESH": "1"}


def _sh_env(cfg: Cfg, *args: str, timeout: int = 900) -> tuple[int, str, str]:
    try:
        r = subprocess.run([_graphify_bin() or "graphify", *args], cwd=cfg.root,
                           env=_graphify_env(cfg), capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", "graphify: not found on PATH"
    except subprocess.TimeoutExpired:
        return 124, "", f"graphify timed out after {timeout}s"


def _graph_files(cfg: Cfg) -> list[Path]:
    """Repo files the extractors read: everything except heavy/hidden dirs —
    the same prune `_typology_docs` and `tracked` use."""
    out: list[Path] = []
    for dirpath, dirs, files in os.walk(cfg.root):
        dirs[:] = sorted(d for d in dirs if d not in HEAVY_DIRS and not d.startswith("."))
        for fn in sorted(files):
            out.append(Path(dirpath) / fn)
    return out


# ---------------------------------------------------------------- gap-fill extractors
#
# All extractors emit ONE graph-patch.json in NetworkX node-link shape — the
# same document shape as graphify's graph.json ({directed, multigraph, graph,
# nodes, links, hyperedges}) — so a consumer can merge or diff the two without
# a translator. Node ids are deterministic `gap:<kind>:<slug>` strings; edges
# carry relation/confidence/weight/source_file like graphify's own links.

def _patch_new() -> dict:
    return {"directed": True, "multigraph": False,
            "graph": {"generator": "genome-gapfill", "version": VERSION},
            "nodes": {}, "links": [], "hyperedges": [],
            "_order": []}


def _pnode(patch: dict, nid: str, label: str, file_type: str,
           source_file: str, **kw) -> None:
    if nid in patch["nodes"]:
        return
    node = {"id": nid, "label": label, "norm_label": label.casefold(),
            "file_type": file_type, "source_file": source_file,
            "source_location": kw.pop("source_location", None)}
    node.update(kw)
    patch["nodes"][nid] = node
    patch["_order"].append(nid)


def _pedge(patch: dict, src: str, tgt: str, relation: str,
           source_file: str, location: str | None = None) -> None:
    patch["links"].append({
        "relation": relation, "confidence": "EXTRACTED", "confidence_score": 1.0,
        "source_file": source_file, "source_location": location, "weight": 1.0,
        "_src": src, "_tgt": tgt, "source": src, "target": tgt})


def _file_node(patch: dict, rel: str, ftype: str = "code") -> str:
    nid = "gap:file:" + rel
    _pnode(patch, nid, rel.rsplit("/", 1)[-1], ftype, rel)
    return nid


def _slug(s: str, n: int = 60) -> str:
    return slugify(s, n) or "x"


def _extract_mq(patch: dict, path: Path, rel: str) -> None:
    """.mq4/.mq5: function defs, input declarations, classes, #include edges."""
    text = read(path)
    fnode = _file_node(patch, rel)
    for name in _MQ_CLASS_RE.findall(text):
        nid = f"gap:mq:class:{_slug(name)}"
        _pnode(patch, nid, name, "code", rel, kind="class")
        _pedge(patch, fnode, nid, "contains", rel)
    for name in _FN_DEF_RE.findall(text):
        nid = f"gap:mq:function:{_slug(name)}"
        _pnode(patch, nid, name, "code", rel, kind="function")
        _pedge(patch, fnode, nid, "contains", rel)
    for name in _MQ_INPUT_RE.findall(text):
        nid = f"gap:mq:input:{_slug(name)}"
        _pnode(patch, nid, name, "code", rel, kind="input")
        _pedge(patch, fnode, nid, "defines", rel)
    for inc in _MQ_INCLUDE_RE.findall(text):
        nid = f"gap:mq:include:{_slug(inc)}"
        _pnode(patch, nid, inc, "code", rel, kind="include")
        _pedge(patch, fnode, nid, "includes", rel)


def _extract_ipynb(patch: dict, path: Path, rel: str) -> None:
    """.ipynb: code-cell imports and defs + markdown headings. Read-only JSON."""
    try:
        nb = json.loads(path.read_text(errors="replace"))
    except (OSError, json.JSONDecodeError):
        return
    cells = nb.get("cells") if isinstance(nb, dict) else None
    if not isinstance(cells, list):
        return
    fnode = _file_node(patch, rel, "document")
    ci = 0
    for cell in cells:
        ci += 1
        src = "".join(cell.get("source") or []) if isinstance(cell, dict) else ""
        if not isinstance(cell, dict):
            continue
        loc = f"cell {ci}"
        if cell.get("cell_type") == "markdown":
            for m in _MD_HEADING_RE.finditer(src):
                title = m.group(2).strip()
                nid = f"gap:ipynb:heading:{_slug(rel + '#' + title, 80)}"
                _pnode(patch, nid, title, "document", rel, kind="heading")
                _pedge(patch, fnode, nid, "contains", rel, loc)
        elif cell.get("cell_type") == "code":
            for mod in [a or b for a, b in _IPYNB_IMPORT_RE.findall(src)]:
                nid = f"gap:module:{_slug(mod)}"
                _pnode(patch, nid, mod, "code", rel, kind="module")
                _pedge(patch, fnode, nid, "imports", rel, loc)
            for a, b in _IPYNB_DEF_RE.findall(src):
                name = a or b
                nid = f"gap:py:symbol:{_slug(name)}"
                _pnode(patch, nid, name, "code", rel, kind="symbol")
                _pedge(patch, fnode, nid, "contains", rel, loc)


def _extract_tex(patch: dict, path: Path, rel: str) -> None:
    """.tex: sections, labels, refs, cites, \\input/\\include edges."""
    text = read(path)
    fnode = _file_node(patch, rel, "document")
    for title in _TEX_SECTION_RE.findall(text):
        nid = f"gap:tex:section:{_slug(rel + '#' + title, 80)}"
        _pnode(patch, nid, title.strip(), "document", rel, kind="section")
        _pedge(patch, fnode, nid, "contains", rel)
    for lab in _TEX_LABEL_RE.findall(text):
        nid = f"gap:tex:label:{_slug(lab)}"
        _pnode(patch, nid, lab, "document", rel, kind="label")
        _pedge(patch, fnode, nid, "labels", rel)
    for tgt in _TEX_REF_RE.findall(text):
        nid = f"gap:tex:label:{_slug(tgt)}"
        _pnode(patch, nid, tgt, "document", rel, kind="label")
        _pedge(patch, fnode, nid, "references", rel)
    for cites in _TEX_CITE_RE.findall(text):
        for key in cites.split(","):
            key = key.strip()
            if not key:
                continue
            nid = f"gap:tex:cite:{_slug(key)}"
            _pnode(patch, nid, key, "document", rel, kind="citation")
            _pedge(patch, fnode, nid, "cites", rel)
    for inc in _TEX_INPUT_RE.findall(text):
        tgt = inc if inc.endswith(".tex") else inc + ".tex"
        nid = "gap:file:" + _norm_rel(tgt)
        _pnode(patch, nid, tgt.rsplit("/", 1)[-1], "document", tgt)
        _pedge(patch, fnode, nid, "inputs", rel)


def _extract_dockerfile(patch: dict, path: Path, rel: str) -> None:
    """Dockerfile: FROM base images, COPY/ADD sources, RUN commands, EXPOSE
    ports, ENV vars — each a typed node edged from the file node."""
    text = read(path)
    fnode = _file_node(patch, rel, "config")
    base = rel.rsplit("/", 1)[0] if "/" in rel else "."
    for img in _DOCKER_FROM_RE.findall(text):
        nid = f"gap:docker:image:{_slug(img)}"
        _pnode(patch, nid, img, "config", rel, kind="base_image")
        _pedge(patch, fnode, nid, "from", rel)
    for src, _dst in _DOCKER_COPY_RE.findall(text):
        tgt = src.rstrip("/")
        full = _norm_rel(f"{base}/{tgt}" if base != "." else tgt)
        nid = "gap:file:" + full
        _pnode(patch, nid, tgt.rsplit("/", 1)[-1], "code", full)
        _pedge(patch, fnode, nid, "copies", rel)
    for cmd in _DOCKER_RUN_RE.findall(text):
        cmd = " ".join(cmd.split())[:120]
        nid = f"gap:docker:run:{_slug(cmd, 80)}"
        _pnode(patch, nid, cmd, "config", rel, kind="run")
        _pedge(patch, fnode, nid, "runs", rel)
    for port in _DOCKER_EXPOSE_RE.findall(text):
        nid = f"gap:docker:port:{_slug(port)}"
        _pnode(patch, nid, port, "config", rel, kind="port")
        _pedge(patch, fnode, nid, "exposes", rel)
    for k, v in _DOCKER_ENV_RE.findall(text):
        nid = f"gap:docker:env:{_slug(k)}"
        _pnode(patch, nid, f"{k}={v}", "config", rel, kind="env")
        _pedge(patch, fnode, nid, "sets_env", rel)


def _extract_csv(patch: dict, path: Path, rel: str) -> None:
    """.csv: the header row becomes a schema node listing its columns."""
    try:
        header = path.read_text(errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return
    cols = [c.strip().strip('"') for c in header.split(",") if c.strip()]
    if not cols:
        return
    fnode = _file_node(patch, rel, "data")
    nid = f"gap:csv:schema:{_slug(rel, 80)}"
    _pnode(patch, nid, f"{len(cols)} columns", "data", rel, kind="schema",
           columns=cols)
    _pedge(patch, fnode, nid, "has_schema", rel)


def _extract_markdown(patch: dict, path: Path, rel: str) -> None:
    """Markdown: [[wikilinks]] edges + YAML frontmatter relation edges.
    The file node carries its frontmatter id/title when present."""
    text = read(path)
    fnode = _file_node(patch, rel, "document")
    fm = frontmatter(text)
    if fm:
        for k in ("id", "title"):
            if fm.get(k):
                patch["nodes"][fnode][k] = fm[k]
        for k in _FM_EDGE_KEYS:
            raw = fm.get(k)
            if not raw:
                continue
            vals = re.split(r"[,\s]+", str(raw))
            for v in vals:
                v = v.strip().strip("[]")
                if not v:
                    continue
                # a value that looks like a repo path resolves to a file node;
                # anything else becomes a bare reference node
                cand = v if v.endswith(".md") else v + ".md"
                if "/" in v:
                    full = _norm_rel(cand)
                elif "/" in rel:
                    full = _norm_rel(f"{rel.rsplit('/', 1)[0]}/{cand}")
                else:
                    full = _norm_rel(cand)
                root = patch.get("_root")
                if root is not None and (root / full).is_file():
                    nid = "gap:file:" + full
                    _pnode(patch, nid, full.rsplit("/", 1)[-1], "document", full)
                else:
                    nid = f"gap:ref:{_slug(v, 80)}"
                    _pnode(patch, nid, v, "document", rel, kind="reference")
                _pedge(patch, fnode, nid,
                       "see_also" if k == "see_also" else k.rstrip("s"), rel)
    base = rel.rsplit("/", 1)[0] if "/" in rel else "."
    for target in _WIKILINK_RE.findall(text):
        target = target.strip()
        if not target:
            continue
        cand = target if target.endswith(".md") else target + ".md"
        if "/" in target:
            full = _norm_rel(cand)
        elif base != ".":
            full = _norm_rel(f"{base}/{cand}")
        else:
            full = _norm_rel(cand)
        root = patch.get("_root")
        if root is not None and (root / full).is_file():
            nid = "gap:file:" + full
            _pnode(patch, nid, full.rsplit("/", 1)[-1], "document", full)
        else:
            nid = f"gap:wiki:{_slug(target, 80)}"
            _pnode(patch, nid, target, "document", rel, kind="wikilink")
        _pedge(patch, fnode, nid, "links", rel)


def run_gap_fill(cfg: Cfg) -> dict:
    """Run every deterministic extractor; returns the patch document (nodes as
    a list in first-seen order, matching node_link_data output)."""
    patch = _patch_new()
    patch["_root"] = cfg.root
    counts: dict[str, int] = {}
    max_nodes = 50000
    for p in _graph_files(cfg):
        if len(patch["nodes"]) > max_nodes:
            break
        rel = _norm_rel(cfg.rel(p))
        ext = p.suffix.lower()
        name = p.name.lower()
        before = len(patch["nodes"])
        try:
            if ext in _MQ4_EXTS:
                _extract_mq(patch, p, rel)
            elif ext == ".ipynb":
                _extract_ipynb(patch, p, rel)
            elif ext == ".tex":
                _extract_tex(patch, p, rel)
            elif name == "dockerfile" or name.endswith(".dockerfile") or \
                    (name.startswith("dockerfile.") ):
                _extract_dockerfile(patch, p, rel)
            elif ext == ".csv":
                _extract_csv(patch, p, rel)
            elif ext == ".md":
                _extract_markdown(patch, p, rel)
        except Exception:
            continue  # one bad file never sinks the pass
        if len(patch["nodes"]) != before:
            counts[ext or name] = counts.get(ext or name, 0) + 1
    nodes = [patch["nodes"][i] for i in patch["_order"]]
    return {"directed": True, "multigraph": False, "graph": patch["graph"],
            "nodes": nodes, "links": patch["links"], "hyperedges": [],
            "files_touched": sum(counts.values()), "by_ext": counts}


def _write_patch(cfg: Cfg) -> dict:
    gdir = _graph_dir(cfg)
    gdir.mkdir(parents=True, exist_ok=True)
    rep = run_gap_fill(cfg)
    stats = {k: v for k, v in rep.items() if k not in ("nodes", "links", "hyperedges")}
    atomic_write(gdir / "graph-patch.json",
                 json.dumps({k: rep[k] for k in
                             ("directed", "multigraph", "graph", "nodes", "links", "hyperedges")},
                            ensure_ascii=False))
    return stats


# ---------------------------------------------------------------- commands

def _require_graphify() -> None:
    if not _graphify_bin():
        die("graphify not found on PATH — install graphify 0.9.x first "
            "(https://github.com/safishamsi/graphify or `pipx install graphifyy`)", ERR)


def _graph_status(cfg: Cfg) -> dict:
    rid = repo_id(cfg)
    state_dir = _graph_dir(cfg)
    legacy_dir = _graph_dir_legacy(cfg)
    gdir = patch_dir = None
    source = None
    for d, tag in ((state_dir, "state"), (legacy_dir, "legacy")):
        if (d / "graph.json").is_file() and gdir is None:
            gdir, source = d, tag
        if (d / "graph-patch.json").is_file() and patch_dir is None:
            patch_dir = d
    gst = _read_graph_state(cfg)
    last_rc = gst.get("graphify_rc")
    last_good = gst.get("last_good")
    gj = gdir / "graph.json" if gdir else None
    gp = patch_dir / "graph-patch.json" if patch_dir else None
    out = {"repo": rid, "state_dir": str(state_dir),
           "legacy_dir": str(legacy_dir) if legacy_dir != state_dir else None,
           "graphify": _graphify_bin() or None,
           "state": "empty", "source": source,
           "last_good": last_good, "repo_pollution": _repo_pollution(cfg),
           "graph": None, "patch": None}
    if gj is not None:
        try:
            d = json.loads(gj.read_text(errors="replace"))
            out["graph"] = {"path": str(gj), "bytes": gj.stat().st_size,
                            "mtime": gj.stat().st_mtime,
                            "nodes": len(d.get("nodes", [])),
                            "links": len(d.get("links") or d.get("edges") or [])}
        except (OSError, json.JSONDecodeError) as e:
            out["graph"] = {"path": str(gj), "error": str(e)}
        if last_good is None:
            out["last_good"] = {"path": str(gj), "mtime": gj.stat().st_mtime}
    if gp is not None:
        try:
            d = json.loads(gp.read_text(errors="replace"))
            out["patch"] = {"path": str(gp), "bytes": gp.stat().st_size,
                            "mtime": gp.stat().st_mtime,
                            "nodes": len(d.get("nodes", [])),
                            "links": len(d.get("links") or [])}
        except (OSError, json.JSONDecodeError) as e:
            out["patch"] = {"path": str(gp), "error": str(e)}
    if last_rc not in (None, 0):
        out["state"] = "cache-only"
    elif source == "state":
        out["state"] = "ok"
    elif source == "legacy" or out["last_good"]:
        out["state"] = "cache-only"
    return out


def cmd_graphify(args) -> None:
    """Dispatch for `genome graph install|update|check-update|status|rollup`.
    Called from cmd_graph when args.query is one of GRAPHIFY_SUBCMDS."""
    cfg = find_cfg()
    sub = args.query
    j = getattr(args, "json", False)
    if sub == "status":
        st = _graph_status(cfg)
        if j:
            jprint(st)
        else:
            print(f"graph state: {st['state_dir']}  (state: {st['state']})")
            if st.get("legacy_dir"):
                print(f"  legacy cache (read-only): {st['legacy_dir']}")
            print(f"  graphify binary: {st['graphify'] or 'NOT FOUND'}")
            lg = st.get("last_good")
            print(f"  last_good: {(lg or {}).get('path', 'none')}")
            pol = st.get("repo_pollution") or []
            print(f"  repo_pollution: {', '.join(pol) if pol else 'none'}")
            g = st.get("graph")
            print(f"  graph.json: " + (f"{g['nodes']} nodes / {g['links']} links, "
                  f"{g['bytes']}B (mtime {time.strftime('%Y-%m-%d %H:%M', time.localtime(g['mtime']))})"
                  if g and "nodes" in g else (g or {}).get("error", "absent")))
            p = st.get("patch")
            print(f"  graph-patch.json: " + (f"{p['nodes']} nodes / {p['links']} links, "
                  f"{p['bytes']}B" if p and "nodes" in p else (p or {}).get("error", "absent")))
        return
    if sub == "check-update":
        _require_graphify()
        rc, out, err = _sh_env(cfg, "check-update", str(cfg.root))
        if j:
            jprint({"rc": rc, "stdout": out, "stderr": err})
        else:
            print(out or err or f"check-update rc={rc}")
        return
    if sub == "rollup":
        _require_graphify()
        graphs: list[Path] = []
        seen: set[str] = set()
        for root in (_graphs_state_root(), _graphs_legacy_root()):
            for p in sorted(root.glob("*/graph.json")):
                if p.is_file() and p.parent.name not in seen:
                    seen.add(p.parent.name)
                    graphs.append(p)
        if not graphs:
            die("no cached graphs to roll up — run `genome graph update` in a repo first", ERR)
        out_path = _graphs_state_root() / "global-graph.json"
        if len(graphs) == 1:
            import shutil as _sh
            _sh.copyfile(graphs[0], out_path)
            if j:
                jprint({"merged": [str(graphs[0])], "out": str(out_path), "mode": "copy"})
            else:
                print(f"rollup: 1 graph -> {out_path}")
            return
        rc, out, err = _sh_env(cfg, "merge-graphs", *[str(g) for g in graphs],
                               "--out", str(out_path), timeout=600)
        if rc != 0:
            die(f"graphify merge-graphs failed (rc={rc}): {err.strip()[:400]}", ERR)
        if j:
            jprint({"merged": [str(g) for g in graphs], "out": str(out_path),
                    "stdout": out, "stderr": err})
        else:
            print(f"rollup: {len(graphs)} graphs -> {out_path}")
            if out.strip():
                print(out.strip()[:800])
        return
    if sub in ("install", "update"):
        _require_graphify()
        stats = _write_patch(cfg)
        rc, out, err = _sh_env(cfg, "update", str(cfg.root))
        gdir = _graph_dir(cfg)
        prior = _read_graph_state(cfg)
        pollution = _repo_pollution(cfg)
        state = {"version": VERSION, "repo_id": repo_id(cfg),
                 "updated": time.time(), "extractors": stats,
                 "graphify_rc": rc, "pollution": pollution,
                 "last_good": prior.get("last_good"),
                 "last_error": None if rc == 0 else (err or out).strip()[-500:] or None}
        gj = gdir / "graph.json"
        if rc == 0 and gj.is_file():
            state["last_good"] = {"path": str(gj), "mtime": gj.stat().st_mtime}
        atomic_write(gdir / ".genome-graph-state.json", json.dumps(state, indent=1))
        if j:
            jprint({"sub": sub, "extractors": stats, "graphify_rc": rc,
                    "repo_pollution": pollution,
                    "last_good": state["last_good"],
                    "stdout": out[-4000:], "stderr": err[-4000:],
                    "state_dir": str(gdir)})
        else:
            verb = "installed" if sub == "install" else "updated"
            print(f"graph {verb}: extractors touched {stats.get('files_touched', 0)} file(s) "
                  f"-> {gdir / 'graph-patch.json'}")
            print(f"graphify update rc={rc} "
                  f"(GRAPHIFY_OUT={gdir}, GRAPHIFY_NO_AUTO_REFRESH=1)")
            if pollution:
                print(f"repo_pollution: {', '.join(pollution)} "
                      f"(reported only — genome never deletes; see lint E035)")
            tail = (out or err).strip().splitlines()
            for ln in tail[-8:]:
                print(f"  {ln}")
        if rc != 0:
            die(f"graphify update failed (rc={rc})", ERR)
        return
    die(f"unknown graph subcommand `{sub}` ({', '.join(GRAPHIFY_SUBCMDS)})", ERR)
