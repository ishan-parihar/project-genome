# ---------------------------------------------------------------- v3: objective + dept (process) records
#
# Sprint 2 / Holon v2: opt-in `schema_version = 3` modules. A repo opts in by BOTH
# declaring `schema_version = 3` in [genome] AND listing the module in
# `[genome] modules` — either alone does nothing, and a `schema_version = 2` repo
# sees zero new findings (the strict backwards-compatibility rule).
#
#   objective  first-class `OB-*` objective records (SMART + first-principles +
#              inversion/pre-mortem + bindings), linted OB001-OB009.
#   dept       first-class `PR-*` department-process records, linted PR001-PR007.
#
# Records are markdown files with `---` front-matter under the module's `dir`
# (default `objectives/` / `processes/`; override in `[objective] dir=` /
# `[dept] dir=`). List fields accept a JSON array or a comma-separated string.
# Cross-reference targets are resolved against an id universe built from the
# module dirs, `goal-pipeline/` and `guards/` when present, the decisions/
# regressions record roots, and declared kind entities — "when available" means
# a dangling-ref rule only fires on ids the scan could actually see.
#
# Structured findings: every v3 finding appends {code, severity, path,
# record_id, why, fix_hint} to V3_STRUCTURED, which `lint --json` (and
# `lint --format json`) carries as `structured` — the dept_lint consumer.

V3_SCHEMA = 3
V3_STRUCTURED: list[dict] = []

# Register the modules' check functions. `MODULES`/`CHECKS` live earlier in the
# concatenated file; the tuple itself is edited in 01_constants, the dict is
# extended here because these functions do not exist yet at 09's def time.
CHECKS["objective"] = lambda cfg: lint_objective(cfg)
CHECKS["dept"] = lambda cfg: lint_process(cfg)

_V3_ACTIVE_OBJ = ("approved", "active")
_V3_STRICT_OBJ = ("approved", "active")
_V3_PROCESS_STATES = ("proposed", "active", "crystallizing", "deprecated")

_OB_REQUIRED = ("id", "kind", "state", "title", "owner_repo", "owner_role",
                "metric", "baseline", "target", "unit", "deadline",
                "evidence_source")


def _v3_on(cfg: Cfg, module: str) -> bool:
    return getattr(cfg, "schema_version", 0) >= V3_SCHEMA and module in cfg.modules


def _v3_dirs(cfg: Cfg, section: str, default: str) -> list[Path]:
    raw = cfg.get(section, "dir", default)
    if isinstance(raw, str):
        raw = [d.strip() for d in raw.split(",") if d.strip()]
    return [cfg.root / d for d in raw]


def _v3_scan_dirs(cfg: Cfg, section: str, dirs: list[Path]) -> list[Path]:
    """Module dirs plus the shared ontology surfaces (`goal-pipeline/`, `guards/`)
    when they exist — the TL-*/VC-*/AX-*/DV-*/ER-*/IN-* and G-* id space lives
    there, and a bound_processes/decomposes_from ref must resolve against it."""
    out = list(dirs)
    for name in ("goal-pipeline", "guards"):
        d = cfg.root / name
        if d.is_dir() and d not in out:
            out.append(d)
    extra = cfg.get(section, "scan", [])
    if isinstance(extra, str):
        extra = [d.strip() for d in extra.split(",") if d.strip()]
    for d in extra or []:
        p = cfg.root / d
        if p.is_dir() and p not in out:
            out.append(p)
    return out


_ID_RE = re.compile(r"^([A-Z]{2,4})-(\d+)")


def _v3_id_universe(cfg: Cfg, dirs: list[Path]) -> tuple[set[str], dict[str, dict]]:
    """Every `XX-NNN` id visible to the v3 checks, plus the OB/PR records found.

    Scans markdown front-matter `id:` in the given dirs (any depth), the
    decisions/regressions record roots (AD-*/RG-*), and declared kind entities.
    """
    ids: set[str] = set()
    recs: dict[str, dict] = {}
    files: list[Path] = []
    for d in dirs:
        if d.is_dir():
            files += sorted(d.rglob("*.md"))
    for role in ("decisions", "regressions"):
        for d in cfg.record_dirs(role):
            if d.is_dir():
                files += sorted(d.glob("*.md"))
    for p in files:
        try:
            fm = frontmatter(read(p)[:8000])
        except OSError:
            continue
        rid = fm.get("id") or fm.get("ID") or ""
        if _ID_RE.match(rid):
            ids.add(rid)
            if rid.startswith(("OB-", "PR-")):
                recs[rid] = {"id": rid, "path": p, "fm": fm,
                             "rel": cfg.rel(p) if hasattr(cfg, "rel") else str(p)}
    try:
        for e in load_entities(cfg)[0].values():
            if _ID_RE.match(e.get("id", "")):
                ids.add(e["id"])
    except Exception:
        pass
    return ids, recs


def _v3_parse_list(fm: dict, key: str) -> list[str]:
    v = fm.get(key, "")
    v = str(v).strip()
    if not v:
        return []
    if v.startswith("["):
        try:
            parsed = json.loads(v)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
        v = v.strip("[]")
    return [x.strip().strip("'\"") for x in v.split(",") if x.strip()]


def _v3_flag(fm: dict, key: str) -> bool:
    return str(fm.get(key, "")).strip().lower() in ("true", "yes", "1")


def _v3_findings(cfg: Cfg, out: list[str], code: str, path, rid: str,
                 why: str, fix: str) -> None:
    rel = cfg.rel(path) if hasattr(cfg, "rel") else str(path)
    out.append(f"{code} {rel}: {why}")
    V3_STRUCTURED.append({"code": code, "severity": "error",
                          "path": rel, "record_id": rid, "why": why,
                          "fix_hint": fix})


def _v3_recs(cfg: Cfg, section: str, default_dir: str, prefix: str) -> tuple[list[dict], set[str]]:
    dirs = _v3_dirs(cfg, section, default_dir)
    # The id universe spans BOTH v3 modules: an OB bound_processes ref must
    # resolve against processes/, and a PR objective_ids ref against
    # objectives/ — whichever lint is running.
    other, other_default = (("dept", "processes") if section == "objective"
                            else ("objective", "objectives"))
    for d in _v3_dirs(cfg, other, other_default):
        if d not in dirs:
            dirs.append(d)
    scan = _v3_scan_dirs(cfg, section, dirs)
    ids, recs = _v3_id_universe(cfg, scan)
    mine = [r for rid, r in sorted(recs.items()) if rid.startswith(prefix)]
    return mine, ids


def lint_objective(cfg: Cfg) -> list[str]:
    """OB001-OB009 over `OB-*` records. Silent unless schema_version >= 3 and
    the `objective` module is enabled (run_lint already gates on the module)."""
    if not _v3_on(cfg, "objective"):
        return []
    recs, ids = _v3_recs(cfg, "objective", "objectives", "OB-")
    out: list[str] = []
    by_id = {r["id"]: r for r in recs}
    pr_states = {rid: str(r["fm"].get("state", "")).lower()
                 for rid, r in _v3_id_universe(cfg, _v3_scan_dirs(cfg, "dept", _v3_dirs(cfg, "dept", "processes")))[1].items()
                 if rid.startswith("PR-")} if "dept" in cfg.modules else {}

    # OB005: decomposes_from cycles (computed once over the whole graph). Only
    # nodes ON a cycle are marked — a chain that merely leads into one is not
    # itself cyclic.
    graph = {r["id"]: _v3_parse_list(r["fm"], "decomposes_from") for r in recs}
    cyclic: set[str] = set()
    for start in graph:
        path: list[str] = []
        pos: dict[str, int] = {}
        node = start
        while node in graph and node not in pos:
            pos[node] = len(path)
            path.append(node)
            nxt = [n for n in graph[node] if n in graph]
            node = nxt[0] if nxt else None
        if node in pos:
            cyclic.update(path[pos[node]:])

    for r in recs:
        fm, rid, p = r["fm"], r["id"], r["path"]
        state = str(fm.get("state", "")).strip().lower()
        strict = state in _V3_STRICT_OBJ

        # OB001: required SMART/first-principles/binding fields present.
        if strict:
            missing = [k for k in _OB_REQUIRED if not str(fm.get(k, "")).strip()]
            if missing:
                _v3_findings(cfg, out, "OB001", p, rid,
                             f"missing required field(s) for state `{state}`: {', '.join(missing)}",
                             "declare every required field (SMART + bindings) or move the record to draft")
        # OB002: numeric target + non-vague title.
        target = str(fm.get("target", "")).strip()
        title = str(fm.get("title", "")).strip()
        if strict and target and not any(c.isdigit() for c in target) \
                and target.lower() not in ("none-yet", "n/a"):
            _v3_findings(cfg, out, "OB002", p, rid,
                         f"target `{target}` carries no number — a vague target cannot be measured",
                         "express target as a number or a comparable bound (e.g. '>= 40', '< 2%'")
        if strict and title and len(title.split()) < 3:
            _v3_findings(cfg, out, "OB002", p, rid,
                         f"title `{title}` is too vague to route work against",
                         "title the objective as an outcome, not a topic")
        # OB003: first-principles assumptions.
        if strict and not _v3_parse_list(fm, "assumptions"):
            _v3_findings(cfg, out, "OB003", p, rid,
                         "no `assumptions` — an objective without stated assumptions cannot be falsified",
                         "list the load-bearing assumptions (non-empty list)")
        # OB004: inversion / pre-mortem failure modes.
        if strict and not _v3_parse_list(fm, "failure_modes"):
            _v3_findings(cfg, out, "OB004", p, rid,
                         "no `failure_modes` — the pre-mortem is empty",
                         "name how this objective fails (non-empty list)")
        # OB005: decomposes_from cycle.
        if rid in cyclic:
            _v3_findings(cfg, out, "OB005", p, rid,
                         "`decomposes_from` participates in a cycle",
                         "break the cycle: an objective decomposes downward, never back into its descendant")
        # OB006/OB007: dangling refs.
        for pr in _v3_parse_list(fm, "bound_processes"):
            if pr not in ids:
                _v3_findings(cfg, out, "OB006", p, rid,
                             f"bound_processes names `{pr}`, which no scanned record declares",
                             "fix the id or remove the binding")
        for d_ in _v3_parse_list(fm, "decomposes_from"):
            if d_ not in ids:
                _v3_findings(cfg, out, "OB007", p, rid,
                             f"decomposes_from names `{d_}`, which no scanned record declares",
                             "fix the id or remove the link")
        # OB008: an ACTIVE objective must be carried by an active process.
        if state == "active" and not _v3_flag(fm, "kind_exempt"):
            bound = _v3_parse_list(fm, "bound_processes")
            active_pr = [b for b in bound if pr_states.get(b) == "active"]
            if not bound or (pr_states and not active_pr):
                _v3_findings(cfg, out, "OB008", p, rid,
                             "active objective has no active bound process",
                             "bind at least one `active` PR-* process, or mark `kind_exempt: true`")
        # OB009: board approval on committed states.
        if strict and not str(fm.get("board_approval_ref", "")).strip():
            _v3_findings(cfg, out, "OB009", p, rid,
                         f"state `{state}` without `board_approval_ref`",
                         "record the board/Chair approval reference before committing the objective")
    return out


def lint_process(cfg: Cfg) -> list[str]:
    """PR001-PR007 over `PR-*` process records. Silent unless schema_version >= 3
    and the `dept` module is enabled."""
    if not _v3_on(cfg, "dept"):
        return []
    recs, ids = _v3_recs(cfg, "dept", "processes", "PR-")
    out: list[str] = []
    obj_states = {}
    if "objective" in cfg.modules:
        _, obj_recs = _v3_id_universe(cfg, _v3_scan_dirs(cfg, "objective", _v3_dirs(cfg, "objective", "objectives")))
        obj_states = {rid: str(r["fm"].get("state", "")).lower() for rid, r in obj_recs.items()
                      if rid.startswith("OB-")}

    for r in recs:
        fm, rid, p = r["fm"], r["id"], r["path"]
        state = str(fm.get("state", "")).strip().lower()
        live = state in ("active", "crystallizing")

        # PR001: an active process must serve an active objective.
        objs = _v3_parse_list(fm, "objective_ids")
        if state == "active":
            active_objs = [o for o in objs if obj_states.get(o) in _V3_ACTIVE_OBJ] \
                if obj_states else objs
            if not objs or not active_objs:
                _v3_findings(cfg, out, "PR001", p, rid,
                             "active process has no active `objective_ids` — an orphan process",
                             "bind the process to an approved/active OB-* objective")
        # PR002: telemetry + report path on live processes.
        if live:
            for key in ("report_path", "telemetry_schema"):
                if not str(fm.get(key, "")).strip():
                    _v3_findings(cfg, out, "PR002", p, rid,
                                 f"missing `{key}` on a `{state}` process",
                                 f"declare `{key}` so the process's output is observable")
        # PR003: external actions need a contract clause.
        if _v3_flag(fm, "external_action") and not str(fm.get("contract_clause_id", "")).strip():
            _v3_findings(cfg, out, "PR003", p, rid,
                         "`external_action: true` without `contract_clause_id`",
                         "name the external-actions contract clause that authorizes this process")
        # PR004: every process needs an entrypoint.
        if not str(fm.get("entrypoint", "")).strip():
            _v3_findings(cfg, out, "PR004", p, rid,
                         "missing `entrypoint`",
                         "declare the command/path that runs the process")
        # PR005/006/007: dangling refs (checked against the visible id universe).
        for o in objs:
            if o not in ids:
                _v3_findings(cfg, out, "PR005", p, rid,
                             f"objective_ids names `{o}`, which no scanned record declares",
                             "fix the id or remove the binding")
        for a in _v3_parse_list(fm, "adr_ids"):
            if a not in ids:
                _v3_findings(cfg, out, "PR006", p, rid,
                             f"adr_ids names `{a}`, which no scanned record declares",
                             "fix the id or remove the binding")
        for g in _v3_parse_list(fm, "guard_ids"):
            if g not in ids:
                _v3_findings(cfg, out, "PR007", p, rid,
                             f"guard_ids names `{g}`, which no scanned record declares",
                             "fix the id or remove the binding")
    return out
