# ---------------------------------------------------------------- core commands

def cmd_status(args) -> None:
    cfg = find_cfg()
    reg = cfg.require("register", "genome status")
    if args.status not in STATUS_VOCAB:
        die(f"status must be one of {STATUS_VOCAB}")
    if args.status in TERMINAL and not args.evidence:
        die(f"`{args.id} -> {args.status}` is terminal: --evidence <existing path>")
    if args.evidence and not (cfg.root / args.evidence).exists():
        die(f"evidence path does not exist: {args.evidence}")
    with Guarded(reg):
        row = register_find(cfg, args.id) or die(f"no register row `{args.id}`")
        row = list(row) + [""] * (4 - len(row))
        held = claim_holder(row[3])
        if held and args.agent and held != args.agent:
            die(f"`{args.id}` is claimed by {held}", ERR)
        row[1] = args.status
        if args.status in TERMINAL:
            row[2] = f"{row[2]} → [{today()}] `{args.evidence}`" + (f" — verdict: {args.note}" if args.note else "")
        register_replace(cfg, args.id, row)
    print(f"register: {args.id} → {args.status}")


def cmd_plan(args, role: str = "plans") -> None:
    cfg = find_cfg()
    _t = getattr(args, "title", "")
    _title = _t if isinstance(_t, str) else " ".join(_t or [])
    _r = check_rules(cfg, "plan", _title)
    if _r:
        die("\n".join(_r))
    if role == "audits":
        # a context-pack round is opened here; the alternation gate binds the opener
        _a = check_alternation(cfg, "round.open")
        if _a:
            die("\n".join(_a))
        _op = open_cycles(cfg)
        if _op:
            die(f"REFUSED [alternation]: {len(_op)} round(s) already have a synthesis and no integration "
                f"receipt ({', '.join(_op[:3])}). Write INTEGRATION.md naming the owner each adopted "
                f"finding changed, or settle the round in the registry, before opening another.")
    _inject(cfg, "plan", _title, stream=sys.stderr if getattr(args, "json", False) else None)
    d = cfg.require(role, f"genome {role[:-1]}")
    d.mkdir(parents=True, exist_ok=True)
    # M017 — mint-time admission. A plan is minted into a tree that already carries dated
    # files, and until this check existed nothing asked whether those files had reached a
    # disposition. Minting a new one on top of an unadopted pile is how a repo ends up with
    # fifteen plans nobody can state — which is exactly what this tree had before the
    # transients register: 15 dated files, 0 adopted, and nothing anywhere that knew it.
    #
    # The check is a REFUSAL with a named fix, not a warning: a warning beside a successful
    # mint is a warning nobody reads. `--force "<reason>"` exists for the genuinely urgent
    # case, and the reason is printed so it lands in the transcript rather than only in the
    # exit code.
    unadopted = [r for r in dated_transients(cfg)
                 if find_transient(load_transients(cfg), r) is None]
    if unadopted and not args.force:
        die(f"M017 {len(unadopted)} dated file(s) have no transients row — adopt them "
            f"before minting another:\n  "
            + "\n  ".join(f"genome tadopt {r}" for r in unadopted[:5])
            + (f"\n  … and {len(unadopted) - 5} more" if len(unadopted) > 5 else "")
            + "\nPass --force \"<reason>\" to mint anyway; the reason is printed.", ERR)
    if unadopted and args.force:
        print(f"M017 --force: minting with {len(unadopted)} unadopted dated file(s) — "
              f"reason: {getattr(args, 'reason', None) or '(none given)'}")
    p = d / f"{today()}-{slugify(args.title)}.md"
    if p.exists():
        die(f"{cfg.rel(p)} exists — pick another title")
    p.write_text((PLAN_TPL if role == "plans" else AUDIT_TPL).replace("{{TITLE}}", args.title).replace("{{DATE}}", today()))
    print(cfg.rel(p))


def readers(cfg: Cfg, needle: str) -> list[str]:
    out = sh(cfg.root, "git", "grep", "-l", "-w", "-F", "-e", needle, "--").splitlines()
    gen = {t for t in record_zone_targets(cfg)} | {cfg.paths["records_index"]}
    return [f for f in out if not is_archived(cfg, f) and f not in gen]


def cmd_archive(args) -> None:
    cfg = find_cfg()
    arch = cfg.require("archive", "genome archive")
    src = Path(args.path).resolve()
    if not (src.is_file() or (src.is_dir() and not args.section)) or cfg.root.resolve() not in src.parents:
        die(f"{args.path} is not a file (or, without --section, a directory) inside this project")
    rel = cfg.rel(src)
    gens = cfg.get("core", "archive_form", "flat") == "generations"
    gen = slugify(args.generation, 60) if args.generation else (f"{today()}-{slugify(args.reason, 30)}" if gens else "")
    if args.section:
        text = read(src)
        lines = text.splitlines()
        hs = headings(lines)
        want = args.section.lower().strip()
        exact = [(k, lv) for k, lv in hs if lines[k].lstrip("# ").strip().lower() == want]
        some = exact or [(k, lv) for k, lv in hs if want in lines[k].lower()]
        if not some:
            die(f"no heading containing '{args.section}' in {rel}")
        if len(some) > 1:  # moving the wrong section out of a living plan is silent damage
            die(f"'{args.section}' matches {len(some)} headings in {rel}: "
                + "; ".join(f"{k + 1}: {lines[k][:60]}" for k, _ in some[:5]) + " — give the exact heading text")
        i, lvl = some[0]
        j = heading_end(hs, i, lvl, len(lines))
        res_path, _, res_head = (cfg.get("core", "resume") or "").partition("#")
        res_head = res_head or cfg.get("core", "resume_heading", "Resume here")
        if res_path == rel and any(res_head.lower() in ln.lower() for ln in lines[i:j]):
            die(f"§ {lines[i].lstrip('# ')[:60]} holds the '{res_head}' block `genome wake` resumes from "
                "(sub-sections move with their parent) — move that block out first")
        name = f"{Path(rel).stem}--{slugify(lines[i], 40)}.md"
        dst = (arch / gen / Path(rel).parent / name) if gens else arch / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            die(f"{cfg.rel(dst)} exists")
        dst.write_text(f"<!-- archived {today()} from {rel} (lines {i + 1}-{j}): {args.reason} -->\n\n"
                       + "\n".join(lines[i:j]) + "\n")
        stub = f"> Archived {today()}: § {lines[i].lstrip('# ')[:80]} → `{cfg.rel(dst)}` ({args.reason})."
        atomic_write(src, "\n".join(lines[:i] + [stub, ""] + lines[j:]) + "\n")
        moved = f"{rel} § {lines[i].lstrip('# ')[:60]}"
    else:
        dst = (arch / gen / rel) if gens else arch / src.name
        if dst.exists():
            # A move whose destination ALREADY holds the same bytes is not a
            # conflict, it is a re-run: the original was archived, the archive
            # survived, and something (a rebase, a peer's unscoped commit, a
            # restore) put the original back. Removing the duplicate is the
            # whole operation; refusing leaves the duplicate owner in place,
            # which is the defect the caller is trying to close. DIVERGENT
            # bytes are a real conflict and still stop here — picking a winner
            # between two different texts is a human's call, not the tool's.
            if not gens and dst.is_file() and src.is_file() \
                    and dst.read_bytes() == src.read_bytes():
                src.unlink()
                print(f"de-duplicated: {rel} already archived byte-for-byte at {cfg.rel(dst)}; "
                      f"removed the live copy")
                return
            die(f"archive already holds {cfg.rel(dst)} (and it differs from `{rel}`)")
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        moved = rel
        if not gens and dst.is_file():  # flat archive: tombstone keeps the old path findable
            src.write_text(f"# {src.stem} (superseded)\n\n<!-- kb: tombstone target=\"{cfg.rel(dst)}\" -->\n\n"
                           f"Moved to `{cfg.rel(dst)}` on {today()}.\n\n**Reason:** {args.reason}\n")
    if gens:
        append_row(arch / gen / "README.md", [f"`{cfg.rel(dst)[len(cfg.rel(arch / gen)) + 1:]}{'/' if dst.is_dir() else ''}`",
                                              args.by or "—",
                                              args.reason, today()],
                   f"# Archive generation {gen}\n\n| file | superseded by | reason | date |\n|---|---|---|---|\n")
    else:
        append_row(arch / "INDEX.md", [today(), moved, args.reason], "| date | original | reason |\n|---|---|---|\n")
    print(f"archived {moved} → {cfg.rel(dst)}" + (f" (no --generation given: `{gen}`)" if gens and not args.generation else ""))
    if not args.section:
        for r in readers(cfg, rel):
            print(f"relink: {r} still cites `{rel}`")


def cmd_log(args) -> None:
    cfg = find_cfg()
    wl = cfg.require("worklog", "genome log")
    sig = f" · `{args.agent}`" if args.agent else ""
    if args.body_file:  # a session entry is a page of markdown, not an argv string
        args.body = sys.stdin.read() if args.body_file == "-" else (read(Path(args.body_file)) or die(f"empty or missing {args.body_file}"))
    if worklog_numbered(cfg):
        if not args.entry:
            die("numbered worklog: `genome log \"<title>\"` creates the next file")
        # The numbered form lives in a DIRECTORY: every entry is its own
        # NNNN-date-slug.md under it, and `worklog_files` already guards with
        # `if d.is_dir()`. This branch never did. Measured 2026-11-05: a repo
        # that only flips `worklog_form` to "numbered" while its `worklog`
        # still points at the template's single file (`docs/kb/WORKLOG.md`)
        # got `mkdir` called on a FILE and died with a raw FileExistsError
        # traceback from an ordinary `genome log` — while `genome doctor`
        # reported "healthy" on the same tree. A health check that says
        # healthy next to a crashing command is a report that contradicts
        # the tool's own behaviour, which is the shape `doctor` exists to
        # prevent. Say what is wrong and how to fix it.
        if not wl.is_dir():
            die(f"numbered worklog needs `worklog` to be a DIRECTORY, but {cfg.rel(wl)} is a file.\n"
                f"  Point the role at a directory (e.g. `worklog = \"{wl.parent.name}/{wl.stem}\"`) "
                f"and move the existing entries into it; `worklog_form = \"file\"` keeps the single-file form.")
        with Guarded(wl / ".genome-log"):  # two sessions logging at once must not share a number
            nums = [int(re.match(r"\d+", f.name).group(0)) for f in worklog_files(cfg)]
            width = cfg.get("core", "worklog_width", 4)
            n = f"{max(nums, default=0) + 1:0{width}d}"
            p = wl / f"{n}-{today()}-{slugify(args.entry, 50)}.md"
            with open(p, "x") as f:
                f.write(f"# {n} — {today()} — {args.entry}{sig}\n\n" + (args.body + "\n" if args.body else ""))
            emit_worklog_index(cfg)
        print(cfg.rel(p))
        return
    with Guarded(wl):
        wl.parent.mkdir(parents=True, exist_ok=True)
        # The body belongs to the entry line. It used to be DROPPED here: the
        # numbered branch wrote args.body, this branch wrote only the headline,
        # so `genome log "TITLE" --body-file body.md` silently truncated the
        # entry to its title in every repo whose worklog is a single file (71
        # of the 75 in this fleet). The worklog is the surface a later session
        # resumes from, so a headline with no body is a lost-work surface of
        # exactly the kind this repo's rules exist to prevent.
        #
        # One entry is one physical line in this file, so a multi-line body is
        # flattened: every run of whitespace becomes one space. That keeps the
        # markdown readable without introducing a second entry marker, and it
        # is lossless for the prose this worklog holds.
        body = " ".join(args.body.split()) if args.body else ""
        line = f"- **{now()}**{sig} — {args.entry}"
        if body:
            line += " " + body
        # Append-only means the boundary stays a line boundary. Measured
        # 2026-12-04 on this repo's own WORKLOG.md: the file's last byte was not
        # `\n`, so `genome log` glued the new entry onto the previous line — two
        # entries on one physical line, and doctor's append-only check read the
        # merge as a removed line. A missing trailing newline is repaired here,
        # never silently absorbed.
        need_nl = False
        if wl.exists() and wl.stat().st_size:
            with open(wl, "rb") as f:
                f.seek(-1, 2)
                need_nl = f.read(1) != b"\n"
        with open(wl, "a") as f:
            if need_nl:
                f.write("\n")
            f.write(line + "\n")
    # Same reason as `_post`: the worklog's contents block is generated, so the
    # append that invalidates it is the append that must refresh it.
    emit_ledger_tocs(cfg)
    print(f"worklog: appended ({cfg.rel(wl)})" + (f" ({len(args.body)} chars of body)" if args.body else ""))


def cmd_handoff(args) -> None:
    cfg = find_cfg()
    head = sh(cfg.root, "git", "rev-parse", "HEAD").strip() or "(not a git repo)"
    br = sh(cfg.root, "git", "rev-parse", "--abbrev-ref", "HEAD").strip()
    dirty = sh(cfg.root, "git", "status", "--short").strip()
    open_rows = [f"  - [{r[1]}] {r[0]}: {r[2][:80]}" for r in (register_rows(cfg) or [] if cfg.has("register") else [])
                 if len(r) > 2 and r[1] in ("open", "in-progress", "blocked")]
    tail = read(cfg.path("worklog")).splitlines()[-5:] if cfg.has("worklog") and cfg.path("worklog").is_file() else []
    out = [f"## Handoff — {today()}", "", f"Repo branch `{br}`, HEAD `{head}`."
           + (f" Working tree dirty ({len(dirty.splitlines())} paths)." if dirty else " Tree clean."),
           "", "## Open register rows", *(open_rows or ["  (none)"]), "", "## Recent worklog",
           *(tail or ["  (see the worklog directory)"]), "", "Regenerate with `genome handoff --write`."]
    if args.write:  # only the generated zone: curated prose in the state doc is never overwritten
        state = cfg.require("state", "genome handoff --write")
        write_zone(state, "handoff", "\n".join(out))
        print(f"wrote zone `handoff` in {cfg.paths['state']}")
    else:
        print("\n".join(out))


def q_rows(p: Path) -> tuple[list[str], list[list[str]]]:
    """The question register — its header and rows — and only it (T88, 2026-11-23).

    `rows(p)` returns every markdown table in the file. ASKS.md can hold two — the question
    register and a triage table — so `genome q` printed triage rows as questions and, worse,
    `genome q rule Q13` SUCCEEDED on a Q-id that exists only in the triage table and rewrote a
    3-column row into a 6-column one, silently corrupting the table. Selecting by HEADER rather
    than by position is what makes this survive a file whose tables reorder. Returns ([], [])
    when no table matches, so callers fall back to the whole-file rows rather than going blind.
    """
    t = register_table(p, "id", "question", "ruling")
    return t if t else ([], [])


def cmd_q(args) -> None:
    """Operator questions and rulings: asked → ruled → applied to the owner."""
    cfg = find_cfg()
    _inject(cfg, "q", " ".join(getattr(args, "text", []) or []),
            stream=sys.stderr if getattr(args, "json", False) else None)
    p = cfg.require("asks", "genome q")
    if args.q_cmd == "add":
        text = " ".join([args.id or ""] + args.text).strip() or die("q add needs the question text")
        with Guarded(p):
            qid = next_id(p, "Q")
            append_row(p, [qid, today(), "open", text, "—", "—"], ASKS_TPL)
        print(f"{qid} open — ask the operator; `genome q rule {qid} \"<ruling>\" --applied <path>` records the answer")
    elif args.q_cmd in ("rule", "apply", "withdraw"):
        qhead, qrs = q_rows(p)
        width = len(qhead) or 6
        with Guarded(p):
            # Scoped to the question register, not the file (T88). `find_row` scans every table,
            # so a Q-id appearing in a prose table was found and REWRITTEN. A ragged row is also
            # refused outright rather than padded, because padding is what let the corrupted row
            # through looking like a normal one.
            r = next((list(x) for x in qrs if x and x[0] == args.id), None)
            if r is None:
                die(f"no ask `{args.id}` in the question register"
                    + (" - it appears in a non-register table, which `genome q` does not edit"
                       if any(x and x[0] == args.id for x in rows(p)) else ""))
            if len(r) != width:
                die(f"ask `{args.id}` has {len(r)} cells, the register has {width} - refusing to rule on "
                    "a ragged row (a ruling would rewrite the row and lose the misalignment)")
            r += ["—"] * (max(width, 6) - len(r))  # the ruling/applied cells are positions 4 and 5
            if args.q_cmd == "rule":
                r[2], r[4] = "ruled", " ".join(args.text)
            if args.q_cmd == "withdraw":
                # Store WHY as well as the status. The plugin's `genome_q withdraw` takes a
                # `reason` and the whole point of closing a question from the repository is
                # the evidence for the answer: flipping the status alone leaves the row
                # reading `withdrawn | <the old question> | — | —`, so nothing downstream can
                # tell a question that was ANSWERED from one that was abandoned.
                r[2], r[4] = "withdrawn", " ".join(args.text)
            for a in args.applied or []:
                if not (cfg.root / a).exists():
                    die(f"applied-to path does not exist: {a}")
                r[5] = (r[5].strip("— ") + f" `{a}`").strip()
            # Lossless splice (L10, pioneer-qf port): only status/ruling/applied
            # cells are rewritten — the question cell keeps every byte it had.
            replace_row_cells(p, args.id, {2: r[2], 4: r[4], 5: r[5]})
        print(f"{args.id}: {r[2]}" + ("" if r[5] not in ("", "—") else " — not yet applied to an owner (genome q apply)"))
    else:
        _, qrs = q_rows(p)
        listing = qrs if qrs else rows(p)
        for r in listing:
            if not args.open or r[2] == "open" or (r[2] == "ruled" and r[5] in ("", "—")):
                print(" | ".join(r))




def cmd_state(args) -> None:
    """Runtime-vs-source separation (P1-1): `state migrate` is the reversible move
    that takes runtime state out of the tracked tree.

    It does three things, all recoverable: `git rm --cached` on tracked
    `.genome/**`, `*.genome-lock`, `*.genome-tmp` and `*.pyc` files (the files stay
    on disk — only the index forgets them), ensures `.gitignore` carries the
    runtime block via `ignore_runtime`, and copies a legacy
    `.genome/app-health.json` into the machine cache (`app_cache_path`) when the
    cache does not already hold a verdict. Nothing is deleted."""
    cfg = find_cfg()
    if args.state_cmd == "migrate":
        report = {"untracked": [], "ignored": [], "cache_migrated": None}
        if is_git(cfg):
            files = [f for f in sh(cfg.root, "git", "ls-files", "-z").split("\0") if f]
            targets = [f for f in files if f.startswith(".genome/")
                       or f.rsplit("/", 1)[-1].endswith((".genome-lock", ".genome-tmp", ".pyc"))]
            for i in range(0, len(targets), 100):
                sh(cfg.root, "git", "rm", "--cached", "--quiet", "--", *targets[i:i + 100])
            report["untracked"] = targets
        report["ignored"] = ignore_runtime(cfg.root)
        legacy = cfg.root / APP_CACHE
        newp = app_cache_path(cfg)
        if legacy.is_file() and not newp.exists():
            d = _read_cache_file(legacy)
            if d:
                newp.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(newp, json.dumps(d, indent=2) + "\n")
                report["cache_migrated"] = str(newp)
        if args.json:
            jprint(report)
            return
        for f in report["untracked"]:
            print(f"untracked {f}")
        for c in report["ignored"]:
            print(f"ignored   {c}")
        if report["cache_migrated"]:
            print(f"cache     {report['cache_migrated']}")
        if not (report["untracked"] or report["ignored"] or report["cache_migrated"]):
            print("state migrate: nothing to do — no tracked runtime files, ignores present, no legacy cache")


def cmd_repo_id(args) -> None:
    """The canonical repo id (P1-2, OD-3): `[federation] repo_id` override →
    `owner/repo` parsed as text from `.git/config` → sanitized basename
    (`kb-<slug>` for non-git KBs and kb-profiled roots). Deterministic, so it is
    also the app-health cache filename under ~/.cache/genome/health/."""
    cfg = find_cfg()
    rid = repo_id(cfg)
    if args.json:
        jprint({"repo_id": rid, "root": str(cfg.root)})
    else:
        print(rid)
