# ---------------------------------------------------------------- typology, compiler, auto-archive & code budgets

TYPOLOGY_CLASSES = ("core_context", "structure", "state", "record", "ephemeral", "evidence", "archive")
TYPOLOGY_TERMINAL = frozenset(("done", "completed", "closed", "archived", "rejected", "superseded", "cancelled", "resolved"))
TYPOLOGY_META_KEYS = frozenset(("profile", "enabled", "auto_archive_grace_days", "default_ttl_days", "archive_dir"))
TYPOLOGY_CLASS_KEYS = frozenset((
    "allowed_dirs", "required_frontmatter", "max_chars", "max_flat_files",
    "compile_target", "compile_block", "immutable", "exclude_from_hot_context",
    "budget_mode", "canonical_files", "allowed_root_scripts", "budget_exempt_dirs",
))

DEFAULT_CODE_EXTENSIONS = (
    ".py", ".js", ".ts", ".tsx", ".jsx", ".rs", ".go", ".java", ".kt",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".rb", ".php", ".sh", ".sql",
)
CODE_BUDGET_SKIP_DIRS = frozenset((
    ".git", "node_modules", ".venv", "venv", "dist", "build", "target",
    "vendor", "archive", "__pycache__", ".genome",
))
CODE_SYMBOL_RE = re.compile(
    r"^(?:(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function|class)\b|"
    r"(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\b|"
    r"func\b|def\s+\w+|class\s+\w+|"
    r"export\s+(?:const|let|var|interface|type|enum)\b)",
    re.M,
)

BEGIN_END_RE = re.compile(
    r"(<!--\s*genome:begin\s+([A-Za-z0-9_.:-]+)\s*-->\n?)(.*?)(<!--\s*genome:end\s+\2\s*-->)",
    re.S,
)
INLINE_DIRECTIVE_RE = re.compile(r"<!--\s*genome:inline\s+([^\s>]+)\s*-->")

TYPOLOGY_PROFILES: dict[str, dict[str, dict]] = {
    "minimal": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs"], "canonical_files": ["docs/ARCHITECTURE.md"], "max_chars": 24000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff"], "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md"],
                  "max_chars": 12000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["docs/decisions", "docs/regressions"], "required_frontmatter": ["id", "state"],
                   "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit"], "required_frontmatter": ["status", "ttl_days"],
                      "max_chars": 16000, "max_flat_files": 15, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research"], "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    "library": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs"], "canonical_files": ["docs/ARCHITECTURE.md"], "max_chars": 28000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff"], "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md"],
                  "max_chars": 12000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["docs/decisions", "docs/regressions", "docs/adrs"],
                   "required_frontmatter": ["id", "state"], "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/rfcs"],
                      "required_frontmatter": ["status", "ttl_days"], "max_chars": 16000, "max_flat_files": 15, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "benchmarks"], "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    "saas": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs"], "canonical_files": ["docs/ARCHITECTURE.md", "docs/RUNBOOK.md"],
                      "max_chars": 28000, "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff"], "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md"],
                  "max_chars": 14000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["docs/decisions", "docs/regressions", "docs/adrs"],
                   "required_frontmatter": ["id", "state"], "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/incidents"],
                      "required_frontmatter": ["status", "ttl_days"], "max_chars": 16000, "max_flat_files": 15, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research"], "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    "holon-venture": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 14000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs", "objectives", "guards", "processes"],
                      "canonical_files": ["docs/ARCHITECTURE.md"], "max_chars": 24000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": ["."], "canonical_files": ["PROGRESS.md"],
                  "max_chars": 12000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["adrs", "docs/decisions", "docs/regressions"],
                   "required_frontmatter": ["id", "state"], "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/reports"],
                      "required_frontmatter": ["status", "ttl_days"], "max_chars": 12000, "max_flat_files": 12, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research"], "max_flat_files": 25, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    "holon-holding": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs", "guards", "goal-pipeline"],
                      "canonical_files": ["docs/ARCHITECTURE.md"], "max_chars": 28000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "board/packs"], "canonical_files": ["PROGRESS.md"],
                  "max_chars": 14000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["adrs", "docs/decisions", "docs/regressions"],
                   "required_frontmatter": ["id", "state"], "immutable": True, "max_flat_files": 50, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/design"],
                      "required_frontmatter": ["status", "ttl_days"], "max_chars": 16000, "max_flat_files": 20, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research"], "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    # ---------------------------------------------------------------- typology v2 (2026-12-23)
    # quant-research: the data-spine profile (pioneer-qf shape). Data dirs are
    # evidence/structure, `archive/` is a SANCTIONED cold store (excluded from hot
    # context), `logs/`+`runs/` are ephemeral, and `doctrine/`+`core/` carry the
    # prereg vault pattern. Pair with `ops.bulk_globs` extended by the binary
    # extensions E317 already nets (*.parquet *.pkl *.npz *.onnx *.ex5 *.ex4 *.h5).
    "quant-research": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs", "strategies/mql5", "engine", "doctrine"],
                      "canonical_files": ["docs/ARCHITECTURE.md"], "max_chars": 28000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff", "core"],
                  "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md", "core/asks.md"],
                  "max_chars": 12000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        # No required_frontmatter on record/ephemeral: a quant desk's doctrine/,
        # core/ and logs/ docs are protocol prose and run logs, not AD/RG records —
        # demanding `id/state` would false-positive the whole corpus. Repos that
        # DO keep record frontmatter tighten it via [typology.record].
        "record": {"allowed_dirs": ["docs/decisions", "docs/regressions", "doctrine", "core"],
                   "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "logs", "runs"],
                      "max_chars": 16000, "max_flat_files": 15, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research", "Shared/data", "data", "strategies"],
                     "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    # infra-docker: declared root entrypoints. `allowed_root_scripts` is the new
    # class key that keeps `deploy-*.sh`-style launchers from reading as W017/E306
    # strays; compose/docker/systemd/monitoring are the structure dirs.
    "infra-docker": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["AGENTS.md", "README.md"], "max_chars": 16000,
                         "allowed_root_scripts": ["deploy-*.sh", "deploy.sh", "provision-*.sh", "sync-*.sh"],
                         "compile_target": "AGENTS.md", "compile_block": "typology_map", "budget_mode": "error"},
        "structure": {"allowed_dirs": ["docs", "docker", "compose", "systemd", "monitoring"],
                      "canonical_files": ["docs/ARCHITECTURE.md", "docs/RUNBOOK.md"], "max_chars": 28000,
                      "compile_target": "docs/ARCHITECTURE.md", "compile_block": "structure_map", "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff", "var"], "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md"],
                  "max_chars": 12000, "compile_target": "PROGRESS.md", "compile_block": "state_rollup", "budget_mode": "error"},
        "record": {"allowed_dirs": ["docs/decisions", "docs/regressions", "docs/adrs"],
                   "required_frontmatter": ["id", "state"], "immutable": True, "max_flat_files": 40, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/incidents", "var/log", "backups"],
                      "required_frontmatter": ["status", "ttl_days"], "max_chars": 16000, "max_flat_files": 15, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["evidence", "research"], "max_flat_files": 30, "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive", "backups/archive"], "exclude_from_hot_context": True,
                    "compile_block": "archive_index", "budget_mode": "warn"},
    },
    # kb-vault: a pure-Markdown knowledge vault (medical-research/toe shape,
    # measured 2026-12-23 — 307 + 425 .md files, ZERO carrying `updated:`/`sources:`
    # or `status:`/`ttl_days:` frontmatter). No required_frontmatter on ANY class:
    # the vault accepts both the `id/kind/state` record dialect and bare `title:`
    # notes, and its dated-plan convention is filename-date, not frontmatter —
    # demanding either shape would mass-E602 the corpus on day one. Non-git safe:
    # nothing here needs git, and `genome/kinds/` is where a vault declares its
    # own record kinds.
    #
    # Dir coverage is the UNION of both live repos; a vault narrows it per-repo
    # with `[typology.<class>] allowed_dirs` overrides (e.g. medical keeps
    # `research/`+`prereg/`, toe keeps `thesis-kb/`+`ontology/`+`docs/thesis/`).
    # Root `thesis*.md` monographs stay UNCLASSIFIED by construction — no class
    # claims bare root `*.md`, and they carry no frontmatter — so they draw no
    # E601/E602/E603 at all. `docs/generated/` sits in evidence (not structure)
    # because emitters own their size; a char budget there would flag the tool's
    # own output. Evidence carries no max_flat_files: vault corpora
    # (`research/sources` ~65, `thesis-kb/claims` ~45) are flat by design and
    # W604's categorize remedy does not apply to them.
    "kb-vault": {
        "core_context": {"allowed_dirs": ["."], "canonical_files": ["README.md", "AGENTS.md"], "max_chars": 12000,
                         "budget_mode": "warn"},
        "structure": {"allowed_dirs": ["docs", "ontology", "genome"], "max_chars": 28000, "budget_mode": "warn"},
        "state": {"allowed_dirs": [".", "docs/handoff", "docs/registers"],
                  "canonical_files": ["PROGRESS.md", "docs/handoff/STATE.md"],
                  "max_chars": 12000, "budget_mode": "warn"},
        # `record` = the durable decision/register surface: minted records,
        # append-only registers, preregistrations, and the vault's own decision
        # briefs (toe `docs/kb`, `thesis-kb/{decisions,invariants}`). Classification
        # is first-match, so `thesis-kb`'s remaining subtrees fall through to
        # `evidence`.
        "record": {"allowed_dirs": ["docs/records", "docs/registers", "docs/decisions", "docs/regressions",
                                    "docs/kb", "prereg",
                                    "thesis-kb/decisions", "thesis-kb/invariants"],
                   "immutable": True, "max_flat_files": 60, "budget_mode": "warn"},
        "ephemeral": {"allowed_dirs": ["docs/plans", "docs/audit", "docs/handoff", "inbox"],
                      "max_chars": 16000, "max_flat_files": 25, "budget_mode": "warn"},
        "evidence": {"allowed_dirs": ["research", "evidence", "papers", "assets", "data",
                                      "docs/answer", "docs/thesis", "docs/generated", "thesis-kb"],
                     "budget_mode": "warn"},
        "archive": {"allowed_dirs": ["archive", "docs/archive"], "exclude_from_hot_context": True,
                    "budget_mode": "warn"},
    },
}

_COMPETING_STATE_NAMES = frozenset(("PROGRESS.md", "STATUS.md", "STATE.md", "CURRENT_STATE.md"))
_DATE_PREFIX_RE = re.compile(r"^(\d{4})-(\d{2})-\d{2}\b")
_DATE_ANY_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def _typology_raw(cfg: Cfg) -> dict:
    raw = getattr(cfg, "typology", None)
    return raw if isinstance(raw, dict) else {}


def resolve_typology(cfg: Cfg) -> dict:
    """Resolve effective typology settings by merging profile defaults with `[typology]` overrides."""
    raw = _typology_raw(cfg)
    prof_name = str(raw.get("profile") or "minimal")
    base_prof = TYPOLOGY_PROFILES.get(prof_name, TYPOLOGY_PROFILES["minimal"])
    classes: dict[str, dict] = {}
    for cls in TYPOLOGY_CLASSES:
        merged = dict(base_prof.get(cls, {}))
        ov = raw.get(cls)
        if isinstance(ov, dict):
            for k, v in ov.items():
                if k in TYPOLOGY_CLASS_KEYS:
                    merged[k] = v
        classes[cls] = merged
    # allowed_root_scripts is a class-level key that feeds the OPS checks
    # (W017/E306), not a doc rule — collect the union across classes so a profile
    # can declare its root entrypoints once, under whichever class owns context.
    ars: list[str] = []
    for cls in TYPOLOGY_CLASSES:
        v = classes[cls].get("allowed_root_scripts")
        for g in (v if isinstance(v, list) else [v] if isinstance(v, str) else []):
            if str(g) not in ars:
                ars.append(str(g))
    return {
        "enabled": bool(raw.get("enabled", False)),
        "profile": prof_name if prof_name in TYPOLOGY_PROFILES else "minimal",
        "auto_archive_grace_days": int(raw.get("auto_archive_grace_days", 7)),
        "default_ttl_days": int(raw.get("default_ttl_days", 14)),
        "archive_dir": str(raw.get("archive_dir") or "archive").strip().strip("/") or "archive",
        "classes": classes,
        "allowed_root_scripts": ars,
    }


def _norm_rel(rel: str) -> str:
    norm = rel.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _in_allowed_dirs(rel: str, allowed_dirs: list[str]) -> bool:
    rel_n = _norm_rel(rel)
    parent = rel_n.rsplit("/", 1)[0] if "/" in rel_n else "."
    for d in allowed_dirs:
        dn = _norm_rel(str(d)).rstrip("/") or "."
        if dn == ".":
            if "/" not in rel_n:
                return True
        elif parent == dn or parent.startswith(dn + "/") or rel_n.startswith(dn + "/"):
            return True
    return False


def _typology_docs(cfg: Cfg) -> list[Path]:
    """All markdown docs in the repo outside heavy/hidden dirs (including archive when needed)."""
    out: list[Path] = []
    for dirpath, dirs, files in os.walk(cfg.root):
        dirs[:] = sorted(d for d in dirs if d not in HEAVY_DIRS and not d.startswith("."))
        for fn in sorted(files):
            if fn.lower().endswith(".md"):
                out.append(Path(dirpath) / fn)
    return out


def _doc_class(cfg: Cfg, rel: str, fm: dict[str, str], tcfg: dict) -> str | None:
    """Infer a doc's typology class from frontmatter first, then archive/canonical/dir conventions."""
    rel_n = _norm_rel(rel)
    for k in ("doc_class", "typology_class"):
        val = (fm.get(k) or "").strip().lower()
        if val in TYPOLOGY_CLASSES:
            return val
    ta = tcfg["archive_dir"]
    if rel_n.startswith(ta + "/") or is_archived(cfg, rel_n):
        return "archive"
    name = rel_n.rsplit("/", 1)[-1]
    if name in ("INDEX.md", "README.md") and "/" in rel_n:
        return None
    for cls in ("core_context", "state", "structure", "record", "ephemeral", "evidence"):
        spec = tcfg["classes"].get(cls, {})
        cfiles = [str(x) for x in spec.get("canonical_files", [])]
        if rel_n in cfiles or name in cfiles:
            return cls
    if name in _COMPETING_STATE_NAMES and "/" not in rel_n:
        return "state"
    for cls in ("record", "ephemeral", "evidence", "structure"):
        spec = tcfg["classes"].get(cls, {})
        adirs = [str(x) for x in spec.get("allowed_dirs", [])]
        if adirs and _in_allowed_dirs(rel_n, adirs):
            return cls
    return None


def _parse_iso_date(s: str) -> dt.date | None:
    m = _DATE_ANY_RE.search(str(s or ""))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _doc_date(rel: str, fm: dict[str, str], path: Path) -> dt.date | None:
    for k in ("completed_at", "closed_at", "updated", "updated_at", "date", "created", "created_at"):
        d = _parse_iso_date(fm.get(k, ""))
        if d is not None:
            return d
    d = _parse_iso_date(rel.rsplit("/", 1)[-1])
    if d is not None:
        return d
    try:
        return dt.date.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return None


def _live_inbound_refs(cfg: Cfg, target_rel: str) -> list[str]:
    """Return live (non-archived, non-self) markdown/source files referencing `target_rel`."""
    rel_n = _norm_rel(target_rel)
    base = rel_n.rsplit("/", 1)[-1]
    hits: list[str] = []
    for p in _typology_docs(cfg):
        prel = _norm_rel(cfg.rel(p))
        if prel == rel_n or is_archived(cfg, prel):
            continue
        text = read(p)
        if is_tombstone(text):
            continue
        if rel_n in text:
            hits.append(prel)
            continue
        # Check markdown link or backtick pointer targeting the basename when unique enough
        for _, tok in pointers(text, set()):
            if _norm_rel(tok) == rel_n or (("/" not in tok) and tok == base and rel_n.endswith("/" + base)):
                hits.append(prel)
                break
    return sorted(set(hits))


def _is_git_ignored(cfg: Cfg, rel: str) -> bool:
    if not is_git(cfg):
        return False
    rc, _, _ = sh_checked(cfg.root, "git", "check-ignore", "-q", _norm_rel(rel))
    return rc == 0


def _ephemeral_archivable(cfg: Cfg, p: Path, rel: str, fm: dict[str, str], tcfg: dict,
                          as_of: dt.date | None = None) -> tuple[bool, str]:
    """Return (is_archivable, reason) for an ephemeral doc based on terminal grace or TTL expiry."""
    now_d = as_of or dt.date.today()
    status = (fm.get("status") or fm.get("state") or "").strip().lower()
    doc_d = _doc_date(rel, fm, p)
    if doc_d is None:
        return False, ""
    age = (now_d - doc_d).days
    grace = tcfg["auto_archive_grace_days"]
    if status in TYPOLOGY_TERMINAL and age >= grace:
        return True, f"terminal `{status}` ({age}d >= grace {grace}d)"
    ttl_raw = fm.get("ttl_days")
    try:
        ttl = int(str(ttl_raw).strip()) if ttl_raw not in (None, "") else tcfg["default_ttl_days"]
    except ValueError:
        ttl = tcfg["default_ttl_days"]
    if ttl > 0 and age >= ttl and status not in ("active", "living", "pinned"):
        return True, f"expired TTL ({age}d >= ttl_days {ttl})"
    return False, ""


def _categorize_bucket(rel: str, fm: dict[str, str]) -> str:
    name = rel.rsplit("/", 1)[-1]
    m = _DATE_PREFIX_RE.match(name)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    d = _parse_iso_date(fm.get("date", "") or fm.get("created", "") or fm.get("created_at", ""))
    if d is not None:
        return f"{d.year:04d}-{d.month:02d}"
    for k in ("topic", "doc_class", "typology_class", "category"):
        v = (fm.get(k) or "").strip()
        if v:
            return slugify(v, 32) or "misc"
    return "undated"


# ---------------------------------------------------------------- lint_typology

def lint_typology_profile(cfg: Cfg) -> list[str]:
    """E607/W607: the declared profile name is law.

    `resolve_typology` has always fallen back to `minimal` on an unknown name —
    correct for forward compat, silent as a defect: a typo'd `profile = "libary"`
    downgrades every class budget without saying so. E607 names the bad spelling
    whenever a `[typology]` section declares one (enabled or not — the declaration
    is the intent). W607 covers the other silent downgrade: `enabled = true` with
    no `profile` at all runs the implicit `minimal`, which the reader may not know
    is weaker than what they pictured.
    """
    raw = _typology_raw(cfg)
    if not raw:
        return []
    out: list[str] = []
    prof = raw.get("profile")
    if prof is not None and str(prof) not in TYPOLOGY_PROFILES:
        out.append(f"E607 [typology] profile `{prof}` is not a known profile "
                   f"({', '.join(sorted(TYPOLOGY_PROFILES))}) — it fell back to `minimal`; "
                   f"fix the spelling (a typo silently weakens every class budget)")
    if raw.get("enabled") and prof in (None, ""):
        out.append("W607 [typology] enabled with no `profile` — the implicit `minimal` "
                   "profile applies; declare `profile = \"...\"` so the choice is explicit")
    return out


def lint_typology(cfg: Cfg, *, as_of: dt.date | None = None) -> list[str]:
    """Validate declarative 7-class document typology when `[typology] enabled = true`."""
    tcfg = resolve_typology(cfg)
    if not tcfg["enabled"]:
        return []
    out: list[str] = []
    docs = _typology_docs(cfg)
    state_docs: list[str] = []
    dir_counts: dict[str, list[tuple[str, dict[str, str]]]] = {}

    for p in docs:
        rel = _norm_rel(cfg.rel(p))
        text = read(p)
        if is_tombstone(text):
            continue
        fm = frontmatter(text)
        cls = _doc_class(cfg, rel, fm, tcfg)
        if cls is None:
            continue
        spec = tcfg["classes"].get(cls, {})
        parent = rel.rsplit("/", 1)[0] if "/" in rel else "."
        name = rel.rsplit("/", 1)[-1]
        if cls != "archive" and name not in ("INDEX.md", "README.md"):
            dir_counts.setdefault(parent, []).append((rel, fm))

        if cls == "state":
            state_docs.append(rel)

        # E601: doc sits outside declared allowed_dirs
        adirs = [str(x) for x in spec.get("allowed_dirs", [])]
        if adirs and not _in_allowed_dirs(rel, adirs):
            target = adirs[0].rstrip("/")
            dest = f"{target}/{name}" if target != "." else name
            remedy = f"`genome archive --apply` or `mv {rel} {dest}`" if cls == "archive" else f"`mv {rel} {dest}`"
            out.append(f"E601 {rel} is class `{cls}` outside allowed_dirs {adirs} — move to `{dest}` ({remedy})")

        # E602: missing required frontmatter fields
        req_fm = [str(x) for x in spec.get("required_frontmatter", [])]
        if req_fm and cls != "archive":
            missing = [k for k in req_fm if not str(fm.get(k, "")).strip()]
            if missing:
                out.append(f"E602 {rel} (class `{cls}`) missing required frontmatter: {', '.join(missing)}")

        # E603 / W603: doc exceeds class max_chars budget. `budget_exempt_dirs` lifts ONLY this
        # budget — placement (E601) and required frontmatter (E602) still apply inside the dirs.
        max_chars = spec.get("max_chars")
        exempt = [str(x) for x in spec.get("budget_exempt_dirs", [])]
        if (isinstance(max_chars, (int, float)) and max_chars > 0 and len(text) > int(max_chars)
                and not (exempt and _in_allowed_dirs(rel, exempt))):
            mode = str(spec.get("budget_mode") or ("error" if cls in ("core_context", "state") else "warn")).lower()
            code = "E603" if mode == "error" else "W603"
            out.append(f"{code} {rel} (class `{cls}`) is {len(text)} chars > max_chars {int(max_chars)} — "
                       f"split or archive history (never drop invariants)")

        # W605: ephemeral doc ready for reversible auto-archive
        if cls == "ephemeral":
            ready, reason = _ephemeral_archivable(cfg, p, rel, fm, tcfg, as_of=as_of)
            if ready:
                refs = _live_inbound_refs(cfg, rel)
                if not refs:
                    out.append(f"W605 {rel} is {reason} with 0 live inbound links — `genome archive --apply`")

    # W604: directory exceeds max_flat_files
    for drel, items in sorted(dir_counts.items()):
        if drel == ".":
            continue
        cap = None
        for cls in ("ephemeral", "record", "evidence", "structure"):
            spec = tcfg["classes"].get(cls, {})
            adirs = [str(x) for x in spec.get("allowed_dirs", [])]
            if adirs and _in_allowed_dirs(drel + "/_probe.md", adirs) and spec.get("max_flat_files"):
                cap = int(spec["max_flat_files"])
                break
        if cap is not None and len(items) > cap:
            buckets: dict[str, int] = {}
            for r, fm in items:
                bk = _categorize_bucket(r, fm)
                buckets[bk] = buckets.get(bk, 0) + 1
            plan = ", ".join(f"{bk}/ ({n})" for bk, n in sorted(buckets.items())[:5])
            out.append(f"W604 {drel}/ holds {len(items)} flat docs > max_flat_files {cap} — "
                       f"`genome categorize --dir {drel}` groups into {plan} + INDEX.md")

    # W606: multiple competing state docs
    if len(state_docs) > 1:
        uniq = sorted(set(state_docs))
        # Allow a repo to intentionally list one canonical doc under root and a separate handoff doc only if
        # both are NOT competing root state docs; otherwise flag clearly.
        root_states = [s for s in uniq if "/" not in s]
        if len(root_states) > 1:
            out.append(f"W606 competing state docs found: {', '.join(root_states)} — "
                       f"keep one canonical state doc and archive the rest")
        elif len(uniq) > 1:
            out.append(f"W606 competing state docs found: {', '.join(uniq)} — "
                       f"keep one canonical state doc or consolidate via `genome compile`")
    return out


# ---------------------------------------------------------------- polyglot code budgets

def _code_budget_cfg(cfg: Cfg) -> dict:
    raw = cfg.sec.get("code_budgets") or {}
    exts_raw = raw.get("extensions")
    if isinstance(exts_raw, str):
        exts = tuple(e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
                     for e in exts_raw.split(",") if e.strip())
    elif isinstance(exts_raw, list) and exts_raw:
        exts = tuple(str(e).strip().lower() if str(e).strip().startswith(".") else "." + str(e).strip().lower()
                     for e in exts_raw if str(e).strip())
    else:
        exts = DEFAULT_CODE_EXTENSIONS
    mode = str(raw.get("mode") or "warn").lower()
    if mode not in ("warn", "error"):
        mode = "warn"
    by_ext = raw.get("by_ext") if isinstance(raw.get("by_ext"), dict) else {}
    return {
        "enabled": bool(raw.get("enabled", False)),
        "max_lines": int(raw.get("max_lines", 800)),
        "max_chars": int(raw.get("max_chars", 32000)),
        "extensions": exts,
        "exclude": [str(x) for x in (raw.get("exclude") or [])],
        "mode": mode,
        "by_ext": by_ext,
    }


def scan_code_budgets(cfg: Cfg) -> dict:
    """Measure line count, char count, and symbol density across configured polyglot extensions."""
    bcfg = _code_budget_cfg(cfg)
    ext_set = set(bcfg["extensions"])
    skip_dirs = set(CODE_BUDGET_SKIP_DIRS)
    tcfg = resolve_typology(cfg)
    skip_dirs.add(tcfg["archive_dir"].split("/")[0])
    scanned = 0
    violations: list[dict] = []
    for dirpath, dirs, files in os.walk(cfg.root):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith("."))
        for fn in sorted(files):
            ext = Path(fn).suffix.lower()
            if ext not in ext_set:
                continue
            p = Path(dirpath) / fn
            rel = _norm_rel(cfg.rel(p))
            if any(gmatch(rel, g, cfg) for g in bcfg["exclude"]):
                continue
            if sensitive_match(rel, cfg):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            scanned += 1
            ov = bcfg["by_ext"].get(ext) if isinstance(bcfg["by_ext"].get(ext), dict) else {}
            max_lines = int(ov.get("max_lines", bcfg["max_lines"]))
            max_chars = int(ov.get("max_chars", bcfg["max_chars"]))
            lines = len(text.splitlines())
            chars = len(text)
            if lines <= max_lines and chars <= max_chars:
                continue
            symbols = len(CODE_SYMBOL_RE.findall(text))
            split_hint = "split by subsystem/module" if symbols >= 8 else "extract helpers or data tables"
            violations.append({
                "path": rel, "ext": ext, "lines": lines, "max_lines": max_lines,
                "chars": chars, "max_chars": max_chars, "symbols": symbols,
                "hint": split_hint,
                "mode": bcfg["mode"],
            })
    return {"scanned": scanned, "mode": bcfg["mode"], "max_lines": bcfg["max_lines"],
            "max_chars": bcfg["max_chars"], "violations": violations}


def lint_code_budgets(cfg: Cfg) -> list[str]:
    bcfg = _code_budget_cfg(cfg)
    if not bcfg["enabled"]:
        return []
    rep = scan_code_budgets(cfg)
    code = "E030" if rep["mode"] == "error" else "W030"
    out: list[str] = []
    for v in rep["violations"]:
        reasons = []
        if v["lines"] > v["max_lines"]:
            reasons.append(f"{v['lines']} lines > {v['max_lines']}")
        if v["chars"] > v["max_chars"]:
            reasons.append(f"{v['chars']} chars > {v['max_chars']}")
        out.append(f"{code} {v['path']} ({', '.join(reasons)}; {v['symbols']} top-level symbols) — {v['hint']}")
    return out


def cmd_budgets(args) -> None:
    cfg = find_cfg()
    rep = scan_code_budgets(cfg)
    if getattr(args, "json", False):
        jprint(rep)
        return
    vs = rep["violations"]
    print(f"budgets: scanned {rep['scanned']} file(s), {len(vs)} monolith(s) "
          f"(max_lines={rep['max_lines']}, max_chars={rep['max_chars']}, mode={rep['mode']})")
    cap = len(vs) if getattr(args, "all", False) else min(len(vs), 25)
    for v in vs[:cap]:
        print(f"  {v['path']}  {v['lines']}L / {v['chars']}B / {v['symbols']} sym  — {v['hint']}")
    if len(vs) > cap:
        print(f"  … and {len(vs) - cap} more (--all)")


# ---------------------------------------------------------------- Option-A deterministic compiler

def _render_typology_map(tcfg: dict) -> str:
    rows = [
        "| Class | Allowed dirs | Required frontmatter | Max chars | Flags |",
        "|---|---|---|---|---|",
    ]
    for cls in TYPOLOGY_CLASSES:
        s = tcfg["classes"].get(cls, {})
        adirs = ", ".join(f"`{d}`" for d in s.get("allowed_dirs", [])) or "—"
        rfm = ", ".join(f"`{k}`" for k in s.get("required_frontmatter", [])) or "—"
        mc = str(int(s["max_chars"])) if s.get("max_chars") else "—"
        flags = []
        if s.get("immutable"):
            flags.append("immutable")
        if s.get("exclude_from_hot_context"):
            flags.append("cold")
        if s.get("compile_block"):
            flags.append(f"block:{s['compile_block']}")
        rows.append(f"| `{cls}` | {adirs} | {rfm} | {mc} | {', '.join(flags) or '—'} |")
    return "\n".join(rows) + "\n"


def _render_structure_map(cfg: Cfg, tcfg: dict) -> str:
    entries: list[str] = []
    for p in sorted(cfg.root.iterdir(), key=lambda x: x.name):
        if p.name.startswith(".") or p.name in HEAVY_DIRS or p.name == "__pycache__":
            continue
        rel = _norm_rel(cfg.rel(p))
        if sensitive_match(rel, cfg) or _is_git_ignored(cfg, rel):
            continue
        if p.is_dir():
            count = sum(1 for _ in p.iterdir() if not _.name.startswith("."))
            entries.append(f"- `{rel}/` ({count} item(s))")
    rep = scan_code_budgets(cfg)
    lines = ["### Top-level layout", "", *(entries or ["- (empty)"]), "",
             "### Code budget summary", "",
             f"- Scanned: {rep['scanned']} file(s)",
             f"- Exceeding budget ({rep['max_lines']}L / {rep['max_chars']}B): {len(rep['violations'])}",
             f"- Archive root: `{tcfg['archive_dir']}/`"]
    return "\n".join(lines) + "\n"


def _render_state_rollup(cfg: Cfg, tcfg: dict, *, as_of: dt.date | None = None) -> str:
    open_ephem: dict[str, int] = {}
    archivable = 0
    recent_records: list[str] = []
    archive_count = 0
    for p in _typology_docs(cfg):
        rel = _norm_rel(cfg.rel(p))
        text = read(p)
        if is_tombstone(text):
            continue
        fm = frontmatter(text)
        cls = _doc_class(cfg, rel, fm, tcfg)
        if cls == "ephemeral":
            st = (fm.get("status") or fm.get("state") or "unspecified").strip().lower()
            open_ephem[st] = open_ephem.get(st, 0) + 1
            ready, _ = _ephemeral_archivable(cfg, p, rel, fm, tcfg, as_of=as_of)
            if ready and not _live_inbound_refs(cfg, rel):
                archivable += 1
        elif cls == "record":
            rid = fm.get("id") or fm.get("ID") or p.stem
            rst = fm.get("state") or fm.get("Status") or "unknown"
            recent_records.append(f"- `{rid}` [{rst}] `{rel}`")
        elif cls == "archive" and p.name != "INDEX.md":
            archive_count += 1
    tr_open = 0
    if cfg.has("transients"):
        tr_open = sum(1 for r in load_transients(cfg) if r.get("status") == "open")
    monoliths = len(scan_code_budgets(cfg)["violations"])
    ephem_summary = ", ".join(f"{k}: {v}" for k, v in sorted(open_ephem.items())) or "none"
    lines = [
        f"- Profile: `{tcfg['profile']}`",
        f"- Ephemeral docs by status: {ephem_summary}",
        f"- Archivable ephemerals (0 live inbound refs): {archivable}",
        f"- Open `TRANSIENTS.md` rows: {tr_open}",
        f"- Archived docs: {archive_count}",
        f"- Code monoliths exceeding budget: {monoliths}",
    ]
    if recent_records:
        lines += ["", "Recent records:", *sorted(recent_records)[-10:]]
    return "\n".join(lines) + "\n"


def _render_archive_index(cfg: Cfg, bucket_dir: Path) -> str:
    rows = ["| File | Archived from | Reason | Archived at |", "|---|---|---|---|"]
    for p in sorted(bucket_dir.glob("*.md")):
        if p.name in ("INDEX.md", "README.md"):
            continue
        fm = frontmatter(read(p))
        rows.append(
            f"| `{p.name}` | `{fm.get('archived_from', '—')}` | "
            f"{fm.get('archive_reason', '—')} | `{fm.get('archived_at', '—')}` |"
        )
    return "\n".join(rows) + "\n"


def _apply_begin_end(text: str, block: str, body: str) -> tuple[str, bool]:
    """Replace `<!-- genome:begin <block> --> ... <!-- genome:end <block> -->` preserving framing prose."""
    body_n = body if body.endswith("\n") else body + "\n"
    new_block = f"<!-- genome:begin {block} -->\n{body_n}<!-- genome:end {block} -->"
    for m in BEGIN_END_RE.finditer(text):
        if m.group(2) == block:
            updated = text[:m.start()] + new_block + text[m.end():]
            return updated, updated != text
    updated = (text.rstrip("\n") + "\n\n" + new_block + "\n").lstrip("\n")
    return updated, updated != text


def _check_inline_safety(cfg: Cfg, rel_doc: str, text: str) -> list[str]:
    """E315: refuse to inline any sensitive or git-ignored file via `<!-- genome:inline ... -->`."""
    errs: list[str] = []
    for m in INLINE_DIRECTIVE_RE.finditer(text):
        target = _norm_rel(m.group(1))
        reason = sensitive_match(target, cfg)
        if reason:
            errs.append(f"E315 {rel_doc} attempts to inline sensitive file `{target}` ({reason})")
        elif _is_git_ignored(cfg, target):
            errs.append(f"E315 {rel_doc} attempts to inline git-ignored file `{target}`")
    return errs


def compile_docs(cfg: Cfg, *, check: bool = False, dry_run: bool = False, as_of: dt.date | None = None) -> dict:
    """Deterministically compile marker-wrapped blocks across configured typology targets."""
    tcfg = resolve_typology(cfg)
    errors: list[str] = []
    changed: list[str] = []
    checked: list[str] = []
    targets: list[tuple[str, str]] = []
    for cls in ("core_context", "structure", "state"):
        spec = tcfg["classes"].get(cls, {})
        tgt = spec.get("compile_target")
        blk = spec.get("compile_block")
        if isinstance(tgt, str) and tgt.strip() and isinstance(blk, str) and blk.strip():
            targets.append((_norm_rel(tgt), blk.strip()))
    # Check existing target files for E315 sensitive/ignored targets and inline directives
    for rel, blk in targets:
        reason = sensitive_match(rel, cfg)
        if reason:
            errors.append(f"E315 compile target `{rel}` matches sensitive pattern ({reason})")
            continue
        if _is_git_ignored(cfg, rel):
            errors.append(f"E315 compile target `{rel}` is git-ignored")
            continue
        p = cfg.root / rel
        if p.is_file():
            errs = _check_inline_safety(cfg, rel, read(p))
            if errs:
                errors.extend(errs)
                continue
        if blk == "typology_map":
            body = _render_typology_map(tcfg)
        elif blk == "structure_map":
            body = _render_structure_map(cfg, tcfg)
        elif blk == "state_rollup":
            body = _render_state_rollup(cfg, tcfg, as_of=as_of)
        else:
            continue
        existing = read(p) if p.is_file() else ""
        # Only auto-create target if it already exists OR has its marker, OR explicitly declared in typology
        if not p.is_file() and not _typology_raw(cfg).get("enabled"):
            continue
        if not p.is_file():
            title = Path(rel).stem.replace("_", " ").replace("-", " ").title()
            existing = f"# {title}\n"
        updated, did_change = _apply_begin_end(existing, blk, body)
        checked.append(rel)
        if did_change:
            changed.append(rel)
            if not check and not dry_run:
                atomic_write(p, updated)

    # Archive bucket INDEX.md compilation
    arch_root = cfg.root / tcfg["archive_dir"]
    if arch_root.is_dir():
        for bdir in sorted(d for d in arch_root.iterdir() if d.is_dir() and not d.name.startswith(".")):
            idx_rel = _norm_rel(cfg.rel(bdir / "INDEX.md"))
            if sensitive_match(idx_rel, cfg) or _is_git_ignored(cfg, idx_rel):
                errors.append(f"E315 archive index `{idx_rel}` is sensitive or git-ignored")
                continue
            existing = read(bdir / "INDEX.md") if (bdir / "INDEX.md").is_file() else f"# Archive {bdir.name}\n"
            body = _render_archive_index(cfg, bdir)
            updated, did_change = _apply_begin_end(existing, "archive_index", body)
            checked.append(idx_rel)
            if did_change:
                changed.append(idx_rel)
                if not check and not dry_run:
                    atomic_write(bdir / "INDEX.md", updated)

    return {"checked": checked, "changed": changed, "errors": errors, "check": check, "dry_run": dry_run}


def cmd_compile(args) -> None:
    cfg = find_cfg()
    rep = compile_docs(cfg, check=bool(getattr(args, "check", False)),
                       dry_run=bool(getattr(args, "dry_run", False)))
    if getattr(args, "json", False):
        jprint(rep)
    else:
        for e in rep["errors"]:
            print(e, file=sys.stderr)
        if rep["changed"]:
            verb = "would update" if (rep["dry_run"] or rep["check"]) else "updated"
            print(f"compile: {verb} {len(rep['changed'])} file(s): {', '.join(rep['changed'])}")
        else:
            print(f"compile: clean ({len(rep['checked'])} target(s) checked)")
    if rep["errors"]:
        raise SystemExit(ERR)
    if rep["check"] and rep["changed"]:
        raise SystemExit(1)


# ---------------------------------------------------------------- reversible auto-archive & categorize

def _moves_log_path(cfg: Cfg) -> Path:
    return cfg.root / ".genome" / "archive_moves.jsonl"


def _orig_backup_dir(cfg: Cfg) -> Path:
    return cfg.root / ".genome" / "archive_orig"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _append_move_entry(cfg: Cfg, entry: dict) -> None:
    log_p = _moves_log_path(cfg)
    log_p.parent.mkdir(parents=True, exist_ok=True)
    with open(log_p, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def _load_move_entries(cfg: Cfg) -> list[dict]:
    log_p = _moves_log_path(cfg)
    if not log_p.is_file():
        return []
    out: list[dict] = []
    for ln in log_p.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return out


def auto_archive_plan(cfg: Cfg, *, as_of: dt.date | None = None) -> dict:
    """Identify terminal/expired ephemeral docs with 0 live inbound links for reversible archiving."""
    tcfg = resolve_typology(cfg)
    candidates: list[dict] = []
    skipped_referenced: list[dict] = []
    for p in _typology_docs(cfg):
        rel = _norm_rel(cfg.rel(p))
        if is_archived(cfg, rel):
            continue
        text = read(p)
        if is_tombstone(text):
            continue
        fm = frontmatter(text)
        if _doc_class(cfg, rel, fm, tcfg) != "ephemeral":
            continue
        ready, reason = _ephemeral_archivable(cfg, p, rel, fm, tcfg, as_of=as_of)
        if not ready:
            continue
        refs = _live_inbound_refs(cfg, rel)
        doc_d = _doc_date(rel, fm, p) or (as_of or dt.date.today())
        bucket = f"{doc_d.year:04d}-{doc_d.month:02d}"
        dst = f"{tcfg['archive_dir']}/{bucket}/{p.name}"
        row = {"src": rel, "dst": dst, "bucket": bucket, "reason": reason, "refs": refs}
        if refs:
            skipped_referenced.append(row)
        else:
            candidates.append(row)
    return {"candidates": candidates, "skipped_referenced": skipped_referenced, "archive_dir": tcfg["archive_dir"]}


def apply_auto_archive(cfg: Cfg, *, as_of: dt.date | None = None) -> dict:
    """Execute reversible auto-archive plan: backup original bytes, stamp frontmatter, move, index, log."""
    plan = auto_archive_plan(cfg, as_of=as_of)
    tcfg = resolve_typology(cfg)
    moved: list[dict] = []
    ts_day = (as_of or dt.date.today()).isoformat()
    orig_dir = _orig_backup_dir(cfg)
    existing_n = len(_load_move_entries(cfg))
    for i, c in enumerate(plan["candidates"], 1):
        src = cfg.root / c["src"]
        dst = cfg.root / c["dst"]
        if not src.is_file() or dst.exists():
            continue
        raw_bytes = src.read_bytes()
        sha = _sha256_bytes(raw_bytes)
        move_id = f"AM-{existing_n + i:04d}"
        orig_dir.mkdir(parents=True, exist_ok=True)
        (orig_dir / f"{move_id}.bak").write_bytes(raw_bytes)
        stamped = set_front(raw_bytes.decode("utf-8", errors="replace"), {
            "archived_at": ts_day,
            "archive_reason": c["reason"],
            "archived_from": c["src"],
        })
        dst.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(dst, stamped)
        src.unlink()
        entry = {
            "id": move_id, "kind": "archive", "src": c["src"], "dst": c["dst"],
            "sha256": sha, "dst_sha256": _sha256_bytes(dst.read_bytes()),
            "ts": now(), "reason": c["reason"], "rolled_back": False,
        }
        _append_move_entry(cfg, entry)
        moved.append(entry)
    # Refresh archive bucket INDEX.md and PROGRESS.md rollup if configured
    if moved:
        compile_docs(cfg, check=False, dry_run=False, as_of=as_of)
    return {"moved": moved, "skipped_referenced": plan["skipped_referenced"], "archive_dir": tcfg["archive_dir"]}


def rollback_archive_move(cfg: Cfg, target: str) -> dict:
    """Restore an archived or categorized file verbatim and verify SHA-256."""
    entries = _load_move_entries(cfg)
    active = [e for e in entries if not e.get("rolled_back")]
    if not active:
        die("no active archive/categorize moves to roll back")
    if target == "last":
        entry = active[-1]
    else:
        entry = next((e for e in reversed(active) if e.get("id") == target), None)
        if entry is None:
            die(f"no active move id `{target}` in {_moves_log_path(cfg)}")
    src = cfg.root / entry["src"]
    dst = cfg.root / entry["dst"]
    bak = _orig_backup_dir(cfg) / f"{entry['id']}.bak"
    if bak.is_file():
        data = bak.read_bytes()
    elif dst.is_file():
        data = dst.read_bytes()
    else:
        die(f"cannot roll back {entry['id']}: neither {entry['dst']} nor backup exists")
    got_sha = _sha256_bytes(data)
    want_sha = entry["sha256"] if bak.is_file() else entry.get("dst_sha256", entry["sha256"])
    if got_sha != want_sha:
        die(f"SHA-256 mismatch rolling back {entry['id']}: expected {want_sha[:12]}, got {got_sha[:12]}")
    src.parent.mkdir(parents=True, exist_ok=True)
    tmp = src.with_name(f".{src.name}.genome-tmp.{os.getpid()}.{next(_TMP_SEQ)}")
    tmp.write_bytes(data)
    os.replace(tmp, src)
    if dst.is_file():
        dst.unlink()
    if bak.is_file():
        bak.unlink()
    # Mark entry rolled_back in ledger
    for e in entries:
        if e.get("id") == entry["id"]:
            e["rolled_back"] = True
            e["rolled_back_at"] = now()
    atomic_write(_moves_log_path(cfg), "".join(json.dumps(e, sort_keys=True) + "\n" for e in entries))
    # Refresh compiled archive indices / state rollup
    if entry.get("kind") == "archive":
        compile_docs(cfg, check=False, dry_run=False)
    return {"id": entry["id"], "restored": entry["src"], "removed": entry["dst"], "sha256": got_sha}


def cmd_typology_archive(args) -> None:
    """Entry point for `genome archive` supporting manual, auto-archive, and --rollback modes."""
    cfg = find_cfg()
    if getattr(args, "rollback", None):
        res = rollback_archive_move(cfg, str(args.rollback))
        if getattr(args, "json", False):
            jprint(res)
        else:
            print(f"rolled back {res['id']}: restored `{res['restored']}` (sha256 {res['sha256'][:12]})")
        return
    if getattr(args, "path", None):
        if not getattr(args, "reason", None):
            die("manual archive requires --reason <text>")
        return cmd_archive(args)
    apply_it = bool(getattr(args, "apply", False)) and not bool(getattr(args, "dry_run", False))
    if apply_it:
        res = apply_auto_archive(cfg)
    else:
        res = auto_archive_plan(cfg)
    if getattr(args, "json", False):
        jprint(res)
        return
    if apply_it:
        print(f"archive --apply: moved {len(res['moved'])} doc(s), skipped {len(res['skipped_referenced'])} referenced")
        for m in res["moved"]:
            print(f"  {m['id']}  {m['src']} → {m['dst']}  ({m['reason']})")
    else:
        print(f"archive (dry-run): {len(res['candidates'])} candidate(s), "
              f"{len(res['skipped_referenced'])} skipped (live refs)")
        for c in res["candidates"]:
            print(f"  {c['src']} → {c['dst']}  ({c['reason']})")
    for s in res["skipped_referenced"]:
        print(f"  SKIP {s['src']} (referenced by: {', '.join(s['refs'][:3])})")


def categorize_plan(cfg: Cfg, target_dir: str | None = None) -> dict:
    """Plan progressive bucketing for directories exceeding `max_flat_files`."""
    tcfg = resolve_typology(cfg)
    dirs_to_check: list[tuple[Path, int]] = []
    if target_dir:
        d = (cfg.root / _norm_rel(target_dir)).resolve()
        if not d.is_dir() or cfg.root.resolve() not in (d, *d.parents):
            die(f"categorize: `{target_dir}` is not a directory inside this repo")
        dirs_to_check.append((d, 0))  # explicit --dir forces plan even below cap
    else:
        seen_dirs: set[Path] = set()
        for cls in ("ephemeral", "record", "evidence", "structure"):
            spec = tcfg["classes"].get(cls, {})
            cap = int(spec.get("max_flat_files") or 0)
            if not cap:
                continue
            for ad in spec.get("allowed_dirs", []):
                d = (cfg.root / _norm_rel(str(ad))).resolve()
                if d.is_dir() and d not in seen_dirs and d != cfg.root.resolve():
                    seen_dirs.add(d)
                    dirs_to_check.append((d, cap))
    moves: list[dict] = []
    blocked: list[dict] = []
    for d, cap in dirs_to_check:
        files = [f for f in sorted(d.iterdir())
                 if f.is_file() and f.suffix.lower() == ".md" and f.name not in ("INDEX.md", "README.md")
                 and not f.name.startswith(".")]
        if cap and len(files) <= cap:
            continue
        drel = _norm_rel(cfg.rel(d))
        for f in files:
            rel = _norm_rel(cfg.rel(f))
            text = read(f)
            if is_tombstone(text):
                continue
            fm = frontmatter(text)
            bucket = _categorize_bucket(rel, fm)
            dst = f"{drel}/{bucket}/{f.name}"
            refs = _live_inbound_refs(cfg, rel)
            row = {"src": rel, "dst": dst, "dir": drel, "bucket": bucket,
                   "blocked_referenced": bool(refs), "refs": refs}
            if refs:
                blocked.append(row)
            else:
                moves.append(row)
    return {"moves": moves, "blocked": blocked}


def apply_categorize(cfg: Cfg, target_dir: str | None = None) -> dict:
    plan = categorize_plan(cfg, target_dir=target_dir)
    moved: list[dict] = []
    touched_dirs: set[str] = set()
    existing_n = len(_load_move_entries(cfg))
    for i, m in enumerate(plan["moves"], 1):
        src = cfg.root / m["src"]
        dst = cfg.root / m["dst"]
        if not src.is_file() or dst.exists():
            continue
        raw_bytes = src.read_bytes()
        sha = _sha256_bytes(raw_bytes)
        move_id = f"CM-{existing_n + i:04d}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        entry = {
            "id": move_id, "kind": "categorize", "src": m["src"], "dst": m["dst"],
            "sha256": sha, "dst_sha256": sha, "ts": now(),
            "reason": f"categorize into {m['bucket']}/", "rolled_back": False,
        }
        _append_move_entry(cfg, entry)
        moved.append(entry)
        touched_dirs.add(m["dir"])
    for drel in sorted(touched_dirs):
        d = cfg.root / drel
        rows = [f"# Index — `{drel}/`", "", "| Bucket | Files |", "|---|---|"]
        for sub in sorted(x for x in d.iterdir() if x.is_dir() and not x.name.startswith(".")):
            cnt = sum(1 for x in sub.glob("*.md") if x.name not in ("INDEX.md", "README.md"))
            rows.append(f"| `{sub.name}/` | {cnt} |")
        atomic_write(d / "INDEX.md", "\n".join(rows) + "\n")
    return {"moved": moved, "blocked": plan["blocked"], "indexed_dirs": sorted(touched_dirs)}


def cmd_categorize(args) -> None:
    cfg = find_cfg()
    target_dir = getattr(args, "dir", None)
    apply_it = bool(getattr(args, "apply", False)) and not bool(getattr(args, "dry_run", False))
    res = apply_categorize(cfg, target_dir=target_dir) if apply_it else categorize_plan(cfg, target_dir=target_dir)
    if getattr(args, "json", False):
        jprint(res)
        return
    if apply_it:
        print(f"categorize --apply: moved {len(res['moved'])} doc(s), blocked {len(res['blocked'])} referenced")
        for m in res["moved"]:
            print(f"  {m['id']}  {m['src']} → {m['dst']}")
    else:
        print(f"categorize (dry-run): {len(res['moves'])} move(s), {len(res['blocked'])} blocked (referenced)")
        for m in res["moves"]:
            print(f"  {m['src']} → {m['dst']}")
    for b in res["blocked"]:
        print(f"  BLOCKED {b['src']} (referenced by: {', '.join(b['refs'][:3])})")
