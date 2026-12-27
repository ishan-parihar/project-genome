# ---------------------------------------------------------------- constants

import json
JSON_CMDS = {"context", "ask", "lint", "remediate", "doctor", "new", "show", "find", "graph", "place", "card", "impact", "atlas",
            "close", "installs", "kb", "transients", "wf", "feed", "wake", "compile", "categorize", "budgets",
            "repo-id", "state", "guard", "hooks", "layout", "kinds",
            # kernel v2 verbs (SA4 §3): every one takes --json
            "contract", "structure", "admit", "trust", "receipts", "skill", "memory", "domains"}  # commands with a --json form
MODULES = ("core", "records", "research", "ops", "agents", "outline", "integrity",
           "objective", "dept",   # objective/dept are schema_version=3 opt-ins; no profile enables them
           "guard", "daemon",      # guard/daemon are Wave-3 opt-ins (PreToolUse pipeline, mcp/serve/hooks); no profile enables them
           "layout", "learn",      # Wave-5 opt-ins (topology guardrails, skill learn-queue); no profile enables them
           "contract", "structure", "admit", "memory", "domains")  # kernel v2 (SA4): presence-gated on their [section], never in a profile
PROFILES = {
    # `integrity` is in every profile but `team`: a project-grade repo should always be
    # able to answer "does it still build", "are its required docs there" and "is its
    # declared shape intact", and those questions are what the module asks. A team
    # coordination repo has no build, so `init --profile team` leaves it out and the
    # silence is honest — a repo with no `[app]` gets no app finding at all.
    "software": ["core", "records", "integrity"],
    "research": ["core", "records", "research", "ops", "integrity"],
    "team": ["core", "records", "agents"],
    "full": [m for m in MODULES if m not in ("objective", "dept", "guard", "daemon", "layout", "learn",
                                            "contract", "structure", "admit", "memory", "domains")],
}
LEGACY_MODULES = ["core", "records", "agents"]  # what a kb.toml repo already had

STATUS_VOCAB = ("open", "in-progress", "done", "rejected", "blocked")
TERMINAL = ("done", "rejected")
HYP_VOCAB = ("open", "testing", "accepted", "rejected", "parked")
HYP_TERMINAL = ("accepted", "rejected")
ASK_VOCAB = ("open", "ruled", "withdrawn")
RETIRED_PATHS = ("closed",)  # accepted with a W507 warning (a dead role; same file as `ledger`); `genome migrate` removes it

CLASSES = ("CERT", "FORWARD", "LIVE", "OUT-OF-SAMPLE", "IN-SAMPLE")

DEFAULT_PATHS = {
    "agents": "AGENTS.md",
    "state": "docs/handoff/STATE.md",
    "entry": "docs/handoff/README.md",
    "register": "TODO.md",
    "ledger": "docs/kb/CLOSED.md",
    "worklog": "docs/kb/WORKLOG.md",
    "asks": "docs/kb/ASKS.md",
    "plans": "docs/plans",
    "audits": "docs/audit",
    "runbook": "docs/RUNBOOK.md",
    "archive": "docs/archive",
    "readme": "README.md",
    "docs": "docs",
    # records
    "decisions": "docs/decisions",
    "regressions": "docs/regressions",
    "records_index": "docs/RECORDS.md",
    # research
    "evidence": "evidence",
    "hypotheses": "docs/kb/HYPOTHESES.md",
    "quarantine": "docs/kb/QUARANTINE.md",
    "prereg": "docs/kb/PREREG.md",
    # ops
    "ownership_map": "docs/INDEX.md",
    # agents
    "feed": "docs/kb/feed.md",
    "workflows": "docs/kb/workflows",
    # core: the lifecycle register for dated plans and audits. It answers "was this
    # transient file adopted, and where did its durable knowledge land?" — the question a
    # dated plan or audit leaves behind when its work is done. Without it a dated file is
    # either silently kept or silently deleted, and nothing can tell which happened.
    "transients": "docs/kb/TRANSIENTS.md",
    # Third-party attribution. It lives at the ROOT, not under docs/, because a repo
    # that ships a binary or a vendored engine has to carry the licences and NOTICE
    # beside the artifact, and a docs/ path would be the wrong home, not a tidier one.
    # It belongs to NO module on purpose: most repos have no such file, so `init`
    # does not scaffold it and `doctor` does not require it — a repo that ships one
    # gets the role (and a `[paths]` remap) for free, and `legal_root_files` already
    # treats a root-level role path as a legal root file.
    "third_party_licenses": "THIRD_PARTY_LICENSES.md",
}
MODULE_ROLES = {
    "core": ["agents", "state", "entry", "register", "ledger", "worklog", "asks", "plans",
             "audits", "runbook", "archive", "readme", "docs", "transients"],
    "records": ["decisions", "regressions", "records_index"],
    "research": ["evidence", "hypotheses", "quarantine", "prereg"],
    "ops": ["ownership_map"],
    "agents": ["feed", "workflows"],
    "outline": ["agents"],
    # integrity owns NO role path: it validates `[app]`'s toolchain, `[docs]`'s required
    # documents and the ops-declared dirs, all of which already live in another
    # module's space. Scaffolding a dir for it would create an empty one, which E606
    # then reports. An empty list is the honest entry, and `genome init` needs it.
    "integrity": [],
    # schema_version-3 modules own record dirs (`[objective] dir`, `[dept] dir`),
    # not role paths — same honest-empty shape as integrity.
    "objective": [],
    "dept": [],
    # the wave-3 runtime surfaces own no role path either: the guard queue and the
    # graph cache live under XDG dirs, never in the repo tree.
    "guard": [],
    "daemon": [],
    # Wave-5 surfaces own no role path: [layout] governs where files live (it does
    # not own a doc role) and `learn` keeps its queue under the skills home.
    "layout": [],
    "learn": [],
    # Kernel v2 surfaces own no role path either: their state lives in the
    # declared ledgers ([admit] ledger/receipts) and XDG caches, never in a
    # scaffolded doc role.
    "contract": [],
    "structure": [],
    "admit": [],
    "memory": [],
    "domains": [],
}
APPEND_ONLY = ("ledger", "worklog", "feed", "prereg", "quarantine")
TOMBSTONE = re.compile(r"<!--\s*kb: tombstone target=\"([^\"]+)\"")
TOMBSTONE_HEAD = 8  # lines; a tombstone marker is a document header, not a sentence in it


def is_tombstone(text: str) -> bool:
    """True when this text IS a tombstone, not when it merely mentions one.

    A tombstone is a root-level pointer the archive workflow leaves behind: a heading,
    then the `<!-- kb: tombstone target="..." -->` marker, then where it went. That
    marker is a header, so it lives in the first few lines.

    Searching the whole body instead is a false-positive machine. Measured 2026-11-01
    on the live estate: the kernel's own `scripts/test_genome.py` documents this rule
    in a comment, so `TOMBSTONE.search(read(f))` matched it and `E005` fired on
    `AGENTS.md` for pointing at a live, passing test file. Any document that explains
    the mechanism is read as the mechanism. The duplicate-title pass has the same
    shape: it tests `"kb: tombstone" in body`, which a prose mention satisfies.

    Anchoring to the head closes all three at once, and it is the honest shape: a
    marker buried at line 400 is not what `genome archive` writes.
    """
    for ln in text.splitlines()[:TOMBSTONE_HEAD]:
        if TOMBSTONE.search(ln):
            return True
    return False

ZONE_RE = re.compile(r"<!-- genome:zone (\S+) sha=([0-9a-f]+) -->\n(.*?)<!-- genome:end \1 -->", re.S)
ERR = 2
MIN_CHUNK = 5  # lines; `ask` hits narrower than this point at a lead line without its content
HUB_NODE_CAP = 3000  # nodes; above this `graph hubs` ranks by degree and says betweenness was not computed
_TMP_SEQ = itertools.count()  # makes each atomic_write temp name unique within this process too
VERSION = "2026.12.27-7"
# bump for every behavioural change: a released checksum is what the fleet compares its
# vendored copies against, so rebuilding over a released version is refused outright.

# Kernel v2 verb dispatch (SA4 WP-1): the spine registers `contract`, `structure`,
# `admit`, `trust`, `receipts`, `skill`, `memory`, `domains` in 19_main.py ahead of
# their implementations. Each WP file ends with `V2_HANDLERS["<verb>"] = cmd_<verb>`;
# the dict lives HERE, not in 19_main.py, because the build concatenates src/ in
# name order — an 18i-18p module executes before 19_main and could not see a
# dict defined there. `_v2_fn` (19_main.py) resolves the handler at call time and
# dies honestly while a WP is unbuilt.
V2_HANDLERS: dict = {}

# ---------------------------------------------------------------- sensitive file dictionary
#
# Single canonical pattern list shared by E310 (lint_sensitive), E315 (compile inline guard),
# and ignore_runtime() (.gitignore managed block). Local `.env`/`.env.*` files are allowed on
# disk ONLY when properly git-ignored; example templates are always exempt.
SENSITIVE_LOCAL_ALLOWED = (".env", ".env.*")
SENSITIVE_EXAMPLE_EXEMPT = (".env.example", ".env.sample", ".env.template")
SENSITIVE_DICT_PATTERNS = (
    "*.key", "*.pem", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "*.token", "credentials*.json", "service-account*.json",
    "id_rsa", "id_ed25519", "id_ecdsa", "*.secret", "*.secret.*",
    "web_auth.json", "telegram*.json", ".netrc",
)
SENSITIVE_DIR_SEGMENTS = ("secrets",)


def _sensitive_cfg(cfg=None) -> tuple[tuple[str, ...], set[str], tuple[str, ...]]:
    """(local_allowed_patterns, example_exempt_lower, all_dict_patterns) with additive config."""
    local = list(SENSITIVE_LOCAL_ALLOWED)
    exempt = {x.casefold() for x in SENSITIVE_EXAMPLE_EXEMPT}
    extra: list[str] = []
    if cfg is not None:
        cl = cfg.get("sensitive", "allowed_local_patterns", None)
        if isinstance(cl, list):
            for p in cl:
                if isinstance(p, str) and p.strip() and p.strip() not in local:
                    local.append(p.strip())
        ce = cfg.get("sensitive", "example_exemptions", None)
        if isinstance(ce, list):
            for p in ce:
                if isinstance(p, str) and p.strip():
                    exempt.add(p.strip().casefold())
        cx = cfg.get("sensitive", "extra_patterns", None)
        if isinstance(cx, list):
            extra = [p.strip() for p in cx if isinstance(p, str) and p.strip()]
    # Additive only: base SENSITIVE_DICT_PATTERNS can never be disabled by config.
    return tuple(local), exempt, SENSITIVE_DICT_PATTERNS + tuple(extra)


def sensitive_match(rel: str, cfg=None) -> str | None:
    """Return the reason string if repo-relative path `rel` matches a sensitive pattern, else None.

    Example templates (`.env.example`, `.env.sample`, `.env.template` and any configured
    `sensitive.example_exemptions`) are always exempt so normal project templates never false-positive.
    """
    norm = rel.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.lstrip("/")
    if not norm:
        return None
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return None
    base = parts[-1]
    base_cf = base.casefold()
    local_pats, exempt, dict_pats = _sensitive_cfg(cfg)
    if base_cf in exempt:
        return None
    for seg in parts[:-1]:
        if seg.casefold() in SENSITIVE_DIR_SEGMENTS:
            return f"inside `{seg}/`"
    for pat in local_pats:
        if fnmatch.fnmatch(base_cf, pat.casefold()):
            return f"matches `{pat}`"
    for pat in dict_pats:
        if fnmatch.fnmatch(base_cf, pat.casefold()):
            return f"matches `{pat}`"
    return None
# ---------------------------------------------------------------- project seed
#
# The cold-start foundation. A genome scaffold answers "what did this project decide
# and what happened"; the seed answers the four questions an arriving agent needs
# BEFORE it can act: what outcome the user wants, how the system is shaped, what
# capabilities and tools exist, and where work resumes. Measured on the managed
# estate (2026-11-10, 64 portfolio projects): every repo had core+records and 63 had
# agents, but ZERO declared a canonical intent or architecture document as required,
# and only one declared an executable `[app]` phase. The records skeleton was
# universal and the project contract was absent.
#
# Two axes, deliberately separate. `[genome] modules` answers which genome
# capabilities are enabled. `[project] surfaces` answers which observable behaviour
# boundaries the project owes evidence for. Combining them into one taxonomy is what
# produced the gap: a Rust CLI and a knowledge base both got `core+records` and
# nothing asked either what it must prove.

# The documents every persistent project carries, whatever its surface. The agent
# contract and the reader surface already exist as roles; these three are the
# project-specific foundation, and each names the question it answers.
SEED_CORE_DOCS = ("docs/INTENT.md", "docs/ARCHITECTURE.md", "docs/RUNBOOK.md")

# The seed lifecycle. `scaffolded` means the files exist with their placeholders;
# `seeded` means a human or agent replaced the placeholders with project-specific
# content and ran `genome seed --reviewed`. A repo that declares no `[project]` is
# legacy and no seed check asks anything of it.
SEED_STATES = ("scaffolded", "seeded")
SEED_MARK = "<!-- seed:unfilled -->"

# A surface is an observable behaviour boundary. `docs` lists what it requires beyond
# SEED_CORE_DOCS; `sections` are the headings its architecture must carry; `probe` is
# the real-surface check that proves the boundary, and `none` means the surface
# deliberately has no executable probe (a knowledge base has no build).
SURFACES: dict[str, dict] = {
    "library": {"docs": (), "sections": ("Public API",),
                "probe": "The installed artifact is imported and called from a clean environment"},
    "cli": {"docs": (), "sections": ("Command surface",),
            "probe": "The built binary runs `--help` and `--version`, and exits non-zero with a message on bad input"},
    "service": {"docs": (), "sections": ("Request lifecycle",),
                "probe": "A health/readiness endpoint and one dependency-failure path are exercised"},
    "web": {"docs": (), "sections": ("Browser surface",),
            "probe": "One end-to-end browser pass over the critical path, plus an accessibility check"},
    "agent": {"docs": (), "sections": ("Trigger and output contract",),
              "probe": "A trigger and non-trigger evaluation, plus one adversarial case, run against the skill"},
    "data": {"docs": (), "sections": ("Provenance and leakage boundary",),
             "probe": "A pinned-input rerun reproduces the artifact within its declared tolerance"},
    "ops": {"docs": (), "sections": ("Deployment and rollback",),
            "probe": "A configuration validation and one rollback path are exercised"},
    "knowledge": {"docs": (), "sections": ("Authority and citation",),
                  "probe": "none"},
}

# Intent and architecture required sections. The registry owns them, not `[docs]
# sections`, so one question has one owner and a legacy repo never inherits them.
SEED_SECTIONS = {
    "docs/INTENT.md": ("Outcome", "Non-goals", "Acceptance claims", "Decision boundaries"),
    "docs/ARCHITECTURE.md": ("Components", "Invariants", "Failure domains", "Verification map"),
    # The runbook the scaffold already writes answers the same question with a table
    # (`| task | command | traps |`) rather than the headings a fresh seed doc would
    # carry, so its required sections are satisfied by either shape. Naming the table
    # columns here instead of headings is what keeps the check honest about the
    # document the tool already produces.
    "docs/RUNBOOK.md": ("Commands", "Environment traps"),
}

# every key genome reads: an unknown key is a typo that would silently switch a check off (E017)
CONFIG_KEYS = {
    "genome": {"modules", "schema_version"},
    "card": {"intent", "architecture", "operate", "decisions", "status", "offer", "purpose", "privacy", "components", "status_into"},
    "federation": {"repos", "cache", "status_into", "exclude", "parent", "allow_external_refs", "repo_id"},
    # `workspace` marks a genome.toml that is a federation/workspace ROOT, not a
    # repo: `boundary_only = true` keeps the upward `find_cfg` walk from binding a
    # child directory to it (OD-6 — a workspace config must never hijack a repo
    # that simply lives underneath it).
    "workspace": {"boundary_only"},
    "relations": {"external_ns", "external"},
    "index": {"embed"},
    "drift": {"mode", "paths", "warn_until"},
    "core": {"append_window", "archive_form", "ask_days", "ask_globs", "ask_index", "budgets", "checklist",
             "context_bytes", "context_for", "dated_pattern",
             "emitters", "evidence_roots", "gate", "ledger_tocs", "living_plans", "never_commit", "pointer_ignore", "resume", "resume_heading",
             "resume_lines", "toc_lines", "transients_mode", "vendored_cli_patch", "wake_bytes", "wake_lines", "worklog_form",
             "worklog_index", "worklog_width", "wake_card"},
    "agents": {"claim_ttl_minutes"},
    "records": {"archive", "mode", "prefix", "recon_hours", "width", "zones", "required", "governed_by"},
    "research": {"classes", "figure_pattern", "hyp_prefix", "hyp_statuses", "surfaces", "quarantine_surfaces",
                 "artefact_globs"},
    "ops": {"bulk_allow", "bulk_globs", "code_globs", "code_roots", "jobs", "link_prefixes", "link_surfaces",
            "max_bytes", "owner_exempt", "owner_globs", "py_paths", "secrets", "root_files", "dir_suffixes",
            "dir_requires", "dir_globs", "stale_terms", "stale_exempt", "external_ok",
            "dir_name_patterns", "dir_name_exempt", "dir_roles", "max_flat_files", "forbid_db_tracked",
            "doc_dup_threshold", "coverage_surfaces", "coverage_units", "doc_claims",
            "library_pages", "gates_present", "coverage_exempt", "coverage_label",
            "alternation_rd_quota", "alternation_max_rd_streak", "alternation_cycles",
            "alternation_settlement", "currency_terms", "currency_scope", "currency_exempt",
            "frozen_globs", "ci_trigger_exempt", "agent_residue_exempt"},
    # `app` is the language-agnostic application/system-integrity declaration. A repo
    # writes what its toolchain IS (python, cargo, npm...) and genome runs the check
    # that toolchain defines, instead of the operator hand-writing one shell string
    # that no other command can inspect. Every key is optional: an undeclared toolchain
    # is simply not checked, and the fingerprint is reported as info, never as an error.
    "app": {"toolchain", "build", "test", "typecheck", "lint", "fmt", "doc", "install_script", "install_probe",
            "entry", "requires", "provides", "manifest", "readme", "agents", "architecture"},
    # `project` is the project's own contract: which observable surfaces it has, where
    # the seed stands, and any custom surface it declares. `surfaces` is the only key a
    # `genome init --surface` scaffolds writes; `state` moves by `genome seed
    # --reviewed`; a `custom.<name>` table extends the registry without forking the CLI.
    "project": {"surfaces", "state", "custom"},
    "docs": {"required", "sections", "max_lines", "min_lines", "require_toc"},
    "outline": {"zones", "gate"},
    "code_budgets": {"enabled", "max_lines", "max_chars", "extensions", "exclude", "mode", "by_ext"},
    "sensitive": {"allowed_local_patterns", "example_exemptions", "extra_patterns"},
    # schema_version=3 opt-in modules (src/18f_v3.py): `dir` is the record root
    # (comma-separated for several), `scan` extra dirs joined to the id universe.
    "objective": {"dir", "scan"},
    "dept": {"dir", "scan"},
    # Wave-3 runtime surfaces (src/16g_guard.py, src/16h_daemon.py, src/16i_graphify.py).
    # `guard.mode` warn|enforce; `daemon.*` serve/watch tuning; `graph.enabled`
    # lets the git hooks also refresh the Graphify cache.
    "guard": {"mode", "residue_dir"},
    "daemon": {"port", "bind", "token_file", "watch_interval", "inotify"},
    "graph": {"enabled"},
    # Wave-5 Contract A: `[layout]` is presence-gated (the section IS the
    # enablement; `enabled = false` declares it silently). `allow` is the
    # machine-managed allow-list written only by `genome layout allow`.
    "layout": {"enabled", "mode", "kind", "allowed_top_dirs", "allowed_top_files",
               "allowed_nested_globs", "canonical_homes", "max_children_per_dir",
               "ignore_globs", "allow"},
    # `[extensions]` is the opt-in seam for repo-local checks the kernel does not
    # own (src/16j_extensions.py). Presence alone never executes anything: a
    # declared module runs only under GENOME_ALLOW_EXTENSIONS=1, inside the repo
    # root, with a read-only context — see references/core.md § extensions.
    "extensions": {"lint_module", "wake_module"},
    # Kernel v2 opt-in tables (SA4 §3.1): presence-gated exactly like [layout] —
    # the section IS the enablement (`enabled = false` declares silently), no
    # profile lists them, and `schema_version` stays 2. Per-key value validation
    # lives in each module's own _cfg(); E017 rejects unknown keys here.
    "contract": {"enabled", "mode", "protected", "protected_max", "ack_trailer",
                 "ack_ttl_hours", "amend_token_ttl_minutes", "reviewers"},
    "structure": {"enabled", "kind", "manifest", "sync", "allow", "ephemeral_denylist"},
    "admit": {"enabled", "ledger", "receipts", "default_ttl_days", "active_warn",
              "expiry_warn_days", "receipts_ttl_days", "tiers"},
    "memory": {"enabled", "bank", "wake_budget_bytes", "timeout_seconds",
               "close_emit", "binary"},
    "domains": {"packs", "extra_dirs"},
}
STALE_DOCS = ("*.md", "*.yaml", "*.yml", "*.toml", "*.txt", "*.rst")  # stale paths matter where people read
# The root files an ordinary software repo carries, and that no role points at.
# Each is an ecosystem convention, not a genome role: a repo that keeps one
# keeps it for the same reason every other repo does.
CONVENTIONAL_ROOT_DOCS = {
    "AGENTS.md", "CLAUDE.md", "README.md", "TODO.md",
    "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md", "CODE_OF_CONDUCT.md",
    "GOVERNANCE.md", "MAINTAINERS.md", "SUPPORT.md", "AUTHORS.md",
    "NOTICE.md", "SKILL.md",
}
SEVERITIES = ("Critical", "High", "Medium", "Low")
SEVERITY = {"E": "error", "W": "warning", "I": "info"}  # only `E` fails a build; see cmd_lint
STOP = set("the and for what where which how does did are was were this that with from into when who why "
           "should can its it's our your about have has not any all in is it of on or to we an as at by do if "
           "me my no so up us be he".split())


def jprint(obj) -> None:
    """The `--json` output form: one compact JSON document on stdout, for agents that pipe."""
    print(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%dT%H:%M")


def today() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d")


DIE_PREFIX = ""  # context for an error raised deep in a loop (e.g. "batch line 3: ")

JSON_ON = False  # set by `main()` once it knows `--json` was passed; `die()` reads it


def json_mode(on: bool) -> None:
    """Remember the mode for the rest of this process."""
    global JSON_ON
    JSON_ON = bool(on)



def die(msg: str, code: int = 1):
    """Fail. Under `--json` the failure is a JSON document on STDOUT, not prose on stderr.

    A caller doing `genome lint --json | jq .errors` got nothing but a broken pipe when
    the command died: `die()` wrote text to stderr, which `jq` does not read, so the
    pipeline looked like an empty result rather than a failure. Measured 2026-12-02
    over every command in JSON_CMDS on a fresh repo: 7 of 13 emitted no stdout on error.
    The envelope keeps the exit code, so a shell still sees the failure — only the
    channel changes, and only when the caller asked for one document.
    """
    if JSON_ON:
        print(json.dumps({"error": f"{DIE_PREFIX}{msg}", "exit_code": code}, sort_keys=True))
    else:
        print(f"genome: {DIE_PREFIX}{msg}", file=sys.stderr)
    raise SystemExit(code)


def slugify(s: str, n: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:n]


def sh(root: Path, *cmd: str, timeout: int = 30) -> str:
    try:
        return subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def sh_checked(root: Path, *cmd: str, timeout: int = 30) -> tuple[int, str, str]:
    """`sh` for a command whose failure is itself the fact the caller must report.

    `sh` swallows a non-zero exit and returns stdout, which is right for a
    command whose failure means "nothing to report". It is wrong for git
    inside a broken checkout: measured 2026-12-02, `genome wake` printed
    `(0 dirty)` while `git status` exited 128 because `.git/config` carried a
    stale `core.worktree`. A caller that cannot tell an empty result from an
    error prints a clean lie, so the return code and stderr travel with it.
    """
    try:
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not found"
    except subprocess.TimeoutExpired:
        return 124, "", f"{cmd[0]}: timed out after {timeout}s"


def atomic_write(p: Path, text: str) -> None:
    """Write via a temp file + rename: a crash leaves the old file or the new one, never half of one.

    The temp name carries the pid and a per-process counter, because a name derived only from the
    filename collides the moment two processes write the same name: one `federate` merging two genomes
    that each hold `map/engrams/EN-0001-….md`, or a manual write racing the sync timer. Both would open
    the same `.genome-tmp` path and one would truncate the other mid-write, which is not hypothetical -
    it broke roughly one run in three. The pid alone is not enough, hence the counter for a second
    write inside one process, and a failed or interrupted write unlinks its temp so nothing is left
    for the next run to trip over."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.genome-tmp.{os.getpid()}.{next(_TMP_SEQ)}")
    try:
        with open(tmp, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp)
        raise


def read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


