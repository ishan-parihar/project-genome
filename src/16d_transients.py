# ---------------------------------------------------------------- transients register

# A dated plan or audit is TRANSIENT: it exists to answer one question and then its durable
# knowledge belongs in the core documents. Nothing used to track that, so a dated file was
# either silently kept forever or silently deleted, and no reader could tell which happened
# or where its findings went.
#
# The register is the lifecycle record. One row per dated file, with the state it is in and
# — for anything that reached a terminal state — where its durable knowledge landed. The
# terminal states are deliberately gated: `archived` is unreachable without either a
# `consolidation_target` (a path the knowledge moved to) or an explicit `nothing-durable`
# evidence cell. That is the forcing function that keeps "implemented" from quietly meaning
# "forgot to write it down" — the same shape as the E004 tombstone rule, one level up.
#
# The register is a MARKDOWN TABLE, not JSON, for the same reason the register and worklog
# are: it is read by agents and reviewed by people, and a table diffs legibly in the commit
# that changes it. The lint gate parses it; `tadopt` writes it.

TRANSIENT_STATUSES = ("open", "consolidating", "archived", "nothing-durable")

# The header the register is created with. `genome init` writes it when the core module is
# scaffolded, so a fresh repo has somewhere to adopt into rather than a missing file.
TRANSIENTS_HEADER = (
    "# Transients — the lifecycle register for dated plans and audits\n"
    "\n"
    "One row per dated file under `docs/plans/` and `docs/audit/`. A row is added by\n"
    "`genome tadopt <path>`, never by hand — the gate reads this table, so a row that\n"
    "drifts from it is a row that lies.\n"
    "\n"
    "| path | status | consolidation_target | evidence | adopted |\n"
    "|---|---|---|---|---|\n"
)

_TRANSIENT_ROW = re.compile(r"^\|\s*`?([^`|\s]+)`?\s*\|\s*([a-z-]+)\s*\|([^|]*)\|([^|]*)\|([^|]*)\|")


def transients_path(cfg) -> Path:
    return cfg.root / cfg.paths.get("transients", "docs/kb/TRANSIENTS.md")


def load_transients(cfg) -> list[dict]:
    """Every row of the register, in file order. A missing register is empty, not an error:
    a repo that has never adopted a dated file has nothing to record, and E020's job is to
    say so by naming the file, not by crashing on the absence of the table."""
    p = transients_path(cfg)
    if not p.is_file():
        return []
    rows = []
    for line in p.read_text(errors="replace").splitlines():
        m = _TRANSIENT_ROW.match(line.strip())
        if not m:
            continue
        path, status, target, evidence, adopted = (g.strip() for g in m.groups())
        if status in ("status", "---") or set(status) <= {"-"}:
            continue        # the header and separator rows
        if not path or path == "path":
            continue
        rows.append({"path": path, "status": status, "target": target,
                     "evidence": evidence, "adopted": adopted})
    return rows


def find_transient(rows: list[dict], rel: str) -> dict | None:
    """The row for one repo-relative path, matched exactly or by its basename.

    Exact first: two plans can share a basename across `docs/plans/` and `docs/audit/`,
    and matching on the basename alone would adopt the wrong one. The basename fallback
    exists because `tadopt` is often run from inside the directory it names, where the
    caller has a bare filename.
    """
    for r in rows:
        if r["path"] == rel:
            return r
    base = rel.rsplit("/", 1)[-1]
    hits = [r for r in rows if r["path"].rsplit("/", 1)[-1] == base]
    return hits[0] if len(hits) == 1 else None


def _write_transients(cfg, rows: list[dict]) -> Path:
    p = transients_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = [TRANSIENTS_HEADER.rstrip("\n"), ""]
    for r in rows:
        body.append(f"| `{r['path']}` | {r['status']} | {r['target'] or '—'} "
                    f"| {r['evidence'] or '—'} | {r['adopted'] or '—'} |")
    # `write_text` truncates in place: a concurrent `tadopt` that reads between the
    # truncate and the write sees a half-file, and a crash leaves a 0-byte table with
    # no error. `atomic_write` + `Guarded` is what the rest of the CLI already does.
    with Guarded(p):
        atomic_write(p, "\n".join(body) + "\n")
    return p


def _normalise_transient_path(cfg, arg: str) -> str:
    """A repo-relative path for the register, whatever form the caller passed.

    Absolute paths inside the repo are made relative, because the register is committed and
    an absolute path in it is wrong on every other machine. A path outside the repo is
    refused: the register describes THIS repo's dated files, and adopting a file from
    somewhere else would make the gate unable to ever check it.
    """
    raw = Path(arg).expanduser()
    if raw.is_absolute():
        try:
            return raw.resolve().relative_to(cfg.root.resolve()).as_posix()
        except ValueError:
            die(f"{arg} is outside this repo ({cfg.root}); the transients register only "
                f"records this repo's own dated files", ERR)
    rel = raw.as_posix()
    while rel.startswith("./"):
        rel = rel[2:]
    while rel.startswith("../"):
        die(f"{arg} resolves outside this repo; the transients register only records "
            f"this repo's own dated files", ERR)
        break
    return rel


def cmd_tadopt(args) -> None:
    """Adopt a dated plan or audit: give it a register row so the gate stops naming it."""
    cfg = find_cfg()
    rel = _normalise_transient_path(cfg, args.path)
    target = cfg.root / rel
    if not target.is_file():
        die(f"{rel} does not exist — the register records files that are here, and a row "
            f"for a missing file is a row nothing can check", ERR)
    rows = load_transients(cfg)
    existing = find_transient(rows, rel)
    status = args.status or "open"
    if status not in TRANSIENT_STATUSES:
        die(f"status must be {' | '.join(TRANSIENT_STATUSES)} (got {status})", ERR)
    # The terminal gate. `archived` claims the durable knowledge has somewhere to live, so
    # it demands either a target path or a plain statement that nothing was durable — the
    # second is a real answer for a scratch audit, and it is recorded as evidence rather
    # than left implicit.
    if status == "archived" and not (args.target or args.nothing_durable):
        die("status 'archived' needs --target <path> (where the durable knowledge landed) "
            "or --nothing-durable \"<why>\" — a terminal row with neither is a file "
            "deleted without saying what it knew", ERR)
    if args.target and args.nothing_durable:
        die("--target and --nothing-durable are two answers to one question; pass one", ERR)
    target_cell = args.target or ""
    evidence_cell = args.nothing_durable or args.evidence or ""
    adopted = today_iso()
    if existing:
        existing.update({"status": status, "target": target_cell,
                         "evidence": evidence_cell, "adopted": existing["adopted"] or adopted})
        verb = "updated"
    else:
        rows.append({"path": rel, "status": status, "target": target_cell,
                     "evidence": evidence_cell, "adopted": adopted})
        verb = "adopted"
    _write_transients(cfg, rows)
    print(f"{verb}: {rel} [{status}]"
          + (f" -> {target_cell}" if target_cell else "")
          + (f" ({evidence_cell})" if evidence_cell else ""))
    return 0


# `core.transients_mode = "warn"` demotes ONLY the unadopted-dated-file finding to
# W020 — the per-file triage noise a repo with a large backlog cannot clear at once
# (operant measured 173, 2026-12-26). Register defects stay E020 in both modes:
# warn covers the backlog, never a lie in the register itself.
TRANSIENTS_MODES = ("error", "warn")


def lint_transients(cfg) -> list[str]:
    """The E020 findings: a dated file with no row, a row with no file, a terminal row
    with no disposition.

    Returns lint lines rather than printing, because `lint_core` collects them and renders
    them through the normal per-code cap. `cmd_transients lint` wraps this, so the two
    cannot disagree — there is one implementation.
    """
    mode = cfg.get("core", "transients_mode", "error")
    out = []
    if mode not in TRANSIENTS_MODES:
        out.append(f"E017 genome.toml: [core] transients_mode = `{mode}` is not one of "
                   f"{', '.join(TRANSIENTS_MODES)} — a mistyped mode silently picks a severity")
    warn = mode == "warn"
    unadopted = "W020" if warn else "E020"
    rows = load_transients(cfg)
    seen = set()
    for r in rows:
        seen.add(r["path"])
        if not (cfg.root / r["path"]).is_file():
            out.append(f"E020 register names `{r['path']}`, which does not exist "
                       f"(stale row — `genome tadopt` re-adopts, or remove it)")
        if r["status"] not in TRANSIENT_STATUSES:
            out.append(f"E020 register `{r['path']}` has status `{r['status']}`, not one "
                       f"of {', '.join(TRANSIENT_STATUSES)}")
        if r["status"] == "archived" and not (r["target"] or r["evidence"]):
            out.append(f"E020 register `{r['path']}` is archived with no consolidation "
                       f"target and no evidence — a file deleted without saying what it knew")
    for rel in dated_transients(cfg):
        if rel not in seen:
            out.append(f"{unadopted} dated file `{rel}` has no transients row — "
                       f"`genome tadopt {rel}` to adopt it, or delete it")
    return out


def cmd_transients(args) -> None:
    """List the register, or lint it against the dated files on disk."""
    cfg = find_cfg()
    rows = load_transients(cfg)
    if args.transients_cmd == "list":
        j = getattr(args, "json", False)
        if not rows:
            if j:
                jprint({"adopted": [], "dated": len(dated_transients(cfg))})
            else:
                print("no transients adopted")
            return 0
        for r in rows:
            print(f"{r['status']:15} {r['path']}"
                  + (f" -> {r['target']}" if r["target"] else "")
                  + (f"  ({r['evidence']})" if r["evidence"] else ""))
        if j:
            jprint({"adopted": [{"path": r["path"], "status": r["status"],
                                 "target": r["target"], "evidence": r["evidence"]} for r in rows],
                   "dated": len(dated_transients(cfg))})
        return 0
    # lint: every dated file needs a row, every row needs a file, every terminal row needs
    # its disposition. Three questions, and the register is the only place the answers meet.
    problems = lint_transients(cfg)
    dated = dated_transients(cfg)
    for p in problems:
        print(p)
    print(f"transients: {len(rows)} adopted, {len(dated)} dated file(s), "
          f"{len(problems)} problem(s)")
    if getattr(args, "json", False):
        jprint({"adopted": len(rows), "dated": len(dated), "problems": problems,
               "exit_code": ERR if problems else 0})
    # `cmd_*` return values are discarded by the dispatcher, so a non-zero exit is
    # signalled the same way every other command signals it: die(), which prints to
    # stderr and exits. Returning 1 here would have printed the problems and exited 0.
    if problems:
        die(f"{len(problems)} transients problem(s)", ERR)


def dated_transients(cfg) -> list[str]:
    """Every dated plan and audit in the repo, as repo-relative posix paths.

    The dated pattern is `core.dated_pattern` when declared and the YYYY-MM-DD prefix
    otherwise, which is the same rule E004 uses — one definition of "a dated file", read
    from the config rather than restated here.
    """
    out = []
    pat = cfg.get("core", "dated_pattern") or r"\d{4}-\d{2}-\d{2}"
    rx = re.compile(pat)
    for key in ("plans", "audits"):
        d = cfg.root / cfg.paths.get(key, "")
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            if rx.search(f.name):
                out.append(f.relative_to(cfg.root).as_posix())
    return out

def lint_agent_load(cfg) -> list[str]:
    """E021 — no agent holds more than one active workflow row.

    The protocol's third gate. A UNIQUE index would normally make this impossible, and this
    repo has no sqlite, so the check reads the boards instead: one row per agent may be
    `open` or `in-progress`, and a second means two claims the same agent cannot both be
    working. It also catches rows that predate the rule or were hand-edited into a board,
    which is the case an index would not see either.
    """
    d = cfg.coord(cfg.path("workflows"))
    if not d.is_dir():
        return []
    held: dict[str, list[str]] = {}
    for f in sorted(d.glob("*.md")):
        for r in rows(f):
            if len(r) < 4 or r[1] not in ("open", "in-progress"):
                continue
            who = claim_holder(r[3])
            if who:
                held.setdefault(who, []).append(f"{f.stem}/{r[0]} ({r[1]})")
    out = []
    for who, items in sorted(held.items()):
        if len(items) > 1:
            out.append(f"E021 {who} holds {len(items)} active workflow rows: "
                       f"{', '.join(items)} — one agent, one active row; finish or release one")
    return out
