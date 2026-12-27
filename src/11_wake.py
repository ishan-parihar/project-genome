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


def cmd_wake(args) -> None:
    """One call, a few kB: everything a resuming agent needs, and where to read next."""
    if getattr(args, "write", False):  # the handoff zone lives here now; `handoff` is its alias
        return cmd_handoff(args)
    cfg = find_cfg()
    _inject(cfg, "wake", "orientation resume state next step", stream=sys.stderr)
    if getattr(args, "json", False):
        # The whole wake document as one line an agent can parse, and NOTHING else on
        # stdout. Measured 2026-12-03: `--json` was registered at src/19_main.py but
        # cmd_wake printed the text form first and appended the JSON at the end, so
        # `json.loads(stdout)` raised on line 1 — the plan's W3-3 gate failed and every
        # `wake --json | jq` consumer got the 31-line human dump piped to jq. Compute first,
        # print once. The text form stays the default: wake is read by humans first.
        return _wake_json(cfg)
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
    if "agents" in cfg.modules and (cfg.has("feed") or cfg.coord(cfg.path("feed")).exists()):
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
        print(f"\n## INBOX  @{aid}: {len(mine)} new")
        print("\n".join(mine[-8:]))
        ids = re.findall(r"\*\*\[(F\d{4,})\]", read(feed))
        if ids:
            seen_f.parent.mkdir(exist_ok=True)
            seen_f.write_text(ids[-1])
    if cfg.kinds:  # one line per kind: counts per state, generated and never hand-kept
        ents, _ = load_entities(cfg)
        print("\n## KINDS")
        none = []
        for name, k in kind_specs(cfg).items():
            by: dict[str, int] = {}
            for e in ents.values():
                if e["kind"] == name:
                    by[e["state"]] = by.get(e["state"], 0) + 1
            if by:
                parts = ", ".join(f"{s} {n}" for s, n in by.items() if s)  # a kind without states has only a count
                print(f"- {name}: {sum(by.values())}" + (f" ({parts})" if parts else ""))
            else:
                none.append(name)
        if none:
            print("- none yet: " + ", ".join(none))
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
    print("\nNext: `genome ask \"<question>\"` → the owning section; `genome context \"<question>\"` → the "
          "owning sections AND their text, up to core.context_bytes.")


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
    jprint(_wake_doc(cfg))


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


