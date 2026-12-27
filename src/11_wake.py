# ---------------------------------------------------------------- wake

def section_by_heading(path: Path, needle: str, cap: int) -> tuple[int, list[str]] | None:
    lines = read(path).splitlines()
    hs = headings(lines)
    hit = next(((k, lv) for k, lv in hs if needle.lower() in lines[k].lower()), None)
    bold = next((k for k, ln in enumerate(lines) if ln.startswith("**") and needle.lower() in ln.lower()), None)
    if hit is None and bold is None:
        return None
    i, lvl = hit if hit is not None and (bold is None or hit[0] < bold) else (bold, 7)
    j = heading_end(hs, i, lvl, len(lines))
    body = lines[i:j]
    return i + 1, body[:cap] + ([f"... ({len(body) - cap} more lines)"] if len(body) > cap else [])


def _wake_inbox(cfg: Cfg, args) -> tuple[str, list[str]] | None:
    """(agent_id, new @agent feed lines) — advances the seen mark exactly like
    the legacy wake inbox always has. None when the agents surface/feed is
    absent, so both wake forms share one inbox and one read-mark."""
    if not ("agents" in cfg.modules and (cfg.has("feed") or cfg.coord(cfg.path("feed")).exists())):
        return None
    # the identity is per-checkout (agent_identity), so the inbox and its read mark are too:
    # an agent that never exported GENOME_AGENT_ID still gets its own inbox, not the host's
    aid = agent_identity(cfg, args)
    seen_f = cfg.coord(cfg.root / ".genome" / f"seen-{aid}")
    seen = read(seen_f).strip()
    feed = cfg.coord(cfg.path("feed"))
    lines = read(feed).splitlines()
    if seen:
        idx = next((i for i, l in enumerate(lines) if f"[{seen}]" in l), -1)
        lines = lines[idx + 1:]
    mine = [l for l in lines if f"@{aid}" in l]
    ids = re.findall(r"\*\*\[(F\d{4,})\]", read(feed))
    if ids:
        seen_f.parent.mkdir(exist_ok=True)
        seen_f.write_text(ids[-1])
    return aid, mine


def _cap_bytes(text: str, cap: int) -> str:
    """UTF-8 byte cap with an ellipsis marker — the SA4 §4.2 section caps are bytes."""
    raw = text.encode("utf-8")
    if len(raw) <= cap:
        return text
    return raw[:max(0, cap - 3)].decode("utf-8", errors="ignore") + "…"


def _feed_summary(line: str, cap: int = 120) -> str:
    """One-line inbox summary: the F-id plus the message body, whitespace-collapsed."""
    fid = ""
    m = re.search(r"\*\*\[(F\d+)\]", line)
    if m:
        fid = f"[{m.group(1)}] "
    msg = line.split(" — ", 1)[1] if " — " in line else line
    msg = " ".join(msg.split())
    return _cap_bytes(f"{fid}{msg}", cap)


def _wake_kind_lines(cfg: Cfg) -> list[str]:
    """The per-kind count lines behind wake's KINDS section — generated, never hand-kept."""
    ents, _ = load_entities(cfg)
    out: list[str] = []
    none: list[str] = []
    for name, k in kind_specs(cfg).items():
        by: dict[str, int] = {}
        for e in ents.values():
            if e["kind"] == name:
                by[e["state"]] = by.get(e["state"], 0) + 1
        if by:
            parts = ", ".join(f"{s} {n}" for s, n in by.items() if s)  # a kind without states has only a count
            out.append(f"- {name}: {sum(by.values())}" + (f" ({parts})" if parts else ""))
        else:
            none.append(name)
    if none:
        out.append("- none yet: " + ", ".join(none))
    return out


def cmd_wake(args) -> None:
    """One call, a few kB: everything a resuming agent needs, and where to read next."""
    if getattr(args, "write", False):  # the handoff zone lives here now; `handoff` is its alias
        return cmd_handoff(args)
    cfg = find_cfg()
    _inject(cfg, "wake", "orientation resume state next step", stream=sys.stderr)
    card = _wake_card_mode(cfg, args)
    if getattr(args, "json", False):
        # The whole wake document as one line an agent can parse, and NOTHING else on
        # stdout. Measured 2026-12-03: `--json` was registered at src/19_main.py but
        # cmd_wake printed the text form first and appended the JSON at the end, so
        # `json.loads(stdout)` raised on line 1 — the plan's W3-3 gate failed and every
        # `wake --json | jq` consumer got the 31-line human dump piped to jq. Compute first,
        # print once. The text form stays the default: wake is read by humans first.
        if card:
            return _wake_card_json(cfg, args)
        return _wake_json(cfg)
    if card:
        # ADR-005 precedence: --write > --json-card > card > legacy text.
        # --compact/--full are ignored under card mode — the card IS the compact form.
        return print(wake_card_v2(cfg, args))
    if getattr(args, "compact", False):
        # The dense form the 2026-12-02 plan's W3-1 named and the kernel never shipped:
        # measured 2026-12-04, `wake --compact` was unrecognized while the plan gated on
        # it. Same computed document as --json, printed as key=value lines — one line
        # per fact, no braces, no sections, so a pipeline can `cut -d= -f1` it.
        return _wake_compact(cfg)
    rc, br, _ = sh_checked(cfg.root, "git", "rev-parse", "--abbrev-ref", "HEAD")
    rc2, head, _ = sh_checked(cfg.root, "git", "rev-parse", "--short", "HEAD")
    br, head = br.strip(), head.strip()
    if rc != 0 or rc2 != 0:
        # A git failure is not "clean": measured 2026-12-02, `git status --porcelain`
        # exited 128 in a repo whose `.git/config` carried a stale `core.worktree`, and
        # `sh()` returned empty, so wake printed `(0 dirty)`. The error path is the
        # state a resuming agent most needs to see and the one easiest to hide.
        print(f"# genome wake — {cfg.root.name} @ {br or '-'} {head or '-'} (? git-error) "
              f"[{', '.join(sorted(cfg.modules))}]")
        print(f"git: `git status` failed (exit {rc or rc2}) — the dirty count is UNKNOWN, not zero; "
              f"repair the checkout before trusting this line")
    else:
        rc3, porc, _ = sh_checked(cfg.root, "git", "status", "--porcelain")
        dirty = len(porc.splitlines()) if rc3 == 0 else -1
        print(f"# genome wake — {cfg.root.name} @ {br} {head} ({dirty if dirty >= 0 else '? git-error'} dirty) "
              f"[{', '.join(sorted(cfg.modules))}]")
        if rc3 != 0:
            print("git: `git status --porcelain` failed — the dirty count is UNKNOWN, not zero")
    if cfg.coord_root() != cfg.root:
        print(f"coordination: linked worktree — boards, feed and claims live in the main checkout "
              f"({cfg.coord_root()}); finish code with `wt merge`, commit records from the main worktree")
    cap = cfg.get("core", "wake_lines", 18)
    if cfg.has("state"):
        lines = read(cfg.path("state")).splitlines()
        start = next((i for i, ln in enumerate(lines) if ln.startswith("## ")), 0)
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        # A line is not a size. Measured 2026-12-02: this block was 9 lines and 2.6 kB,
        # because the top of a STATE section is full paragraphs, and wake's promise is
        # "one call, a few kB" — the line cap above never held it. Truncate by bytes, and
        # keep the shape of the section: the FIRST bullet (what is being worked on) and
        # the LAST (where it stands now), with the middle collapsed. Reading only the
        # first bullet tells a resuming agent what a past session intended; reading only
        # the last tells it nothing of what changed since.
        bcap = int(cfg.get("core", "wake_bytes", 1100))
        shown = lines[start:min(end, start + cap)]
        # the block starts at the section's own heading, so `shown[0]` is "## State ..."
        # and `shown[1]` is the blank line that separates it: both are shape, keep them.
        # the STATE bullets live on under their own name; `head` stays the git short sha,
        # because that is what a JSON consumer reads it as. Measured 2026-12-03: rebinding
        # `head` here made the JSON `head` field an array of state prose.
        state_head = [ln for ln in shown if ln.startswith("- ")]
        if not state_head:
            body, used = [], 0
            for ln in shown:
                if body and used + len(ln) > bcap:
                    break
                body.append(ln)
                used += len(ln) + 1
            out, dropped = body, (end - start) - len(body)
        else:
            first, last = state_head[0], state_head[-1]
            out = [ln for ln in shown[:2]]
            out += [first]
            if last != first:
                out.append(last)
            dropped = (end - start) - sum(1 for ln in out if ln.strip())
        print(f"\n## STATE  {cfg.rel(cfg.path('state'))}:{start + 1}-{end}")
        print("\n".join(out))
        if dropped > 0:
            print(f"... ({dropped} more line(s) in the top block — "
                  f"`genome show {cfg.rel(cfg.path('state'))} --section` reads the whole thing)")
    res = cfg.get("core", "resume")
    if res:
        path, _, needle = res.partition("#")
        got = section_by_heading(cfg.root / path, needle or cfg.get("core", "resume_heading", "Resume here"),
                                 cfg.get("core", "resume_lines", 30))
        if got:
            print(f"\n## RESUME  {path}:{got[0]}")
            print("\n".join(got[1]))
        else:
            print(f"\n## RESUME  (no '{needle}' heading in {path})")
    elif cfg.has("register"):
        open_rows = [r for r in register_rows(cfg) or [] if len(r) > 2 and r[1] in ("open", "in-progress", "blocked")]
        print(f"\n## REGISTER  {len(open_rows)} open")
        for r in open_rows[:8]:
            print(f"- [{r[1]}] {r[0]}: {r[2][:90]}")
    if cfg.has("asks"):
        pend = [r for r in rows(cfg.path("asks")) if len(r) > 5 and (r[2] == "open" or (r[2] == "ruled" and r[5] in ("", "—")))]
        if pend:
            print("\n## OPERATOR")
            for r in pend:
                q = r[3]
                rel = cfg.paths.get("asks", "docs/kb/ASKS.md").split("#", 1)[0]
                suffix = f" ... ({len(q)} chars; full text: {rel})" if len(q) > 110 else ""
                print(f"- {r[0]} [{r[2]}{', unapplied' if r[2] == 'ruled' else ''}] {r[1]}: {q[:110]}{suffix}")
    if "research" in cfg.modules and cfg.has("hypotheses"):
        reg = Register(cfg, "hypotheses")
        live = [r for r in reg.rows if status_word(reg.get(r, "status")) in ("open", "testing")]
        if live:
            print(f"\n## HYPOTHESES  {len(live)} open/testing  ({cfg.paths['hypotheses']})")
            for r in live[:8]:
                print(f"- {r[0]} [{status_word(reg.get(r, 'status'))}] {reg.get(r, 'text')[:110]}")
    jobs = cfg.get("ops", "jobs") if "ops" in cfg.modules else None
    if jobs:
        try:
            out = subprocess.run(jobs, shell=True, cwd=cfg.root, capture_output=True, text=True, timeout=30).stdout
        except subprocess.TimeoutExpired:
            out = "(jobs command timed out)"
        print(f"\n## JOBS  `{jobs}`")
        print("\n".join(out.strip().splitlines()[:12]) or "(none)")
    if worklog_numbered(cfg):
        wf = worklog_files(cfg)
        if wf:
            print(f"\n## LAST WORKLOG  {cfg.rel(wf[-1])}")
    elif cfg.has("worklog"):
        # The append-only worklog is the largest thing in wake and the least informative:
        # its most recent 3 lines are usually a mid-sentence fragment, while full history
        # costs kilobytes. One capped line per entry keeps the fact (what was last done)
        # without the bloat, and `wake --full` still dumps everything.
        wl_lines = read(cfg.path("worklog")).splitlines()
        wl_lines = [l for l in wl_lines if l.strip()][-3:] if getattr(args, "full", False) \
            else [l[:200] + ("..." if len(l) > 200 else "") for l in wl_lines if l.strip()][-3:]
        print("\n## LAST WORKLOG")
        print("\n".join(wl_lines))
    inbox = _wake_inbox(cfg, args)
    if inbox is not None:
        aid, mine = inbox
        print(f"\n## INBOX  @{aid}: {len(mine)} new")
        if len(mine) > 3:
            # WP-4 / ADR-005: the feed is the wake bloat (operant measured 8.6 kB
            # of essays). Hard cap — 3 one-line summaries + a count. The cap is
            # code, not config; `genome feed` reads the rest. <=3 entries print
            # exactly as before (G1 byte-identity).
            for l in mine[-3:]:
                print(f"- {_feed_summary(l)}")
            print(f"(+{len(mine) - 3} more in feed — `genome feed --to {aid}`)")
        else:
            print("\n".join(mine[-8:]))
    if cfg.kinds:  # one line per kind: counts per state, generated and never hand-kept
        print("\n## KINDS")
        kind_lines = _wake_kind_lines(cfg)
        if kind_lines:
            print("\n".join(kind_lines))
        queue = wake_views(cfg)
        if queue:
            print("\n## QUEUE")
            print("\n".join(queue))
        # A tombstone is not a playbook: `genome archive` leaves a pointer file behind, and
        # routing an agent to read it wastes the one read it gets. Skip archived stubs.
        pbs = sorted(p for p in (cfg.root / "docs" / "playbooks").glob("*.md")
                     if "tombstone" not in read(p).lower()[:400])
        if pbs:
            print("playbook (read once per task): " + ", ".join(cfg_rel(cfg.root, p) for p in pbs))
    finds, _ = doctor_findings(cfg)
    # `wake` used to call the full lint, which runs the [app] toolchain phases — on this
    # repo `python3 scripts/test_genome.py` alone takes ~84s, so the one command whose
    # job is to start work fast was the slowest command in the CLI. The app phases are
    # a gate question, not a wake question: wake now reports the cached app verdict
    # written by `lint`/`close`, or says plainly that it did not run.
    lint = run_lint(cfg, include_app=False)
    errs = sum(1 for f in lint if f.startswith("E"))
    warns = [f for f in lint if f.startswith("W")]
    print(f"\n## HEALTH  doctor {len(finds)} finding(s) · lint {errs} error(s), {len(warns)} warning(s)")
    for f in finds[:5]:
        print(f"- {f}")
    # Warnings were counted and never shown, so a reader who fixed every error still
    # could not see the warnings the count promised.
    for f in warns[:3]:
        print(f"- {f}")
    if len(warns) > 3:
        print(f"  (+{len(warns) - 3} more — `genome lint`)")
    cached = cached_app_health(cfg)
    print(f"app: {cached}")
    ext = wake_extensions(cfg)
    if ext:
        print("\n## EXTENSIONS")
        for name, doc in ext.items():
            if "error" in doc:
                print(f"- {name}: error — {doc['error']}")
            else:
                print(f"- {name}: " + ", ".join(f"{k}={v}" for k, v in doc.items()))
    _mw = globals().get("memory_wake_block")
    if _mw is not None:
        # ADR-007 ordering contract: repo truth first, memory LAST and labeled
        # unverified. The hook is fail-open by contract; the guard is belt.
        try:
            _mt = _mw(cfg)
        except (Exception, SystemExit):
            _mt = None
        if _mt:
            print("\n## MEMORY — UNVERIFIED EPISODIC MEMORY")
            print(_mt)
    print("\nNext: `genome ask \"<question>\"` → the owning section; `genome context \"<question>\"` → the "
          "owning sections AND their text, up to core.context_bytes.")


# ---------------------------------------------------------------- wake card v2 (SA4 §3.6/§4.1/§4.2, ADR-005, WP-4)
#
# `genome wake --intent --paths` (or [core] wake_card = "always") emits the
# Wake Card v2: a fixed-section, byte-capped orientation document. Hard
# ceiling 4,800 chars (~1,200 tokens at the fleet's 4 chars/token rule);
# per-section caps are frozen in _WAKE_CARD_CAPS and the 640B overflow pool
# redistributes to STATE -> RESUME -> INBOX in that order. INBOX is hard-capped
# at 3 one-line summaries + a count — code, not config, on every wake.

_WAKE_CARD_CAP = 4800
_WAKE_CARD_CAPS = {"head": 560, "contract": 280, "state": 600, "resume": 400,
                   "inbox": 560, "kinds": 300, "health": 320, "trust": 240,
                   "memory": 400, "next": 200}
_WAKE_CARD_ORDER = ("head", "contract", "state", "resume", "inbox", "kinds",
                    "health", "trust", "memory", "next")


def _wake_card_mode(cfg: Cfg, args) -> bool:
    """ADR-005: --intent/--paths imply card even without [core] wake_card;
    wake_card = "always" makes every wake a card. "intent" is documented-
    reserved — identical to the flags (the value exists for future heuristics)."""
    if getattr(args, "intent", None) or getattr(args, "paths", None):
        return True
    return str(cfg.get("core", "wake_card", "off") or "off").strip().lower() == "always"


def _card_path_list(args) -> list[str]:
    """--paths normalized to repo-relative entries (./ and leading / stripped,
    deduped, order kept) — the SCOPE line and the contract/trust scoping read it."""
    raw = getattr(args, "paths", None) or ""
    out: list[str] = []
    for p in raw.split(","):
        p = p.strip().replace("\\", "/")
        while p.startswith("./"):
            p = p[2:]
        p = p.lstrip("/")
        while "//" in p:
            p = p.replace("//", "/")
        if p and p not in out:
            out.append(p)
    return out


def _card_intent_tokens(args) -> set:
    intent = " ".join(str(getattr(args, "intent", "") or "").split())
    return plan_question_tokens(intent) if intent else set()


def _v2_enabled(cfg: Cfg, sec: str) -> bool:
    """`enabled = false` declares a v2 section silently (WP-1 semantics): the
    module is present but its surfaces stay off."""
    return cfg.get(sec, "enabled", True) is not False


def _card_head(cfg: Cfg, args) -> list[str]:
    rc, br, _ = sh_checked(cfg.root, "git", "rev-parse", "--abbrev-ref", "HEAD")
    rc2, head, _ = sh_checked(cfg.root, "git", "rev-parse", "--short", "HEAD")
    br, head = br.strip(), head.strip()
    dirty = -1
    if rc == 0 and rc2 == 0:
        rc3, porc, _ = sh_checked(cfg.root, "git", "status", "--porcelain")
        dirty = len(porc.splitlines()) if rc3 == 0 else -1
    lines = [f"# WAKE {cfg.root.name} @ {br or '-'} {head or '-'} "
             f"({dirty if dirty >= 0 else '?'} dirty) [{', '.join(sorted(cfg.modules))}]"]
    intent = " ".join(str(getattr(args, "intent", "") or "").split())[:120]
    lines.append(f"INTENT: {intent or '-'}")
    plist = _card_path_list(args)
    lines.append(f"SCOPE: {', '.join(plist)[:200] if plist else '-'}")
    st = _structure_allow_line(cfg, plist)
    if st:
        lines.append(st)
    return lines


def _structure_allow_line(cfg: Cfg, plist: list[str]) -> str | None:
    """Matching [structure] allow entries for the declared scope — config data,
    read directly (no WP-3 hook exists for the allow list). An allow path
    matches when it equals, contains, or is contained by a declared path."""
    if "structure" not in cfg.modules or not _v2_enabled(cfg, "structure"):
        return None
    allow = cfg.get("structure", "allow", []) or []
    entries = []
    for a in allow:
        p = a.get("path") if isinstance(a, dict) else None
        if isinstance(p, str) and p.strip():
            entries.append(p.strip().strip("/"))
    if not entries:
        return None

    def _match(ap: str) -> bool:
        if not plist:
            return True
        return any(ap == q or ap.startswith(q + "/") or q.startswith(ap + "/")
                   for q in plist)

    hits = [e for e in entries if _match(e)]
    if not hits:
        return None
    shown = ", ".join(hits[:6]) + (f" +{len(hits) - 6}" if len(hits) > 6 else "")
    return f"STRUCTURE: allow {shown}"[:160]


def _card_contract(cfg: Cfg, args) -> list[str] | None:
    """CONTRACT line — only when [contract] is enabled. Hash via the WP-2
    `contract_hash` hook, protected count from config, unacked diffs via the
    WP-2 `contract_close_findings` hook; every piece degrades independently
    (globals().get, never a crash — merge order among WPs does not matter)."""
    if "contract" not in cfg.modules or not _v2_enabled(cfg, "contract"):
        return None
    parts: list[str] = []
    ch = globals().get("contract_hash")
    if ch is not None:
        try:
            h = str(ch(cfg) or "")[:12]
            if h:
                parts.append(f"hash {h}")
        except Exception:
            pass
    protected = [p.strip() for p in (cfg.get("contract", "protected", []) or [])
                 if isinstance(p, str) and p.strip()]
    scope = _card_path_list(args)
    if scope:
        def _in_scope(pat: str) -> bool:
            p = pat.strip("/")
            return any(p == q or p.startswith(q + "/") or q.startswith(p + "/")
                       for q in scope)
        shown = [p for p in protected if _in_scope(p)]
    else:
        shown = protected
    if protected:
        extra = f" ({', '.join(shown[:4])[:100]})" if scope and shown else ""
        parts.append(f"protected {len(protected)}{extra}")
    cf = globals().get("contract_close_findings")
    if cf is not None:
        try:
            unacked = sum(1 for f in (cf(cfg) or []) if str(f).startswith("E038"))
            parts.append(f"unacked {unacked}")
        except Exception:
            pass
    if not parts:
        return None
    return ["CONTRACT: " + " · ".join(parts)]


def _card_state(cfg: Cfg, itoks: set) -> list[str] | None:
    """STATE <path>:<start>-<end> + intent-ranked bullets — the same first/last
    shape as legacy wake, with the best intent-overlap bullet added when the
    intent names one (§4.2 ranking)."""
    if not cfg.has("state"):
        return None
    lines = read(cfg.path("state")).splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("## ")), 0)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    bullets = [ln for ln in lines[start:end] if ln.startswith("- ")]
    if not bullets:
        return None
    picks: list[str] = []
    seen_b: set[str] = set()

    def _add(b: str) -> None:
        if b not in seen_b:
            seen_b.add(b)
            picks.append(b)

    if itoks:
        best = max(bullets, key=lambda b: len(itoks & plan_question_tokens(b)))
        if itoks & plan_question_tokens(best):
            _add(best)
    _add(bullets[0])
    _add(bullets[-1])
    return [f"STATE {cfg.rel(cfg.path('state'))}:{start + 1}-{end}"] + \
        [_cap_bytes(b, 200) for b in picks]


def _card_resume(cfg: Cfg) -> list[str] | None:
    res = cfg.get("core", "resume")
    if not res:
        return None
    path, _, needle = res.partition("#")
    got = section_by_heading(cfg.root / path,
                             needle or cfg.get("core", "resume_heading", "Resume here"),
                             cfg.get("core", "resume_lines", 30))
    if not got:
        return None
    return [f"RESUME {path}:{got[0]}"] + got[1]


def _card_inbox(cfg: Cfg, args, itoks: set) -> list[str] | None:
    """INBOX @<agent>: <N> new + up to 3 intent-ranked one-line summaries +
    count — the 3-line hard cap is code (§4.2), never config."""
    inbox = _wake_inbox(cfg, args)
    if inbox is None:
        return None
    aid, mine = inbox
    lines = [f"INBOX @{aid}: {len(mine)} new"]
    if mine:
        ranked = sorted(enumerate(mine),
                        key=lambda t: (-len(itoks & plan_question_tokens(t[1])), t[0]))
        lines += [f"- {_feed_summary(l)}" for _i, l in ranked[:3]]
        if len(mine) > 3:
            lines.append(f"(+{len(mine) - 3} more — `genome feed --to {aid}`)")
    return lines


def _card_kinds(cfg: Cfg) -> list[str] | None:
    if not cfg.kinds:
        return None
    return ["KINDS"] + _wake_kind_lines(cfg)


def _card_health(cfg: Cfg) -> list[str]:
    finds, _ = doctor_findings(cfg)
    lint = run_lint(cfg, include_app=False)
    errs = sum(1 for f in lint if f.startswith("E"))
    warns = sum(1 for f in lint if f.startswith("W"))
    return [f"HEALTH  doctor {len(finds)} · lint {errs}E {warns}W · "
            f"app: {cached_app_health(cfg)}"]


def _card_trust(cfg: Cfg, args) -> list[str] | None:
    """TRUST line — only [admit] and only when WP-3's `trust_tier` hook exists
    (globals().get; absent -> section omitted). --paths scopes to claims under
    the declared paths; the hook's dict shape is WP-3's, so extraction is
    tolerant and anything unrecognised degrades to omission."""
    if "admit" not in cfg.modules or not _v2_enabled(cfg, "admit"):
        return None
    tt = globals().get("trust_tier")
    if tt is None:
        return None
    plist = _card_path_list(args)
    targets = plist if plist else ["all"]
    t = {"T0": 0, "T1": 0, "T2": 0, "T3": 0}
    admitted = 0
    answered = False
    try:
        for target in targets:
            res = tt(cfg, target)
            if not isinstance(res, dict):
                continue
            answered = True
            tiers = res.get("tiers") or res.get("counts") or res
            if isinstance(tiers, dict):
                for k in t:
                    v = tiers.get(k)
                    if isinstance(v, int) and not isinstance(v, bool):
                        t[k] += v
                adm = tiers.get("ADMITTED")
                if isinstance(adm, int) and not isinstance(adm, bool):
                    admitted += adm
            adm = res.get("admitted")
            if isinstance(adm, int) and not isinstance(adm, bool):
                admitted += adm
    except Exception:
        return None
    if not answered:
        return None
    return [f"TRUST   T0 {t['T0']} · T1 {t['T1']} · T2 {t['T2']} · T3 {t['T3']} "
            f"· ADMITTED {admitted}"]


def _card_memory(cfg: Cfg) -> list[str] | None:
    """MEMORY section — only [memory] enabled, via the 18n hook. The frozen
    label rides inside the card; the hook returns body text only."""
    mw = globals().get("memory_wake_block")
    if mw is None:
        return None
    try:
        txt = mw(cfg)
    except (Exception, SystemExit):
        txt = None
    if not txt:
        return None
    return ["MEMORY — UNVERIFIED EPISODIC MEMORY (not repo truth)",
            *txt.splitlines()]


def _card_next(cfg: Cfg) -> list[str]:
    return ['NEXT    `genome ask "<question>"` · `genome context "<question>"`']


def wake_card_v2(cfg: Cfg, args) -> str:
    """The Wake Card v2 text form (SA4 §4.1/§4.2). Deterministic: same repo +
    same args -> same card. Sections print only when their source exists —
    the absent-when-empty honesty rule legacy wake already keeps."""
    itoks = _card_intent_tokens(args)
    sections: dict[str, list[str]] = {}
    head = _card_head(cfg, args)
    if head:
        sections["head"] = head
    for name, builder in (("contract", lambda: _card_contract(cfg, args)),
                          ("state", lambda: _card_state(cfg, itoks)),
                          ("resume", lambda: _card_resume(cfg)),
                          ("inbox", lambda: _card_inbox(cfg, args, itoks)),
                          ("kinds", lambda: _card_kinds(cfg)),
                          ("trust", lambda: _card_trust(cfg, args)),
                          ("memory", lambda: _card_memory(cfg))):
        try:
            lines = builder()
        except Exception:
            lines = None
        if lines:
            sections[name] = lines
    sections["health"] = _card_health(cfg)
    sections["next"] = _card_next(cfg)

    caps = dict(_WAKE_CARD_CAPS)
    # overflow pool: 4,800 minus the caps of the sections actually present —
    # absent sections donate their whole cap (§4.2).
    remaining = _WAKE_CARD_CAP - sum(caps[s] for s in sections)
    rendered: dict[str, str] = {}
    for name in _WAKE_CARD_ORDER:
        if name not in sections:
            continue
        cap = caps[name] + (remaining if name in ("state", "resume", "inbox") else 0)
        text = _cap_bytes("\n".join(sections[name]), cap)
        rendered[name] = text
        if name in ("state", "resume", "inbox"):
            used = len(text.encode("utf-8"))
            remaining = max(0, remaining - max(0, used - caps[name]))

    def _assemble() -> str:
        return "\n".join(rendered[n] for n in _WAKE_CARD_ORDER if n in rendered)

    text = _assemble()

    def _over() -> bool:
        return len(text.encode("utf-8")) > _WAKE_CARD_CAP

    # Hard ceiling, enforced last (§4.2): drop MEMORY, then TRUST, then KINDS
    # entirely, then re-truncate STATE then RESUME. The cap arithmetic above
    # already guarantees <=4,800 — this loop is the authoritative audit trail.
    for drop in ("memory", "trust", "kinds"):
        if not _over() or drop not in rendered:
            continue
        del rendered[drop]
        text = _assemble()
    for name in ("state", "resume"):
        if not _over() or name not in rendered:
            continue
        for frac in (0.5, 0.25):
            rendered[name] = _cap_bytes("\n".join(sections[name]),
                                        max(24, int(caps[name] * frac)))
            text = _assemble()
            if not _over():
                break
    if _over():
        text = text.encode("utf-8")[:_WAKE_CARD_CAP].decode("utf-8", errors="ignore")
    return text


def _wake_card_json(cfg: Cfg, args) -> None:
    """`wake --json --intent/--paths`: the same card as one JSON document with
    the budget meta field (§3.6) — stdout stays one parseable object."""
    text = wake_card_v2(cfg, args)
    jprint({"intent": " ".join(str(getattr(args, "intent", "") or "").split()) or None,
            "paths": _card_path_list(args), "card": text,
            "budget": {"chars": len(text), "cap_chars": _WAKE_CARD_CAP,
                       "cap_tokens": _WAKE_CARD_CAP // 4}})


def _worklog_tail(cfg: Cfg, n: int = 20) -> list[str]:
    """The last `n` worklog entries as one-line strings — the MCP `genome_wake`
    tail. Read-only: numbered worklogs read their latest file, file-form
    worklogs read the one append-only file. A repo with no worklog gets []."""
    if worklog_numbered(cfg):
        wf = worklog_files(cfg)
        lines = read(wf[-1]).splitlines() if wf else []
    elif cfg.has("worklog"):
        lines = read(cfg.path("worklog")).splitlines()
    else:
        return []
    entries = [ln for ln in lines if ln.strip().startswith("- ")] or \
        [ln for ln in lines if ln.strip()]
    return [ln.strip()[:400] for ln in entries[-n:]]


def _wake_doc(cfg: Cfg, args=None) -> dict:
    """The one wake document every machine form shares: git identity, health, app cache.
    `args` is the CLI namespace (unused today) or an MCP arguments dict; passing one
    adds `worklog_tail` (last 20 entries) for the retrieval surface."""
    rc, br, _ = sh_checked(cfg.root, "git", "rev-parse", "--abbrev-ref", "HEAD")
    rc2, head, _ = sh_checked(cfg.root, "git", "rev-parse", "--short", "HEAD")
    br, head = br.strip(), head.strip()
    dirty = -1
    if rc == 0 and rc2 == 0:
        rc3, porc, _ = sh_checked(cfg.root, "git", "status", "--porcelain")
        dirty = len(porc.splitlines()) if rc3 == 0 else -1
    finds, _ = doctor_findings(cfg)
    lint = run_lint(cfg, include_app=False)
    errs = sum(1 for f in lint if f.startswith("E"))
    warns = [f for f in lint if f.startswith("W")]
    cached = cached_app_health(cfg)
    doc = {"repo": cfg.root.name, "branch": br, "head": head, "dirty": dirty,
           "modules": sorted(cfg.modules),
           "doctor": [{"code": f[:4], "text": f[5:]} for f in finds[:5]],
           "lint": {"errors": errs, "warnings": len(warns)},
           "app": cached, "git_error": rc != 0 or rc2 != 0}
    d = read_app_cache(cfg)
    if d:
        doc["app_cache"] = {"sha": d.get("sha"), "ok": d.get("ok"), "at": d.get("at")}
    if args is not None:
        doc["worklog_tail"] = _worklog_tail(cfg, 20)
    ext = wake_extensions(cfg)
    if ext:
        doc["extensions"] = ext
    return doc


def _wake_json(cfg: Cfg) -> None:
    """`wake --json`: the machine form only — git identity, health verdicts, app cache."""
    doc = _wake_doc(cfg)
    # ADR-007: under --json the memory probe's only trace is this meta field —
    # a breadcrumb for "the section exists but the probe said nothing", never
    # prose on stdout. Absent entirely on repos without [memory].
    _mw = globals().get("memory_wake_block")
    if _mw is not None and "memory" in cfg.modules:
        try:
            _mt = _mw(cfg)
        except (Exception, SystemExit):
            _mt = None
        doc["memory"] = {"ok": bool(_mt), "chars": len(_mt or "")}
        if _mt:
            doc["memory"]["text"] = _mt
    jprint(doc)


def _wake_compact(cfg: Cfg) -> None:
    """`wake --compact`: the same document as `key=value` lines, no JSON braces."""
    d = _wake_doc(cfg)
    print(f"repo={d['repo']} branch={d['branch'] or '-'} head={d['head'] or '-'} "
          f"dirty={d['dirty']} git_error={int(d['git_error'])}")
    print("modules=" + ",".join(d["modules"]))
    print(f"doctor={len(d['doctor'])} lint_errors={d['lint']['errors']} "
          f"lint_warnings={d['lint']['warnings']}")
    if d.get("app"):
        print(f"app={d['app']}")
    if d.get("app_cache"):
        c = d["app_cache"]
        print(f"app_cache_sha={c.get('sha') or '-'} app_cache_ok={c.get('ok')}")


