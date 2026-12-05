# ---------------------------------------------------------------- agents commands

def agent_id(args) -> str:
    return getattr(args, "agent", None) or os.environ.get("GENOME_AGENT_ID") or os.environ.get("KB_AGENT_ID") \
        or f"agent-{platform.node()}"


def agent_identity(cfg: Cfg, args) -> str:
    """agent_id, disambiguated per checkout. The same-host default (`agent-<hostname>`) is one
    identity shared by every worktree on the machine, and a shared identity silently defeats
    claim exclusivity — the holder check reads `held == aid` as self, so worktree B can take
    worktree A's item without a word. An agent that never exported GENOME_AGENT_ID gets its
    checkout name appended instead; an explicit --agent or exported id is taken as given
    (one agent = one id is the convention the AGENTS.md block teaches)."""
    aid = agent_id(args)
    return aid if aid != f"agent-{platform.node()}" or cfg.coord_root() == cfg.root \
        else f"{aid}@{cfg.root.name}"


def _post(cfg: Cfg, aid: str, msg: str, wf=None, to=None, reply=None) -> str | None:
    if cfg.form("feed")[0] != "file" or "agents" not in cfg.modules:
        return None
    feed = cfg.coord(cfg.path("feed"))
    feed.parent.mkdir(parents=True, exist_ok=True)
    with Guarded(feed):
        ids = [int(x) for x in re.findall(r"\*\*\[F(\d{4,})\]", read(feed))]
        fid = f"F{max(ids, default=0) + 1:04d}"
        head = f"- **[{fid}]** {now()} · `{aid}`" + (f" · wf:{wf}" if wf else "") + (f" · @{to}" if to else "") \
            + (f" · → {reply}" if reply else "")
        with open(feed, "a") as f:
            f.write(f"{head} — {msg}\n")
    # The feed's contents block is a generated zone, and the append above just
    # invalidated it. Re-emit HERE rather than leaving it to `genome emit`: a gate
    # that goes red on the ordinary act of posting is a gate that gets disabled,
    # and the whole point of deriving the TOC was that a writer cannot forget it.
    emit_ledger_tocs(cfg)
    return fid


def _wf_path(cfg: Cfg, wf: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", wf or ""):
        die(f"workflow name `{wf}` must be kebab-case")
    return cfg.coord(cfg.require("workflows", "genome wf")) / f"{wf}.md"


def _board_of(cfg: Cfg, item: str) -> Path:
    d = cfg.coord(cfg.path("workflows"))
    for f in sorted(d.glob("*.md")) if d.is_dir() else []:
        if find_row(f, item):
            return f
    die(f"no workflow board holds `{item}` — `genome wf list`")


def _board_of_or_none(cfg: Cfg, item: str) -> Path | None:
    d = cfg.coord(cfg.path("workflows"))
    for f in sorted(d.glob("*.md")) if d.is_dir() else []:
        if find_row(f, item):
            return f
    return None


CLAIM_ROW = re.compile(r"^\|\s*`?([^`|]+?)`?\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$")
CLAIM_HEADER = ("| item | agent | paths | since |\n"
                "|---|---|---|---|\n")


def _claims_path(cfg: Cfg) -> Path:
    """The path-scope claim ledger. It lives beside the boards in the coordination
    home so one flock'd inode holds every claim in the fleet (see coord_root)."""
    return cfg.coord(cfg.path("workflows")).parent / "claims.md"


def _claims(cfg: Cfg) -> list[dict]:
    p = _claims_path(cfg)
    if not p.is_file():
        return []
    rows = []
    for line in read(p).splitlines():
        m = CLAIM_ROW.match(line.strip())
        if not m or m.group(1).strip() in ("item", "---"):
            continue
        rows.append({"item": m.group(1).strip(), "agent": m.group(2).strip(),
                     "paths": [x.strip() for x in m.group(3).split(",") if x.strip()],
                     "since": m.group(4).strip()})
    return rows


def _write_claims(cfg: Cfg, rows: list[dict]) -> None:
    p = _claims_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        f"| {r['item']} | {r['agent']} | {', '.join(r['paths'])} | {r['since']} |\n"
        for r in rows)
    p.write_text(CLAIM_HEADER + body)


def _paths_conflict(a: str, b: str) -> bool:
    """Two scopes overlap when one names the other's file or sits above it."""
    a, b = a.rstrip("/"), b.rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def _claim_paths(cfg: Cfg, args, aid: str) -> None:
    """Claim an item that no board holds, against the files it will touch.

    MEASURED 2026-11-14: `claim` died with 'no workflow board holds X' for any
    slice that is not already a board row, so the coordination step was unavailable
    to exactly the work that had not been planned onto a board — an agent either
    edited unclaimed files or spent the turn inventing a board row. A claim is a
    promise about FILES, so it can be made against files.
    """
    paths = [p.strip() for p in (args.paths or []) if p.strip()]
    if args.release:
        rows = _claims(cfg)
        kept = [r for r in rows if not (r["item"] == args.item and r["agent"] == aid)]
        if len(kept) == len(rows):
            die(f"`{args.item}` is not claimed by you on the path ledger")
        _write_claims(cfg, kept)
        _post(cfg, aid, f"released the path claim on `{args.item}`")
        print(f"{args.item}: path claim released")
        return
    if not paths:
        die(f"`{args.item}` has no board row and no --paths: name the files it will "
            f"touch, or put it on a board (`genome wf list`)")

    rows = [r for r in _claims(cfg) if r["item"] != args.item]
    for r in rows:
        if r["agent"] == aid:
            continue
        clash = sorted({p for p in paths for q in r["paths"] if _paths_conflict(p, q)})
        if clash:
            die(f"{', '.join(clash)} is claimed by {r['agent']} for `{r['item']}` — "
                f"post to the feed or take another slice", ERR)

    now_ = subprocess.run(["date", "-u", "+%Y-%m-%d %H:%M"], capture_output=True,
                          text=True).stdout.strip() or "unknown"
    rows.append({"item": args.item, "agent": aid, "paths": paths, "since": now_})
    _write_claims(cfg, rows)
    _post(cfg, aid, f"claiming `{args.item}` on paths {', '.join(paths)}")
    print(f"{args.item}: claimed by {aid} on {', '.join(paths)}")
    print(f"  release with: genome claim \"{args.item}\" --release")


ITER_RE = re.compile(r"\biter-(\d+)\b")


def cmd_label(args) -> None:
    """Print the next free iteration label, read from origin/main.

    MEASURED 2026-11-14: this was hand-computed before every push, and the hand
    computation raced. Four renumbers in one session came from reading a stale top
    or from a peer taking the number between the read and the push. origin/main is
    the only numbering authority (AGENTS.md "Iteration Numbering"), so the number
    is read from git, not worked out by a human under time pressure.

    Runs git in the CURRENT directory: the command needs no genome config, so it
    works from any subdirectory of the tree, including a linked worktree.
    """
    if args.fetch:
        subprocess.run(["git", "fetch", "origin", "--quiet"], capture_output=True, text=True)
    raw = subprocess.run(["git", "log", "origin/main", "--format=%s"],
                         capture_output=True, text=True)
    if raw.returncode:
        die(f"cannot read origin/main ({raw.stderr.strip() or 'unknown git error'}) — "
            f"run `git fetch origin` first", ERR)
    nums = [int(m.group(1)) for line in raw.stdout.splitlines()
            if (m := ITER_RE.search(line))]
    if not nums:
        die("no iter-N label in origin/main's subjects — wrong repo, or the numbering "
            "convention changed", ERR)
    top = max(nums)
    print(f"iter-{top}" if args.top else f"iter-{top + 1}")


def cmd_wf(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    if args.wf_cmd == "new":
        p = _wf_path(cfg, args.name)
        if p.exists():
            die(f"board exists: {cfg.rel(p)}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(WF_TPL.replace("{{WF}}", args.name))
        print(f"workflow: {cfg.rel(p)} created")
    elif args.wf_cmd == "add":
        p = _wf_path(cfg, args.name)
        if not p.exists():
            die(f"no board `{args.name}` — `genome wf new {args.name}` first")
        with Guarded(p):
            n = max([int(m.group(1)) for r in rows(p) if (m := re.fullmatch(re.escape(args.name) + r"-(\d+)", r[0]))],
                    default=0) + 1
            append_row(p, [f"{args.name}-{n:03d}", "open", args.item, "—", "—"], "")
        print(f"{args.name}-{n:03d} added (open)")
    else:
        d = cfg.coord(cfg.path("workflows"))
        boards = []
        for f in sorted(d.glob("*.md")) if d.is_dir() else []:
            rs = rows(f)
            boards.append({"board": f.stem, "rows": len(rs),
                           "open": sum(r[1] == 'open' for r in rs if len(r) > 1)})
            print(f"{f.stem:24} {len(rs):3} rows, {sum(r[1] == 'open' for r in rs if len(r) > 1)} open")
        if getattr(args, "json", False):
            jprint({"boards": boards})


def cmd_unclaim(args) -> None:
    """Release a board item, or release it on behalf of a crashed holder.

    An agent that died holding a claim blocked the item forever until an operator edited the
    board by hand — there was no command to say "this claim is gone", so the recovery path
    was outside the tool that owns the state.
    """
    cfg = find_cfg()
    cfg.need("agents")
    p = _board_of(cfg, args.item) if hasattr(args, "item") else None
    if p is None:
        die(f"no workflow board holds `{args.item}` — `genome wf list`")
    aid = agent_identity(cfg, args)
    ttl = cfg.get("agents", "claim_ttl_minutes", 120)
    with Guarded(p):
        r = list(find_row(p, args.item))
        held = claim_holder(r[3] if len(r) > 3 else "")
        age = claim_age_min(r[3] if len(r) > 3 else "")
        if not held:
            die(f"`{args.item}` is not claimed — nothing to release")
        mins = "unknown" if age is None else f"{age:.0f}"
        if held != aid and not (age is not None and age > ttl):
            die(f"`{args.item}` is held by {held} for {mins} m — release your own, or wait "
                f"past claim_ttl_minutes ({ttl}) to release a crashed one", ERR)
        r[3] = ""
        if r[1] == "in-progress":
            r[1] = "open"
        replace_row(p, args.item, r)
    _post(cfg, aid, f"releasing `{args.item}`" + (f" (held by {held}, stale {age:.0f} m)" if age is not None and age > ttl else ""), p.stem)
    print(f"{args.item}: released" + (f" (from {held}, stale {age:.0f} m)" if age else ""))


def cmd_claim(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    p = _board_of_or_none(cfg, args.item)
    if p is None:
        _claim_paths(cfg, args, agent_identity(cfg, args))
        return
    aid = agent_identity(cfg, args)
    ttl = cfg.get("agents", "claim_ttl_minutes", 120)
    with Guarded(p):
        r = list(find_row(p, args.item))
        held = claim_holder(r[3] if len(r) > 3 else "")
        age = claim_age_min(r[3] if len(r) > 3 else "")
        if held and held != aid:
            # E021 lives here, not in the lint: an agent that asks twice for the same
            # item must be told at the moment of asking, before it burns the session.
            stale = age is not None and age > ttl
            if stale and getattr(args, "steal", False):
                _post(cfg, aid, f"stealing `{args.item}` from {held}, stale {age:.0f}m > {ttl}m", p.stem)
                held = None
            elif stale:
                msg = (f"`{args.item}` is claimed by {held} for {age:.0f} m — past claim_ttl_minutes "
                       f"({ttl}): take it with `genome claim {args.item} --steal` (audit trail to the feed)")
                die(f"E021: {msg}", ERR)
            elif held:
                die(f"`{args.item}` is claimed by {held} — post to the feed or take another item", ERR)
        r[1], r[3] = "in-progress", claim_text(aid)
        replace_row(p, args.item, r)
    _post(cfg, aid, f"claiming `{args.item}` on board `{p.stem}`", p.stem)
    print(f"{args.item}: claimed by {aid}" + (" (stolen)" if held is None and age is not None and age > ttl else ""))


def cmd_done(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    p = _board_of(cfg, args.item)
    aid = agent_identity(cfg, args)
    if args.new_status in TERMINAL and not args.evidence:
        die("terminal: --evidence names where the verdict lives")
    with Guarded(p):
        row = find_row(p, args.item)
        r = list(row) + ["—"] * (5 - len(row))
        held = claim_holder(r[3])
        if held and held != aid:
            die(f"`{args.item}` is claimed by {held} — only the holder finishes it", ERR)
        r[1] = args.new_status
        if args.new_status in TERMINAL:
            r[4] = f"[{today()}] {args.evidence}" + (f" — {args.note}" if args.note else "")
        replace_row(p, args.item, r)
    _post(cfg, aid, f"`{args.item}` → {args.new_status}", p.stem)
    print(f"{args.item} → {args.new_status}")


def cmd_claim_register(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    reg = cfg.require("register", "genome claim-register")
    aid = agent_identity(cfg, args)
    with Guarded(reg):
        row = register_find(cfg, args.id) or die(f"no register row `{args.id}`")
        r = list(row) + [""] * (4 - len(row))
        held = claim_holder(r[3])
        if held and held != aid:
            die(f"`{args.id}` is claimed by {held}", ERR)
        claim = claim_text(aid)
        r[3] = f"{r[3]} · {claim}".strip(" ·") if r[3] and r[3] != "—" else claim
        register_replace(cfg, args.id, r)
    _post(cfg, aid, f"claiming register row `{args.id}`")
    print(f"register: {args.id} claimed by {aid}")


def cmd_post(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    cfg.require("feed", "genome post")
    aid = agent_identity(cfg, args)
    fid = _post(cfg, aid, args.message, args.workflow, args.to.lstrip("@") if args.to else None, args.reply)
    print(f"feed: [{fid}] by {aid}")


def cmd_feed(args) -> None:
    cfg = find_cfg()
    cfg.need("agents")
    feed = cfg.coord(cfg.require("feed", "genome feed"))
    lines = read(feed).splitlines()
    if args.since:
        idx = next((i for i, l in enumerate(lines) if f"[{args.since}]" in l), None)
        if idx is None:
            die(f"--since {args.since}: no such feed id")
        lines = lines[idx + 1:]
    to = args.to.lstrip("@") if args.to else None
    shown = [ln for ln in lines
             if (not args.workflow or f"wf:{args.workflow}" in ln) and (not to or f"@{to}" in ln or f"`{to}`" in ln)]
    for ln in shown:
        print(ln)
    if getattr(args, "json", False):
        jprint({"entries": shown})


