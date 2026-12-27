# ---------------------------------------------------------------- research commands

def figure_hits(cfg: Cfg, value: str) -> list[str]:
    out = sh(cfg.root, "git", "grep", "-n", "-F", "-e", value, "--").splitlines()
    if not out and not sh(cfg.root, "git", "rev-parse", "HEAD").strip():
        out = [f"{cfg.rel(p)}:{n}:{ln}" for p in cfg.root.rglob("*.md")
               for n, ln in enumerate(read(p).splitlines(), 1) if value in ln]
    ev = cfg.paths["evidence"].rstrip("/") + "/"
    return [h for h in out if not is_archived(cfg, h.split(":", 1)[0]) and not h.startswith(ev)]


def cmd_figure(args) -> None:
    cfg = find_cfg()
    cfg.need("research")
    hits = figure_hits(cfg, args.value)
    for h in hits:
        print(h[:200])
    print(f"figure `{args.value}`: {len(hits)} live occurrence(s) (archive and evidence store excluded)")


def cmd_quarantine(args) -> None:
    cfg = find_cfg()
    cfg.need("research")
    p = cfg.require("quarantine", "genome quarantine")
    with Guarded(p):
        append_row(p, [" ".join(f"`{f}`" for f in args.figures), args.where or "—", args.why, args.by or "—", today()],
                   QUAR_TPL)
    hist = [cfg.paths[r].rstrip("/") + ("/" if cfg.path(r).is_dir() else "") for r in APPEND_ONLY
            if cfg.form(r)[0] == "file"]
    live, past = {}, set()
    for f in args.figures:
        for h in figure_hits(cfg, f):
            loc = h.split(":", 2)
            if loc[0] == cfg.paths["quarantine"]:
                continue
            if any(loc[0] == x or (x.endswith("/") and loc[0].startswith(x)) for x in hist):
                past.add(loc[0])  # append-only history keeps what it said; the quarantine row is the correction
            else:
                live.setdefault(":".join(loc[:2]), h)
    print(f"quarantined {len(args.figures)} figure(s); strike {len(live)} live occurrence(s) now:")
    for h in live.values():
        print(f"  {h[:180]}")
    if past:
        print(f"  ({len(past)} append-only history file(s) also quote them; leave those as written)")


def cmd_hyp(args) -> None:
    cfg = find_cfg()
    _inject(cfg, "hyp", " ".join(getattr(args, "text", []) or getattr(args, "id", "") or []),
            stream=sys.stderr if getattr(args, "json", False) else None)
    cfg.need("research")
    p = cfg.require("hypotheses", "genome hyp")
    prefix = cfg.get("research", "hyp_prefix", "H")
    if not p.exists():
        atomic_write(p, HYP_TPL)
    if args.hyp_cmd == "add":
        text = " ".join([args.id or ""] + args.text).strip() or die("hyp add needs the hypothesis text")
        _r = check_rules(cfg, "hyp.add", text)
        if _r:
            die("\n".join(_r))
        with Guarded(p):
            reg = Register(cfg, "hypotheses")
            hid, row = reg.next_id(prefix), ["—"] * len(reg.header)
            row[0] = hid
            for name, val in (("status", "open"), ("text", text)):
                k = reg.col(name)
                if k is None:
                    die(f"the hypotheses register has no `{name}` column ({' | '.join(reg.header)})")
                row[k] = val
            reg.write(None, row)
        print(f"{hid} open")
    elif args.hyp_cmd == "verdict":
        vocab = hyp_vocab(cfg)
        if args.status is None and args.text and args.text[0] in vocab:  # `hyp verdict H3 rejected …`
            args.status = args.text[0]
        if args.status not in vocab:
            die(f"status must be one of {vocab}")
        if args.status in HYP_TERMINAL and not (args.evidence and (cfg.root / args.evidence).exists()):
            die(f"{args.status} needs --evidence <existing path>: a verdict without its measurement is unfalsifiable")
        if args.status == "rejected" and not args.reopen and Register(cfg, "hypotheses").col("reopen") is not None:
            die("rejected needs --reopen \"<the new evidence that would re-open it>\"")
        with Guarded(p):
            reg = Register(cfg, "hypotheses")
            i, r = reg.find(args.id) or die(f"no hypothesis `{args.id}`")
            r += ["—"] * (len(reg.header) - len(r))
            r[reg.col("status")] = args.status
            k = reg.col("evidence")
            if args.evidence and k is not None:  # appended: an earlier verdict's evidence stays readable
                stamp = f"[{today()}] `{args.evidence}`" + (f" — {args.note}" if args.note else "")
                r[k] = stamp if r[k] in ("", "—") else f"{r[k]} · {stamp}"
            k = reg.col("reopen")
            if args.reopen:
                if k is None:
                    die("the hypotheses register has no re-open column; put the condition in --note")
                r[k] = args.reopen
            reg.write(i, r)
        print(f"{args.id} → {args.status}")
    else:
        reg = Register(cfg, "hypotheses")
        for r in reg.rows:
            if not args.open or status_word(reg.get(r, "status")) in ("open", "testing"):
                print(" | ".join(r))


RESULTS_RE = re.compile(rb"^#{1,6}[ \t]*(results|verdict)\b", re.I | re.M)


def spec_hashes(data: bytes) -> tuple[str, str]:
    """(spec part, whole file). The spec part ends at the first `## Results` / `## Verdict` heading, so the run's
    results can be appended to the frozen spec; the whole-file hash keeps earlier freezes valid."""
    m = RESULTS_RE.search(data)
    part = (data[:m.start()] if m else data).rstrip()  # the blank line before an appended heading is not the spec
    return hashlib.sha256(part).hexdigest()[:16], hashlib.sha256(data).hexdigest()[:16]


def cmd_prereg(args) -> None:
    cfg = find_cfg()
    _inject(cfg, "prereg", " ".join(getattr(args, "text", []) or []),
            stream=sys.stderr if getattr(args, "json", False) else None)
    cfg.need("research")
    p = cfg.require("prereg", "genome prereg")
    if args.pr_cmd == "freeze":
        spec = cfg.root / args.spec
        if spec.is_file():
            _r = check_rules(cfg, "prereg.freeze", spec.read_text(errors="replace"))
            if _r:
                die("\n".join(_r))
        if not spec.is_file():
            die(f"no spec file {args.spec}")
        prior = [r for r in rows(p) if len(r) > 1 and r[1].strip("`") == cfg.rel(spec)]
        if prior and not args.reason:
            die("this spec is already frozen; re-freezing a pre-registration needs --reason (it is visible forever)")
        if args.at:  # backfill: freeze the spec as it was committed, then lint proves it has not moved since
            data = subprocess.run(["git", "show", f"{args.at}:{cfg.rel(spec)}"], cwd=cfg.root,
                                  capture_output=True).stdout or die(f"{cfg.rel(spec)} is not in commit {args.at}")
            head = sh(cfg.root, "git", "rev-parse", "--short", args.at).strip()
        else:
            data, head = spec.read_bytes(), sh(cfg.root, "git", "rev-parse", "--short", "HEAD").strip() or "—"
        sha = spec_hashes(data)[0]
        if sha != spec_hashes(spec.read_bytes())[0]:
            die(f"the spec part of {cfg.rel(spec)} changed after {args.at}: freeze it at the commit that holds its "
                "current text, or record the change with --reason")
        with Guarded(p):
            append_row(p, [today(), f"`{cfg.rel(spec)}`", f"`{sha}`", head, args.reason or args.note or "—"], PREREG_TPL)
        print(f"frozen {cfg.rel(spec)} sha {sha} at {head} — run the confirmatory test only after this commit")
    else:
        bad = [e for e in lint_research(cfg) if e.startswith("E203")]
        print("\n".join(bad) or "prereg: every frozen spec is unchanged")
        raise SystemExit(ERR if bad else 0)




NO_RESULTS = re.compile(r"^no (trials|results|papers|matches|data)\b", re.I)


def sourcehound(argv: list[str]) -> tuple[int, str]:
    """(returncode, stdout+stderr) from the `sourcehound` CLI — the only literature bridge this
    process has. It is a separate binary, not an MCP server, so the fork is a subprocess."""
    exe = shutil.which("sourcehound")
    if not exe:
        return 127, "sourcehound is not on PATH"
    try:
        r = subprocess.run([exe, *argv, "--format", "json"], capture_output=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    return r.returncode, (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")


def probe(out: tuple[int, str], key: str) -> tuple[int | None, str]:
    """(hit count or None if the leg did not answer, one-line summary) from a sourcehound call.

    A non-zero exit or unparseable body is None, not 0: `0 hits` is a measurement and `could
    not ask` is a failure, and collapsing them is the exact defect this command exists to fix.
    """
    rc, body = out
    if rc == 0:
        d = decode_json(body)
        if d is None:
            return None, f"FAILED (unparseable response) — {body.strip()[:120]}"
        n = d.get(key)
        if not isinstance(n, int):
            return None, f"FAILED (no `{key}` in response) — {sorted(d)[:6]}"
        return (0, "0 hits") if n == 0 else (n, f"{n} candidate hit(s) — read each one before "
                                             f"recording any as on-target")
    # sourcehound reports an upstream miss as a non-zero exit with a structured `error`, so the
    # exit code alone cannot tell "the database said no" from "the database was never asked".
    m = re.search(r'"error"\s*:\s*"([^"]*)"', body)
    if m:
        msg = m.group(1)
        return (0, f"0 hits (upstream: {msg})") if NO_RESULTS.match(msg) else (None, f"FAILED (upstream) — {msg[:120]}")
    return None, f"FAILED (exit {rc}) — {body.strip()[:120]}"


def decode_json(body: str) -> dict | None:
    """The first JSON object in a sourcehound reply, or None. The CLI appends a one-line human
    hint after the payload, which is valid for a terminal and invalid for `json.loads`."""
    i = body.find("{")
    if i < 0:
        return None
    try:
        d, _ = json.JSONDecoder().raw_decode(body[i:])
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


def cmd_falsify(args) -> None:
    """Build a step-9b disconfirmation query from a hypothesis's `bridges` concepts.

    A hypothesis is only falsifiable if something could show it is wrong. This assembles the
    query from the concept ids the hypothesis bridges, so the search is derived from the graph
    rather than typed by hand, and records it as a `search` row the novelty gate can read.
    """
    cfg = find_cfg()
    ents, _ = load_entities(cfg)
    e = ents.get(args.id)
    if e is None:
        die(f"no entity `{args.id}`")
    if e["kind"] != "hypothesis":
        die(f"`{args.id}` is a {e['kind']}, not a hypothesis")
    terms = []
    for t in e["rels"].get("bridges", []):
        te = ents.get(t)
        if te:
            terms.append(te.get("title") or te["fields"].get("title") or t)
    if not terms:
        die(f"`{args.id}` bridges no concept: `genome link {args.id} bridges CO-nnn` first")
    q = " AND ".join(terms[:3])
    print(f"falsify {args.id}")
    print(f"  query: {q}")
    # The falsification search is the load-bearing step, so this command RUNS it against
    # every reachable source rather than printing the command and hoping the operator does:
    # a falsify that silently answers "none found" is a certificate that nothing exists when
    # it is only a certificate that one database was consulted. Each leg reports separately
    # so a leg that could not run is visible instead of looking like zero hits.
    legs = [("ClinicalTrials.gov", ["call", "data.query", json.dumps({"dataset": "trials", "query": q})], "total", ""),
            ("papers (arXiv + PubMed)", ["call", "papers.search",
                                         json.dumps({"query": q, "limit": 20})], "total",
             "— one shared backend, not the whole literature: treat a 0 here as unsearched, not as absent")]
    seen, ran = 0, []
    for name, argv, key, caveat in legs:
        hits, note = probe(sourcehound(argv), key)
        print(f"  {name}: {note}{' ' + caveat if caveat else ''}")
        if hits is None:
            continue
        seen += hits
        ran.append(name)
    # A leg that never ran is not a leg that found nothing. Say which legs answered, so the
    # operator can see the search's actual coverage instead of reading `hits=0` as a result.
    if not ran:
        print("  NO LEG ANSWERED — this is not evidence of absence; run the search yourself")
    print(f"  then:  genome new search --title \"falsify {args.id}\" --set database=<covered above> "
          f"--set query=\"{q}\" --set executed={'yes' if ran else 'no'} --set hits={seen if ran else 0} "
          f"--set on_target=<n you verified by reading each hit>")
    print(f"         genome link {args.id} tested_by SR-nnnn")
