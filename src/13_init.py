# ---------------------------------------------------------------- init

def scaffold_roles(cfg: Cfg) -> list[str]:
    """Create each enabled role that is missing, at its mapped path. Never touches an existing file,
    a native:/overlay: role, or a role the repo's own tooling generates."""
    tpl = {"register": REGISTER_TPL, "entry": ENTRY_TPL, "state": STATE_TPL, "runbook": RUNBOOK_TPL,
           "ledger": CLOSED_TPL, "asks": ASKS_TPL, "records_index": RECORDS_TPL, "hypotheses": HYP_TPL,
           "quarantine": QUAR_TPL, "prereg": PREREG_TPL, "ownership_map": MAP_TPL, "feed": FEED_TPL,
           "transients": TRANSIENTS_HEADER}
    dirs = ("plans", "audits", "decisions", "regressions", "workflows", "archive")
    made = []
    for m in sorted(cfg.modules):
        for role in MODULE_ROLES[m]:
            if cfg.form(role)[0] != "file" or cfg.path(role).exists():
                continue
            p = cfg.path(role)
            if role == "worklog":
                if worklog_numbered(cfg):
                    p.mkdir(parents=True)
                else:
                    atomic_write(p, WORKLOG_TPL)
            elif role == "evidence":
                atomic_write(p / "README.md", EVIDENCE_TPL)
            elif role in dirs:
                p.mkdir(parents=True)
                if not any(p.iterdir()):  # git drops empty dirs: a fresh worktree then reports the role missing
                    (p / ".gitkeep").touch()
                if role == "archive" and cfg.get("core", "archive_form", "flat") == "flat":
                    atomic_write(p / "INDEX.md", "| date | original | reason |\n|---|---|---|\n")
            elif role in tpl:
                atomic_write(p, tpl[role])
            else:
                continue
            made.append(cfg.paths[role])
    return made


_SENSITIVE_GI_BEGIN = "# genome sensitive & local secrets (begin)"
_SENSITIVE_GI_END = "# genome sensitive & local secrets (end)"


def _sensitive_gitignore_block() -> list[str]:
    """Canonical managed .gitignore block matching SENSITIVE_* constants."""
    lines = [_SENSITIVE_GI_BEGIN]
    for pat in SENSITIVE_LOCAL_ALLOWED:
        lines.append(pat)
    for pat in SENSITIVE_EXAMPLE_EXEMPT:
        lines.append(f"!{pat}")
    for pat in SENSITIVE_DICT_PATTERNS:
        lines.append(pat)
    for seg in SENSITIVE_DIR_SEGMENTS:
        lines.append(f"{seg}/")
    lines.append(_SENSITIVE_GI_END)
    return lines


def ignore_runtime(root: Path) -> list[str]:
    """Locks, temp files, recon tokens, read marks, and sensitive patterns are never committed."""
    gi = root / ".gitignore"
    text = read(gi)
    have = text.splitlines()
    changes: list[str] = []
    want = [g for g in ("*.genome-lock", "*.genome-tmp", ".genome/") if g not in have]
    if want:
        text = text + ("\n" if text and not text.endswith("\n") else "")
        text += "\n# genome runtime state (locks, temp files, recon tokens, read marks)\n" + "\n".join(want) + "\n"
        changes.append(f".gitignore (+{', '.join(want)})")
    block_text = "\n".join(_sensitive_gitignore_block()) + "\n"
    if _SENSITIVE_GI_BEGIN in text and _SENSITIVE_GI_END in text:
        pat = re.compile(re.escape(_SENSITIVE_GI_BEGIN) + r".*?" + re.escape(_SENSITIVE_GI_END) + r"\n?", re.S)
        new_text = pat.sub(block_text, text, count=1)
        if new_text != text:
            text = new_text
            changes.append(".gitignore (updated sensitive block)")
    else:
        text = text + ("\n" if text and not text.endswith("\n") else "")
        text += "\n" + block_text
        changes.append(".gitignore (+sensitive block)")
    if changes:
        gi.write_text(text)
    return changes


# The five kernel-v2 opt-in tables `genome init --v2` scaffolds (SA4 §3.1).
# Presence IS the enablement — a section opts the repo in without a modules-list
# edit, `enabled = false` declares it silently, and no profile ever lists them.
# Defaults are the safe end of each table: contract warns rather than enforces,
# structure only reports, admit uses its spec defaults, memory stays OFF (its own
# spec default), and domains carries no `enabled` key at all.
V2_SECTION_TOML = {
    "contract": '''[contract]
enabled = true
mode = "warn"                # warn | enforce | ci — warn prints advisories, enforce gates close
# protected = []            # <= protected_max entries: "path", "glob:pat", "role:<name>", "fm:covers"
# protected_max = 15
# ack_trailer = "Contract-Ack:"
# ack_ttl_hours = 72
# amend_token_ttl_minutes = 30
# reviewers = []            # humans allowed to `contract amend --approve`
''',
    "structure": '''[structure]
enabled = true
# kind = "auto"             # auto | rust | python | ts | lean | empirical | corpus | kb | mixed
# manifest = ""            # comma-separated manifest path overrides per kind
sync = "report"             # report | apply — apply writes ONLY the [structure] allow list
# allow = []               # paths `structure sync --apply` may declare
# ephemeral_denylist = []  # path globs never counted as structure
''',
    "admit": '''[admit]
enabled = true
# ledger = "docs/kb/ADMITTED.jsonl"   # the append-only expiring ledger
# receipts = "docs/kb/RECEIPTS.jsonl" # hash-chained machine receipts
# default_ttl_days = 90
# active_warn = 10          # warn when this many admissions are active
# expiry_warn_days = 14     # warn this many days before expiry
# receipts_ttl_days = 7     # receipts older than this prune from `receipts list`
# tiers = "receipt"         # receipt | off — evidence-tier enforcement for new admissions
''',
    "memory": '''[memory]
enabled = false            # opt-in: the wake/close adapter stays off until declared on
# bank = ""                # empty -> the repo_id-derived bank name
# wake_budget_bytes = 4096 # clamp 512-16384 — the grounding block `wake` may spend
# timeout_seconds = 5      # clamp 1-30 — the memory-wire call budget
# close_emit = true        # emit the memory block at close
# binary = ""              # empty -> MEMORY_WIRE_BIN -> `memory-wire` on PATH
''',
    "domains": '''[domains]
# packs = []               # built-in pack names or repo-local pack dirs
# extra_dirs = []          # e.g. "genome/domains" — *.toml packs, loaded, never executed
''',
}


def ensure_v2_sections(root: Path) -> list[str]:
    """`genome init --v2`: append the five kernel-v2 opt-in tables to genome.toml.

    Presence IS the enablement, so each missing section is appended verbatim;
    a section already declared is left byte-for-byte alone — init never
    overwrites a hand-tuned table.
    """
    p = root / "genome.toml"
    text = read(p)
    made = []
    for sec, body in V2_SECTION_TOML.items():
        if re.search(rf"(?m)^\s*\[{re.escape(sec)}\]", text):
            continue
        text = text.rstrip("\n") + "\n\n" + body
        made.append(f"genome.toml (+[{sec}])")
    if made:
        p.write_text(text)
    return made


def wt_hooks(root: Path) -> list[str]:
    """When worktrunk is installed, wire its lifecycle to genome: wake on worktree start, lint
    before a merge. No wt, or hooks already present → nothing written; a later init offers again."""
    if shutil.which("wt") is None or (root / ".config" / "wt.toml").exists():
        return []
    p = root / ".config" / "wt.toml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# worktrunk hooks — genome joins the wt lifecycle (project commands need first-run approval)\n"
                 "[pre-start]\ngenome = \"genome wake\"\n\n[pre-merge]\ngenome = \"genome lint\"\n")
    return [".config/wt.toml"]


def agents_note(root: Path) -> str | None:
    """AGENTS.md is the hand-written contract — init keeps an existing one, never rewrites it. When
    that file predates the agents module, the worktrunk loop never landed in it and nothing else in
    the repo carries the protocol; say so instead of writing into the file."""
    if shutil.which("wt") is None and not (root / ".config" / "wt.toml").exists():
        return None  # no worktree loop on this machine and none was ever wired: nothing to adopt
    p = root / "AGENTS.md"
    if p.exists() and "Parallel agents — worktrees" not in p.read_text():
        return ("note: AGENTS.md predates the worktrunk loop — add the 'Parallel agents — worktrees' "
                "section (export GENOME_AGENT_ID, wt switch -c, genome wake/claim/done, wt merge main; "
                "boards, feed and claims live in the main worktree)")
    return None


def check_surfaces(root: Path, surfaces: list[str]) -> None:
    """Refuse a surface name the registry cannot satisfy.

    Both init branches run this, because an unknown name is a contract no check can
    read: `genome init --surface brain-implant` on a repo that never declared it would
    write a declaration that satisfies nothing and reports as satisfied — the silent
    gap the seed module exists to close. The adoption branch returns early, so the
    check cannot live only in the fresh-init path.
    """
    unknown = [s for s in surfaces if s not in SURFACES and s not in _declared_custom(root)]
    if unknown:
        die(f"unknown surface(s): {', '.join(unknown)} — built-ins are "
            f"{', '.join(SURFACES)}, or declare `[project] custom.<name>` in genome.toml first", ERR)


def _declared_custom(root: Path) -> set[str]:
    if not (root / "genome.toml").exists():
        return set()
    try:
        return set(tomllib.loads(read(root / "genome.toml")).get("project", {}).get("custom", {}))
    except tomllib.TOMLDecodeError:
        return set()


def cmd_init(args) -> None:
    root = Path.cwd().resolve()
    chain = bp_chain([s for a in args.blueprint or [] for s in a.split(",") if s], root)
    if chain and (probs := bp_problems(chain)):
        die("blueprint declaration:\n  " + "\n  ".join(probs))
    surfaces = [s for a in (args.surface or []) for s in a.split(",") if s]
    check_surfaces(root, surfaces)
    if (root / "genome.toml").exists() and not args.force:  # adoption: the map is hand-written, fill its gaps
        cfg = find_cfg(root)
        if cfg.root != root:
            die(f"run init at the project root ({cfg.root})")
        if chain:
            bp_preflight(cfg, chain)
        made = scaffold_roles(cfg) + ignore_runtime(root)
        if getattr(args, "v2", False):
            made += ensure_v2_sections(root)
        if "outline" in cfg.modules:
            om = root / "docs" / "OUTLINE.md"
            if not om.exists():
                om.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(om, OUTLINE_TPL)
                made.append("docs/OUTLINE.md")
            made += emit_outline(cfg)
        if "agents" in cfg.modules:
            made += wt_hooks(root)
            note = agents_note(root)
        if chain:
            made += bp_apply(root, chain)
        print(f"genome init: genome.toml {'amended (+v2 sections)' if getattr(args, 'v2', False) else 'kept'}; "
              f"{len(made)} change(s): missing roles at their mapped paths, runtime ignores")
        for m in made:
            print(f"  + {m}")
        if "agents" in cfg.modules and note:
            print(note)
        print("next: `genome lint --advisory`, then triage (references/adoption.md)")
        return
    mods = PROFILES[args.profile] if args.profile else ["core", *[m for m in (args.modules or "").split(",") if m]]
    surfaces = [s for a in (args.surface or []) for s in a.split(",") if s]
    check_surfaces(root, surfaces)
    mods = [m for m in MODULES if m in set(mods) | set(bp_modules(chain)) | {"core"}]
    made, kept = [], []

    def write(rel: str, body: str) -> None:
        p = root / rel
        if p.exists():
            kept.append(rel)
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
        made.append(rel)

    gate = next((g for f, g in (("Cargo.toml", "cargo test --locked"), ("pyproject.toml", "pytest -q"),
                                ("package.json", "npm test"), ("go.mod", "go test ./...")) if (root / f).is_file()), "")
    proj = ("\n" + project_toml(surfaces)) if surfaces else ""
    write("genome.toml", genome_toml(mods, gate) + (f'\n[card]\nprivacy = "{bp_privacy(chain)}"\n' if bp_privacy(chain) else "") + proj)
    write("AGENTS.md", agents_tpl(mods, gate))
    # The readme role is mapped in every config genome.toml emits, but until 2026-11-03 no
    # scaffold wrote it. Measured: `genome init` produced a tree whose genome.toml said
    # `readme = "README.md"`, no README existed, and the first thing an operator did — add
    # `[docs] required = ["README.md"]`, which the integrity module invites — was fail with
    # E653 on a file the tool itself was supposed to create. A role that is declared and not
    # filled is worse than one that is filled, so the scaffold now writes it. The stub is
    # honest about being a stub, so W651 does not call it thin-and-toc-less on a repo with
    # a README that is already long. `write` keeps an existing one, so this only ever adds.
    # A module-scaffolded docs page IS linked, but only when its module wrote it: a
    # README pointing at docs/OUTLINE.md on a `core`-only repo is a pointer at a file
    # that does not exist, which is the same defect as a role nobody fills. Outward pages
    # are the ones W009 watches, so this is the set that decides.
    #
    # EVERY PAGE THE SCAFFOLD CREATES MUST BE LINKED FROM HERE. Measured 2026-11-05:
    # the README linked only docs/handoff/README.md, while init also creates
    # docs/RUNBOOK.md (every profile) and docs/INDEX.md (the ops module). The docs
    # gate's D003 calls a docs page "orphan" when no README and no doc page links it,
    # so the scaffold init produced FAILED THE KERNEL'S OWN DOCS GATE on every
    # profile: 1 hard failure for software and team, 2 for research. The gate was
    # not run on the scaffold, so the defect sat there. A README that names the
    # files it created is the docs index; a README that names one of them is a
    # pointer with orphans.
    readme = README_TPL.replace("{{NAME}}", root.name)
    if "core" in mods:  # the core profile always creates the runbook
        readme += "\n- [docs/RUNBOOK.md](docs/RUNBOOK.md) — the exact commands and the environment traps\n"
    if "ops" in mods:
        readme += "\n- [docs/INDEX.md](docs/INDEX.md) — the map of this knowledge base\n"
    if "outline" in mods:
        readme += "\n- [docs/OUTLINE.md](docs/OUTLINE.md) — the architecture and the reading order\n"
    write("README.md", readme)
    files = {
        "core": [("TODO.md", REGISTER_TPL), ("docs/handoff/README.md", ENTRY_TPL),
                 ("docs/handoff/STATE.md", STATE_TPL), ("docs/RUNBOOK.md", RUNBOOK_TPL),
                 ("docs/kb/CLOSED.md", CLOSED_TPL), ("docs/kb/WORKLOG.md", WORKLOG_TPL),
                 ("docs/kb/ASKS.md", ASKS_TPL), ("docs/kb/TRANSIENTS.md", TRANSIENTS_HEADER), ("docs/archive/INDEX.md", "| date | original | reason |\n|---|---|---|\n")],
        "records": [("docs/RECORDS.md", RECORDS_TPL)],
        "research": [("docs/kb/HYPOTHESES.md", HYP_TPL), ("docs/kb/QUARANTINE.md", QUAR_TPL),
                     ("docs/kb/PREREG.md", PREREG_TPL), ("evidence/README.md", EVIDENCE_TPL)],
        "ops": [("docs/INDEX.md", MAP_TPL)],
        # The outline module's hand-written half. The zone above holds derived facts and
        # points here; a KB that ships the zone without this file asserts a document that
        # does not exist, which `genome lint` E001 fails. Neither half is optional.
        "outline": [("docs/OUTLINE.md", OUTLINE_TPL)],
        "agents": [("docs/kb/feed.md", FEED_TPL)],
    }
    dirs = {"core": ["docs/plans", "docs/audit"], "records": ["docs/decisions", "docs/regressions"],
            "agents": ["docs/kb/workflows"]}
    for m in mods:
        for rel, body in files.get(m, []):
            write(rel, body)
        for d in dirs.get(m, []):
            p = root / d
            p.mkdir(parents=True, exist_ok=True)
            if not any(p.iterdir()):  # git drops empty dirs: a fresh worktree then reports the role missing
                (p / ".gitkeep").touch()
    made += ignore_runtime(root)
    if "agents" in mods:
        made += wt_hooks(root)
    if "records" in mods:
        cfg = find_cfg(root)
        emit_records(cfg)
    # The outline zone is derived from the tree, so a fresh scaffold that does not run it
    # ships a stale zone: `genome lint` then fails E104 on the repo the tool itself just
    # made. emit_outline is cheap and idempotent, so init runs it rather than telling the
    # operator to.
    if "outline" in mods:
        made += emit_outline(find_cfg(root))
    if chain:
        bp_preflight(find_cfg(root), chain)
        made += bp_apply(root, chain)
    if getattr(args, "v2", False):
        made += ensure_v2_sections(root)
    print(f"genome init [{', '.join(mods)}]: created {len(made)}, kept {len(kept)} existing")
    for m in made:
        print(f"  + {m}")
    for k in kept:
        print(f"  = {k} (kept)")
    if "agents" in mods and (note := agents_note(root)):
        print(note)
    if surfaces:
        print(f"next: `genome seed` scaffolds the project contract for [{', '.join(surfaces)}]; "
              f"replace every `<!-- seed:unfilled -->` statement, then `genome seed --reviewed`")
    elif chain and chain[-1][2]:
        print("next: `genome wake`; the loop is in docs/playbooks/" + chain[-1][0] + ".md")
    else:
        print("next: fill AGENTS.md (what this is, the routing table), then `genome lint`")


def cmd_modules(args) -> None:
    cfg = find_cfg()
    src = "kb.toml (legacy; `genome` reads it unchanged)" if cfg.legacy else "genome.toml"
    print(f"config: {src}")
    for m in MODULES:
        on = m in cfg.modules
        print(f"  [{'x' if on else ' '}] {m:9} {MODULE_HELP[m]}")


MODULE_HELP = {
    "core": "roles, lint, doctor, wake, ask, close, archive, plan/audit, log, status, q (operator asks)",
    "records": "rec recon|new|amend|supersede|merge|retire|list|show|emit (AD/RG lifecycle, ID map)",
    "research": "figure, quarantine, hyp add|verdict|list, prereg freeze|check (evidence discipline)",
    "ops": "secrets + lint gates: ownership map, links, unreachable code, tracked bulk, running-job guard",
    "agents": "wf new|add|list, claim, done, claim-register, post, feed (parallel agents)",
    "outline": "outline | outline-check (the stack zone in AGENTS.md, derived from the tree)",
    "integrity": "app build/test/lint by toolchain, [docs] required docs and sections, ops.dir_globs",
    "objective": "schema_version=3: OB-* objective records, SMART/first-principles/inversion lint (OB001-OB009)",
    "dept": "schema_version=3: PR-* department-process records and bindings lint (PR001-PR007)",
    "guard": "guard --json PreToolUse decisions + guard install host adapters (opt-in runtime)",
    "daemon": "mcp | serve | hooks install — JSON-RPC stdio, loopback HTTP, git-hook index refresh",
    "layout": "layout allow|list|check — [layout] topology guardrails, E031-E035/W031 (presence opt-in)",
    "learn": "skill-link + learn-queue — [skills] skill-debt gate and staged proposals, W032/E036 (presence opt-in)",
    "contract": "contract status|propose|amend|paths|install-hook — [contract] protected surface (presence opt-in)",
    "structure": "structure check|map|sync — [structure] manifest-derived architecture graph (presence opt-in)",
    "admit": "admit add|list|resolve|migrate-v1 — [admit] expiring ADMITTED ledger + receipts + trust (presence opt-in)",
    "memory": "memory status|bank|grounding — [memory] episodic adapter (presence opt-in, off by default)",
    "domains": "domains list|show|detect|apply|validate — [domains] declarative packs (presence opt-in)",
}


