# ---------------------------------------------------------------- close

def secret_values(cfg: Cfg) -> list[tuple[str, str]]:
    out = []
    for spec in cfg.get("ops", "secrets", []):
        path, _, key = spec.partition(":")
        p = Path(os.path.expanduser(path))
        p = p if p.is_absolute() else cfg.root / p
        if not p.is_file():
            continue
        if key:
            for ln in read(p).splitlines():
                m = re.match(rf"\s*(?:export\s+)?{re.escape(key)}\s*=\s*(.*)$", ln)
                if m:
                    v = m.group(1).strip()
                    if v[:1] in "'\"" and v.find(v[0], 1) > 0:  # quoted: up to the closing quote
                        v = v[1:v.find(v[0], 1)]
                    else:  # unquoted: an inline ` # comment` is not part of the value
                        v = re.split(r"\s+#", v, maxsplit=1)[0].strip()
                    out.append((spec, v))
        else:
            text = read(p).strip()
            out.append((spec, text))
            out += [(spec, ln.strip()) for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    seen, uniq = set(), []
    for s_, v in out:
        if len(v) >= 6 and v not in seen:
            seen.add(v)
            uniq.append((s_, v))
    return uniq


def secret_hits(cfg: Cfg) -> tuple[int, list[str]]:
    """Staged + unstaged diff, plus every untracked file `close` would name for commit."""
    vals = secret_values(cfg)
    if not vals:
        return 0, []
    if not is_git(cfg):  # no diff to read: scan every file the walk finds
        blob = "".join(read(cfg.root / f) for f in tracked(cfg)
                       if (cfg.root / f).is_file() and (cfg.root / f).stat().st_size < 2_000_000
                       and not any(f == v[0].partition(":")[0] for v in vals))
        return len(vals), [f"{spec}: {blob.count(v)} hit(s)" for spec, v in vals if v in blob]
    diff = sh(cfg.root, "git", "diff", "--cached", timeout=120) + sh(cfg.root, "git", "diff", timeout=120)
    for st, p in changed_paths(cfg):
        f = cfg.root / p
        if st == "??" and f.is_file() and f.stat().st_size < 20_000_000:
            diff += read(f)
    return len(vals), [f"{spec}: {diff.count(v)} hit(s)" for spec, v in vals if v in diff]


def cmd_secrets(args) -> None:
    cfg = find_cfg()
    cfg.need("ops")
    n, hits = secret_hits(cfg)
    if not n:
        print("secrets: no ops.secrets sources configured or readable")
        return
    for h in hits:
        print(f"SECRET IN DIFF — {h}")
    print(f"secrets: {n} source(s), {'HITS — do not commit' if hits else '0 hits'}")
    raise SystemExit(ERR if hits else 0)


def emit_all(cfg: Cfg) -> list[str]:
    changed = emit_records(cfg) if "records" in cfg.modules else []
    if worklog_numbered(cfg) and emit_worklog_index(cfg):
        changed.append(cfg.rel(worklog_index(cfg)))
    changed += emit_ledger_tocs(cfg)
    changed += emit_outline(cfg) if "outline" in cfg.modules else []
    # drop before write: a removed view's zone is removed, not left behind for a reader to trust
    dropped = drop_orphan_zones(cfg)
    return dropped + changed + (emit_views(cfg) if cfg.views else []) + emit_status(cfg)


def cmd_emit(args) -> None:
    ch = emit_all(find_cfg())
    print(f"emitted: {', '.join(ch)}" if ch else "zones already current")


def collapse_paths(files: list[str], excluded: list[str], prefix: str = "") -> list[str]:
    """A directory stands for its files when three or more changed under it and none of them is left out."""
    by: dict[str | None, list[str]] = {}
    for f in files:
        head, sep, _ = f[len(prefix):].partition("/")
        by.setdefault(head if sep else None, []).append(f)
    out: list[str] = []
    for head, fs in by.items():
        d = f"{prefix}{head}/"
        if head is None or len(fs) < 3:
            out += fs
        elif not any(e.startswith(d) for e in excluded):
            out.append(d)
        else:
            out += collapse_paths(fs, excluded, d)
    return out


def _worklog_gained(cfg: Cfg, entries: list[str]) -> bool:
    """Did THIS session actually write a worklog entry?

    A changed path is not a written entry. Measured 2026-12-02 on a fresh
    `genome init`: the path list holds the worklog because the scaffold CREATED
    it, so the old `bool(entries)` tick printed `[x] worklog entry written` while
    the file was still the three-line template (`WORKLOG_TPL`) the tool itself
    wrote. For a file-form worklog the question is the file's own diff, and
    for a dir-form one it is whether a new entry file (not the placeholder)
    appeared — measured 2026-12-03 returning None there, so every numbered-form
    repo's checklist printed the `[ ? ]` of a check that had never been made.
    """
    if not entries:
        return False
    wl = str(cfg.path("worklog"))
    if wl.endswith(".md"):
        f = cfg.root / wl
        if not f.exists():
            return False
        d = sh(cfg.root, "git", "diff", "HEAD", "--", wl, timeout=60) + sh(cfg.root, "git", "diff", "--cached", "--", wl, timeout=60)
        if any(l.startswith("+") and not l.startswith("+++") for l in d.splitlines()):
            return True
        # untracked: content beyond the template the scaffold wrote
        body = f.read_text()
        return bool(body.strip()) and "Append-only:" not in body.splitlines()[0]
    # dir-form (numbered): the caller already computed this session's changed paths under
    # the worklog, with the re-emitted index and renames excluded, so anything left IS a
    # new entry — except an empty directory's placeholder, which is not an entry.
    # Measured 2026-12-03: the function fell through here returning None, so the checklist
    # printed `[ ? ] worklog entry written` on every numbered-form repo — the one form whose
    # entries are the most obviously countable.
    d = Path(wl)
    if not d.is_dir():
        return False
    return bool([p for p in entries if Path(p).name != ".gitkeep"])


def _close_argv(value) -> list[str] | None:
    """A `core.emitters`/`core.gate` value as argv — never a shell string.

    The v2 form is an argv array (`[["cmd", "arg"], ...]` or a flat
    `["cmd", "arg"]`); a legacy string entry is `shlex.split`. Anything else —
    a scalar, an unbalanced quote — is not runnable and returns None so the
    caller flags E040 instead of crashing or, worse, re-introducing `shell=True`.
    """
    if isinstance(value, (list, tuple)):
        if value and all(isinstance(x, str) for x in value):
            return list(value)
        return None
    if not isinstance(value, str):
        return None
    try:
        return shlex.split(value)
    except ValueError:
        return None


def _close_noop(argv: list[str]) -> bool:
    """A declared command that gates nothing: `true`, `:`, `exit 0` and argv forms."""
    if not argv or argv[0] in ("true", ":"):
        return True
    return argv[0] == "exit" and (len(argv) == 1 or argv[1] == "0")


def cmd_close(args) -> None:
    """Mechanical iteration close: emit, lint, secrets, gate; print the judgement left."""
    cfg = find_cfg()
    _inject(cfg, "close", "close iteration wrap up", stream=sys.stderr if getattr(args, "json", False) else None)
    red = False
    findings = run_lint(cfg) if "records" in cfg.modules else []
    unapplied = [f for f in findings if f.startswith("W013")]
    if unapplied and not getattr(args, "allow_unapplied", False):
        # `logged != adopted`. A ruling recorded without an owner it amends is
        # invisible to every later session, so closing over one publishes a decision
        # nobody acts on. 2026-12-02, Walkthrough 3: close printed `green`, exit 0.
        red = True
        print("cannot close: a ruling is logged but not applied")
        for f in unapplied:
            print("  " + f)
        print("  fix: `genome q apply <QID> --applied <owner path>`, or --allow-unapplied to close anyway")
    if cfg.get("card", "privacy") == "local" and is_git(cfg) and sh(cfg.root, "git", "remote").strip():
        die("privacy = \"local\" and this repo has a git remote: subjective data never leaves the machine. "
            "Remove the remote (`git remote remove <name>`) or change [card] privacy deliberately.", ERR)
    changed = emit_all(cfg)
    extra: list[str] = []  # close-time E040 config findings, merged into the lint stream
    for cmd in cfg.get("core", "emitters", []):
        argv = _close_argv(cmd)
        if argv is None:
            extra.append(f"E040 core.emitters entry {cmd!r} is not runnable argv "
                         "(an argv array or a plain command string — never a shell string)")
            continue
        if _close_noop(argv):
            extra.append(f"E040 core.emitters entry {shlex.join(argv)!r} is a no-op — "
                         "it gates nothing; declare a real command or remove it")
            continue
        try:
            r = subprocess.run(argv, shell=False, cwd=cfg.root, capture_output=True, text=True)
        except OSError as e:
            # a declared emitter that cannot even launch (missing binary,
            # permission denied) is a config defect — E040, never a traceback
            # that kills close before lint runs
            extra.append(f"E040 core.emitters entry {shlex.join(argv)!r} failed "
                         f"to launch: {argv[0]}: {e}")
            continue
        print(f"emit   {shlex.join(argv)}: {'ok' if r.returncode == 0 else 'FAILED'}")
        red |= r.returncode != 0
    # `core.gate` is argv under the same contract as emitters. Resolved here, before
    # lint runs, so a malformed or no-op gate lands in the lint stream as E040 —
    # even under --no-gate, because a declared gate that gates nothing is a config
    # defect, not a skipped step. An EMPTY gate is the scaffold default and means
    # "no gate", so only a non-blank declaration is validated.
    gate_raw = cfg.get("core", "gate")
    gate_argv: list[str] | None = None
    if gate_raw is not None and str(gate_raw).strip():
        gate_argv = _close_argv(gate_raw)
        if gate_argv is None:
            extra.append(f"E040 core.gate {gate_raw!r} is not runnable argv "
                         "(an argv array or a plain command string — never a shell string)")
        elif _close_noop(gate_argv):
            extra.append(f"E040 core.gate {gate_raw!r} is a no-op — `true`/`:`/`exit 0` gate nothing")
    if changed:
        print(f"emit   genome zones refreshed: {', '.join(changed)}")
    lint = run_lint(cfg)
    _cf = globals().get("contract_close_findings")
    if _cf is not None:
        # WP-2's contract module returns lint-coded findings. The unacked
        # protected-diff class MUST be emitted as `E038 ...` so close can apply
        # the mode policy (ADR-001): mode=enforce with no --allow-unacked keeps
        # it an error; warn/ci, or the deliberate flag, downgrades it to a
        # printed advisory instead of a red close.
        _cmode = str(cfg.get("contract", "mode", "warn") or "warn")
        _gate_unacked = _cmode == "enforce" and not getattr(args, "allow_unacked", False)
        for _f in (_cf(cfg) or []):
            if str(_f).startswith("E038") and not _gate_unacked:
                print(f"advisory {_f}")
            else:
                lint.append(_f)
    lint += extra
    errs = [f for f in lint if f.startswith("E")]
    warns = [f for f in lint if f.startswith("W")]
    infos = [f for f in lint if f.startswith("I")]
    counts = [f"{len(errs)} error(s)"]
    if warns:
        counts.append(f"{len(warns)} warning(s)")
    if infos:
        counts.append(f"{len(infos)} info")
    print(f"lint   {', '.join(counts)}")
    for f in errs[:20]:
        print(f"       {f}")
    _acs = globals().get("admit_close_summary")
    if _acs is not None:
        _line = _acs(cfg)
        if _line:
            print(f"admit  {_line}")
    _mcb = globals().get("memory_close_block")
    if _mcb is not None:
        _block = _mcb(cfg)
        if _block:
            print(_block)
    # The cache `wake` reads for its [app] verdict: this command ran the build/test
    # phases for real, so it is the one that may name the verdict for them.
    if "integrity" in cfg.modules:
        write_app_cache(cfg, lint, head_sha(cfg))
    red |= bool(errs)
    manuals = list(manual_docs(cfg))  # the judgement the drift check cannot make: did this change alter a manual?
    if manuals:
        print(f"judge  {len(manuals)} manual(s) declare covers: did this change alter one? If so, review it, then `genome verify <manual> --reviewed`")
    if not is_git(cfg):
        print("git    not a git repo — the secret scan reads every file, and no commit list can be named")
    if "ops" in cfg.modules:
        n, hits = secret_hits(cfg)
        print(f"secret {n} source(s), {len(hits)} hit(s)" + (" — " + "; ".join(hits) if hits else ""))
        red |= bool(hits)
    if gate_argv and not args.no_gate:
        try:
            r = subprocess.run(gate_argv, shell=False, cwd=cfg.root, capture_output=True, text=True)
        except OSError as e:
            print(f"gate   `{shlex.join(gate_argv)}`: FAILED to launch: {gate_argv[0]}: {e}")
            red = True
        else:
            tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
            print(f"gate   `{shlex.join(gate_argv)}`: {'ok' if r.returncode == 0 else 'FAILED'}" + ("".join(f"\n       {t}" for t in tail)))
            red |= r.returncode != 0
    if cfg.get("card", "privacy") == "local":
        print("privacy local: no card or federation; the paths below hold private data, so commit them only to a repo that stays private")
    paths = [p for _, p in changed_paths(cfg)]
    never = cfg.get("core", "never_commit", [])
    never = list(never) + ["**/*.genome-lock", ".genome/**", "**/*.genome-tmp"]
    staged_gone = {p for st, p in changed_paths(cfg) if st == "D "}  # `git add` on it fails the whole line
    named = [p for p in paths if not any(gmatch(p, g, cfg) for g in never) and not p.startswith(".genome/")
             and p not in staged_gone]
    # a path the layout check rejects is never named for commit: the tooling
    # must not produce the litter it is reporting
    misplaced = set(misplaced_paths(cfg))
    named = [p for p in named if p not in misplaced]
    print("\njudgement ([x] checked here, [?] yours to confirm):")
    checks = []
    if cfg.has("state"):
        sp = cfg.root / cfg.paths["state"]
        checks.append(("state updated", cfg.paths["state"] in paths and "— (date)" not in (read(sp) if sp.is_file() else "")))  # the empty template is not an update
    wl = cfg.paths["worklog"].rstrip("/")
    wl_index = cfg.rel(worklog_index(cfg)) if worklog_numbered(cfg) else None  # a re-emitted index is not an entry
    status = dict((p, st) for st, p in changed_paths(cfg))
    entries = [p for p in paths if p.startswith(wl) and p != wl_index and not status.get(p, " ").startswith("R")
               and Path(p).name != ".gitkeep"]
    # A `.gitkeep` is an empty directory's placeholder, not an entry. Measured 2026-12-02
    # on a fresh `genome init`: `close` ticked `[x] worklog entry written` while the
    # worklog was still `genome init`'s three-line template, so the checklist told a
    # session its iteration was logged when nothing had been written.
    checks.append(("worklog entry written", _worklog_gained(cfg, entries)))  # a renamed old entry is not this session's entry
    rec_dirs = [cfg.rel(d).rstrip("/") for r in ("decisions", "regressions")
                for d in cfg.record_dirs(r)] if "records" in cfg.modules else []
    # `.gitkeep` and a record's empty scaffolding are not records: counting them made the
    # checklist claim "records changed (2)" on a repo whose only change was the scaffold.
    touched = [p for p in paths if any(p.startswith(d) for d in rec_dirs) and p != ".gitkeep"
               and Path(p).name != ".gitkeep" and (cfg.root / p).suffix == ".md"]
    if touched:
        ids = [r["id"] for p in touched if (cfg.root / p).is_file() and (r := parse_record(cfg, cfg.root / p))]
        text = "\n".join(read(cfg.root / e) for e in entries)
        missing = [i for i in ids if not re.search(rf"\b{re.escape(i)}\b", text)]
        checks.append((f"records changed ({len(touched)}) are cited in the worklog"
                       + (f" — not cited: {', '.join(missing)}" if missing else ""), bool(entries) and not missing))
    for item in cfg.get("core", "checklist", []):
        checks.append((item, None))
    if cfg.has("asks"):
        # An open ask is the operator's, not the session's — it cannot be ticked, but a
        # close that never names it lets W014's question sit invisible (measured
        # 2026-12-04: Q1 open 33 days while every close printed green). `[?]` is the
        # honest mark: yours to answer, not yours to fix.
        open_asks = [r[0] for r in rows(cfg.path("asks")) if len(r) > 2 and r[2] == "open"]
        if open_asks:
            checks.append((f"open asks awaiting the operator: {', '.join(open_asks)}", None))
    for text, ok in checks:
        print(f"  [{'x' if ok else ' ' if ok is False else '?'}] {text}")
    if misplaced:
        print("\nnot committed — these are in no role's location:")
        for p in sorted(misplaced):
            print(f"  {p}")
        print("  move it, or give it a role, then run close again")
    if named:
        shown = collapse_paths(named, [p for p in paths if p not in named]) if len(named) > 12 else named
        print("\ncommit named paths:\n  git add -- " + " ".join(shlex.quote(p) for p in shown))
    skipped = len(paths) - len(named)
    if skipped:
        print(f"  ({skipped} path(s) left out by core.never_commit)")
    print(f"\nclose: {'RED — fix before commit' if red else 'green'}")
    if getattr(args, "json", False):
        # One document for the caller that runs close in a pipeline. Measured 2026-12-02:
        # `close` had no `--json`, so an agent had to parse the checklist prose to learn the
        # verdict, and the same numbers were already computed here.
        jprint({"red": red, "errors": [f[5:] for f in errs[:20]], "warnings": len(warns),
               "unapplied": [f[5:] for f in unapplied], "named": named, "misplaced": sorted(misplaced),
               "checks": [{"check": t, "ok": ok} for t, ok in checks],
               "exit_code": ERR if red else 0})
    raise SystemExit(ERR if red else 0)


