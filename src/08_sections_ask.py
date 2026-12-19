import sys
# ---------------------------------------------------------------- sections / ask

LEDGER_ENTRY_RE = re.compile(r"^- \*\*(?P<id>\[[A-Za-z]?\d+\])?\**\s*"
                             r"(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}|"
                             r"\d{4}-\d{2}-\d{2})(?P<rest>.*)")
LEDGER_AGENT_RE = re.compile(r"\s*·\s*`(?P<agent>[^`]+)`")


def ledger_toc(cfg: Cfg) -> list[tuple[Path, str]]:
    """(file, zone name) for each append-only ledger whose table of contents is DERIVED.

    An append-only ledger is the one kind of doc a hand-written TOC cannot serve:
    every entry adds a line, so a manual contents block is stale the moment the
    next `genome log` runs, and a stale TOC is worse than none because a reader
    trusts it. `core.ledger_tocs` names the files; `genome emit` regenerates each
    zone from the entries themselves, so the contents cannot drift from the log.
    """
    out = []
    for rel in cfg.get("core", "ledger_tocs", []):
        p = cfg.root / rel
        if p.is_file():
            out.append((p, f"ledger-toc:{rel}"))
    return out


def render_ledger_toc(cfg: Cfg, path: Path) -> str:
    """One row per entry: when, its feed id (feed only), the agent, and its subject.

    The subject is the entry's own first clause. Both ledgers write
    `- **<ts>** · `<agent>` — <subject>: <body>`, so the text before the first
    `: ` after the em dash is the unit of work's name. A reader scanning for a
    session needs the date and the subject, never the body — which is what
    `genome ask` is for.
    """
    rows = []
    for ln in read(path).splitlines():
        m = LEDGER_ENTRY_RE.match(ln)
        if not m:
            continue
        rest = m.group("rest").lstrip("*")  # the `**` that closes the bold timestamp
        who = LEDGER_AGENT_RE.match(rest)
        clause = rest.split(" — ", 1)[1] if " — " in rest else rest
        subj = " ".join(clause.split(": ", 1)[0].split())[:110]
        fed = m.group("id").strip("[]") if m.group("id") else "—"
        rows.append(f"| `{m.group('ts')}` | {fed} "
                    f"| {('`' + who.group('agent') + '`') if who else '—'} | {subj} |")
    return "\n".join(["| When | Id | Agent | Entry |", "|---|---|---|---|"] + rows) + "\n"


def emit_ledger_tocs(cfg: Cfg) -> list[str]:
    """Regenerate every configured ledger's TOC zone. Returns the paths that moved."""
    changed = []
    for p, name in ledger_toc(cfg):
        if write_zone(p, name, render_ledger_toc(cfg, p)):
            changed.append(cfg.rel(p))
    return changed


def sections(path: Path) -> list[tuple[str, int, int, str]]:
    """(heading, start, end, body) per markdown section; code fences respected, generated zone bodies blanked."""
    return md_sections(blank_zones(read(path)), path.name)


def stem(t: str) -> str:
    """Crude suffix folding so quote/quoted/quotes and figure/figures meet."""
    for suf in ("ations", "ation", "ances", "ance", "ences", "ence", "ings", "ing", "ies", "ied", "ed", "es", "s"):
        if len(t) >= len(suf) + 3 and t.endswith(suf):  # adding → add, quoted → quot
            t = t[:-len(suf)] + ("y" if suf in ("ies", "ied") else "")
            break
    return t[:-1] if len(t) > 4 and t.endswith("e") else t


def toks(s: str) -> set[str]:
    """Words of a name, camelCase and snake_case split: `check_code_frontier` is three
    words, and `architecture.md` is one word — not a word with a file extension glued
    to it. The extension matters for nothing but stating what the file is, and keeping
    it meant a path-subject check could never fire: `toks("ARCHITECTURE.md")` was
    {'architecture.md'}, which no query about architecture contains. Measured
    2026-12-02, while fixing a rank that put a worklog diary above the architecture doc.
    """
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.-]*", s)
    out = set()
    for w in words:
        out |= {p for p in w.split(".") if p}
        # camelCase and PascalCase are two words in English and one token in this regex
        parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z]+|[a-z]+|\d+", w)
        if len(parts) > 1:
            out |= set(parts)
    return {stem(t.lower().strip(".-_")) for t in out
            if len(t) >= 3 or re.search(r"\d", t) and re.search(r"[A-Za-z]", t) or len(t) == 2 and t.isalpha() and t.isupper()} - STOP


def chunks(path: Path) -> list[tuple[str, int, int, str]]:
    """Sections, with long ones split at bold lead lines (or every 25 lines), so
    `ask` can point at a narrow line range instead of a 200-line section."""
    out = []
    for h, a, b, body in sections(path):
        lines = body.splitlines()
        if len(lines) <= 30:
            out.append((h, a, b, body))
            continue
        cand = [i for i, ln in enumerate(lines) if i and re.match(r"\s*(?:[-*]\s+)?\*\*[^*]{3,}\*\*", ln)]
        cand = sorted(set(cand + list(range(25, len(lines), 25))))
        cuts = [0]
        for c in cand:  # a lead line with its first sub-points: never a one-line hit
            if c - cuts[-1] >= MIN_CHUNK:
                cuts.append(c)
        bold = set(cand) - set(range(25, len(lines), 25))
        for i, c in enumerate(cuts):
            e = cuts[i + 1] if i + 1 < len(cuts) else len(lines)
            if not "".join(lines[c:e]).strip():
                continue  # a blanked zone
            # every lead merged into this chunk keeps its lead weight, not only the first
            leads = [lines[j].strip().strip("-* ")[:60] for j in range(c, e) if j in bold or (j == c and c)]
            lead = " · ".join(leads)
            out.append((f"{h} › {lead}" if lead else h, a + c, a + e - 1, "\n".join(lines[c:e])))
    return out


def listed_docs(cfg: Cfg) -> list[Path]:
    """Docs the ownership map (or the agent contract) points at."""
    out: dict[Path, Path] = {}
    for role in ("ownership_map", "agents", "entry"):
        if cfg.has(role):
            for _, t in pointers(read(cfg.path(role)), set()):
                p = cfg.root / t
                if p.is_file() and p.suffix == ".md":
                    out.setdefault(p.resolve(), p)
    return list(out.values())


def archive_corpus(cfg: Cfg) -> list[Path]:
    """Archived markdown files, returned ONLY when the caller passes `--include-archive`."""
    roots = [cfg.path("archive")]
    t_arch = getattr(cfg, "typology", {}).get("archive_dir")
    if isinstance(t_arch, str) and t_arch.strip():
        roots.append(cfg.root / t_arch.strip().strip("/"))
    seen, out = set(), []
    for base in roots:
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.md")):
            k = f.resolve()
            if k not in seen and f.is_file() and f.stat().st_size < 1_500_000:
                seen.add(k)
                out.append(f)
    return out


def corpus(cfg: Cfg, *, include_archive: bool = False) -> list[Path]:
    """Every live doc `ask` may answer from.

    The gap this closed, measured 2026-12-02: `genome ask "how is it built"` could not
    return `docs/ARCHITECTURE.md` at all, because the corpus was DEFAULT_PATHS' file roles
    plus backtick-pointed docs, and ARCHITECTURE.md is neither — no role claims it and
    AGENTS.md names it in prose, not in backticks. A retrieval that cannot see the
    architecture doc can rank the worklog above it and report the answer as correct.

    So the corpus is now: the file roles, the pointed docs, `[docs] required` (the repo's
    own declaration of the docs that must exist), and the manuals in `references/` and
    `docs/playbooks/`. Archives and tombstones stay out: a pointer into the archive is
    where a retired answer belongs.
    """
    files = [cfg.path(r) for r in DEFAULT_PATHS if cfg.form(r)[0] == "file" and cfg.path(r).is_file()
             and cfg.path(r).suffix == ".md"]
    files += listed_docs(cfg) + [cfg.root / p for p in cfg.get("core", "living_plans", [])]
    for req in cfg.get("docs", "required", []):
        p2 = cfg.root / str(req)
        if p2.is_file():
            files.append(p2)
    # references/**/*.md are the manuals; docs/playbooks/*.md the task recipes. Both are
    # the deepest answers in the repo and neither is reachable by any role. NOT a
    # for/else: the earlier loop completes normally whether or not `required` had entries,
    # so an else block would run either way and add files a repo never declared.
    for d, glob in (("references", "*.md"), ("docs/playbooks", "*.md")):
        base = cfg.root / d
        if base.is_dir():
            pat = "rglob" if d == "references" else "glob"
            files += [f for f in sorted(getattr(base, pat)(glob)) if f.is_file()]
    files += cfg.globs(cfg.get("core", "ask_globs", []))
    if "records" in cfg.modules:
        files += [r["path"] for r in records(cfg)]
    if include_archive:
        files += archive_corpus(cfg)
    seen, out = set(), []
    for f in files:
        k = f.resolve()
        if k not in seen and f.is_file() and f.stat().st_size < 1_500_000 and (include_archive or not is_archived(cfg, cfg.rel(f))):
            seen.add(k)
            out.append(f)
    return out


def authority(cfg: Cfg, rel: str, top_state: bool = True) -> float:
    """How much a doc's score counts, by what the doc IS.

    BM25 measures how often a word appears. It cannot measure who is allowed to change
    the answer, so without this a 750-line append-only worklog — every word repeated in
    every entry — outranks the 24-line architecture section that owns the answer.
    Measured 2026-12-02: `ask "how is it built"` returned WORKLOG.md:313-343 at 11.2
    against AGENTS.md's Architecture at 3.8, and never returned docs/ARCHITECTURE.md.

    Three tiers, and they are about MUTABILITY, not age: a live owner may rewrite the
    truth, an active plan is in motion, and append-only history may only ever add. The
    0.45x tier is still searchable — an explicit query for an old entry finds it — it
    just stops drowning the owner.
    """
    rel = rel.lstrip("./")
    for r in APPEND_ONLY:                       # worklog, ledger, feed, prereg, quarantine
        base = cfg.rel(cfg.path(r)) if cfg.has(r) else None
        if base and (rel == base or rel.startswith(base.rstrip("/") + "/")):
            return 0.45
    # A canonical owner by NAME, not by role: ARCHITECTURE.md, INTENT.md and RUNBOOK.md
    # own architecture, intent and operation, and no genome role claims them. Naming
    # them is what makes `ask "how is it built"` able to answer from the doc that says
    # how it is built — the role list alone left them at 1.0x, below any manual.
    owners = ("AGENTS.md", "ARCHITECTURE.md", "INTENT.md", "RUNBOOK.md", "README.md", "INDEX.md",
              "OUTLINE.md", "RECORDS.md")
    if rel in owners or rel.startswith("references/") or rel.rstrip("/") in ("decisions", "regressions"):
        return 1.5
    if enabled_plan(cfg, rel) or (rel == cfg.rel(cfg.path("state")) and top_state):
        return 1.2
    return 1.0


def enabled_plan(cfg: Cfg, rel: str) -> bool:
    """Is this one of the plans the repo called living, or a dated plan still active?"""
    rel = rel.lstrip("./")
    if any(rel == lp.lstrip("./") for lp in cfg.get("core", "living_plans", [])):
        return True
    pdir = cfg.rel(cfg.path("plans"))
    if cfg.has("plans") and (rel == pdir or rel.startswith(pdir.rstrip("/") + "/")):
        return not is_archived(cfg, rel)
    return False


def ask_rank(cfg: Cfg, question: str, k: int = 6, *, include_archive: bool = False) -> list[tuple[float, Path, str, int, int, str]]:
    q = toks(question)
    secs = [(f, *s) for f in corpus(cfg, include_archive=include_archive) for s in chunks(f)]
    df: dict[str, int] = {}
    stoks = []
    for f, h, a, b, body in secs:
        head, _, lead = h.partition(" › ")  # a chunk's lead line is body text, not a heading
        ht, lt, bt, pt = toks(head), toks(lead), toks(body), toks(cfg.rel(f).replace("/", " "))
        stoks.append((ht, lt, bt, pt))
        for t in q & (ht | bt):
            df[t] = df.get(t, 0) + 1
    n = max(len(secs), 1)
    scored = []
    for (f, h, a, b, body), (ht, lt, bt, pt) in zip(secs, stoks):
        s = sum(math.log(n / (1 + df.get(t, 0))) * (3 * (t in ht) + 1.5 * (t in lt) + (t in bt) + (t in pt)) for t in q)
        # The path is a claim about the file's subject that no body can make better:
        # "ARCHITECTURE.md" answers "how is it built" in one word, while a worklog entry
        # that happens to contain the same word is a diary, not the answer. Measured
        # 2026-12-02: docs/ARCHITECTURE.md:3-8 holds "how it is built" and still lost to
        # every WORKLOG entry, because a single body-term cannot carry a whole answer.
        sp = toks(cfg.rel(f).rsplit("/", 1)[-1])
        if sp & q:
            s *= 1.25 + 0.25 * (len(sp & q) / max(len(sp), 1))
        s *= authority(cfg, cfg.rel(f))
        if re.search(r"\b[A-Z]+-(AD|RG)-\d+\b|\b(AD|RG)-\d+\b", question):
            s += 50 * any(i in body or i in h for i in re.findall(r"\b(?:[A-Z]+-)?(?:AD|RG)-\d+\b", question))
        if s > 0:
            scored.append((s, f, h, a, b, body))
    scored.sort(key=lambda x: -x[0])
    return scored[:k]


def cmd_context(args) -> None:
    """The packed context for one job: ranked sections, then their text, bounded by bytes.

    `ask` answers "who owns this" and stops, because an agent's next read should be a
    decision, not a document. `context` answers "and what does it say": it prints the
    sections `ask` would name, with their text, up to `--budget` bytes, so one call
    replaces a rank-and-then-read loop. Two inputs, one command: a question, or a path
    (a section range, a doc, a record) that is already known and only needs packing.
    """
    cfg = find_cfg()
    q = " ".join(args.query)
    budget = int(args.budget if args.budget is not None else cfg.get("core", "context_bytes", 6000))
    if args.path:
        q = " ".join([x for x in args.query if x] + [args.path])
    # `--for <task profile>` reweights authority rather than filtering: a research task
    # should be handed the research surface even when a core doc scores closer.
    for_name = (args.for_name or "").strip().lower()
    for_tab = cfg.get("core", "context_for", {}) or {}
    for_pats = for_tab.get(for_name) or [] if for_name else []
    if for_name and not for_pats:
        # A profile that matches nothing must SAY so. `--for research` on a repo that
        # declared no `context_for_research` returned the unweighted answer, so the
        # caller read a reweighting that never happened. Measured 2026-12-02.
        print(f"context: `--for {for_name}` matches nothing in core.context_for — "
              f"this answer is unweighted, not weighted", file=sys.stderr)
    hits, ents = [], []
    if args.path and ":" in args.path:
        # a named range: pack exactly those lines and nothing else. The reader already
        # knows what they want, so any ranking here is a second opinion they did not ask
        # for — and a retrieval that ignored the range was the defect before this branch.
        fp, _, rng = args.path.partition(":")
        f = cfg.root / fp
        if not f.is_file():
            die(f"context: {fp} is not a file in this repo")
        a = b = None
        if rng:
            try:
                p1, _, p2 = rng.partition("-")
                a, b = int(p1), (int(p2) if p2 else int(p1))
            except ValueError:
                die(f"context: cannot read the range {rng!r} — use --path FILE:START-END")
        lines = read(f).splitlines()
        if a is None:                       # FILE:  with no range means the whole file
            a, b = 1, len(lines)
        b = min(b, len(lines))
        head = next((f"{fp}: " + ln.lstrip("# ").strip() for ln in lines[a - 1:a] if ln), f"{fp}")
        hits = [(1.0, f, head, a, b, chr(10).join(lines[a - 1:b]))]
    elif args.path and (cfg.root / args.path).is_file():
        # a known file: pack ITS sections in file order, heading-first, not a retrieval of
        # the repo. One score (1.0) for all of them, because nothing was ranked relative
        # to anything else: the file order already knows what comes before what.
        f = cfg.root / args.path
        hits = [(1.0, f, h, a, b, body) for h, a, b, body in chunks(f)][:args.k]
    else:
        inc_arch = bool(getattr(args, "include_archive", False))
        if args.index or cfg.get("core", "ask_index", False):
            hits, ents = index_ask(cfg, q, args.k)
            if inc_arch:
                arch_hits = [h for h in ask_rank(cfg, q, args.k, include_archive=True) if is_archived(cfg, cfg.rel(h[1]))]
                hits = sorted(hits + arch_hits, key=lambda x: -x[0])[:args.k]
        else:
            hits = ask_rank(cfg, q, args.k, include_archive=inc_arch)
    if for_pats:
        bump = []
        for s, f, h, a, b, body in hits:
            rel = cfg.rel(f)
            if any(gmatch(rel, str(g), cfg) for g in for_pats):
                bump.append((s * 2, f, h, a, b, body))
        if bump:
            hits = bump + [t for t in hits if t not in bump]
    if args.json:
        jprint({"query": q, "budget": budget, "entities": ents,
                "sections": [{"path": cfg.rel(f), "start": a, "end": b, "heading": h,
                              "bytes": len(body)} for _, f, h, a, b, body in _context_pack(cfg, hits, budget)]})
        return
    out = _context_pack(cfg, hits, budget)
    if not out:
        # Two different reasons, two different answers. "Nothing matched" and "the
        # best section is bigger than your budget" look identical from the empty
        # output but a reader fixes them differently, so the message names which.
        if hits:
            print(f"context: the best section is {len(hits[0][5]) + 1}B, over the {budget}B budget — "
                  f"the smallest section is kept whole or dropped, never half-printed. "
                  f"Raise `--budget` (the default is 6000), or name the same section with "
                  f"`context --path {cfg.rel(hits[0][1])}:{hits[0][3]}-{hits[0][4]}` to print it unbounded.")
        else:
            print(f"context: nothing matches {q!r} — `genome ask {q!r}` for a wider net, or `genome context --path <file>`")
        return
    used = sum(len(b) + 1 for _, _, _, _, _, b in out)
    print(f"context for {q!r} — {len(out)} section(s), {used}B of {budget}B")
    for _, f, h, a, b, body in out:
        print(f"\n--- {cfg.rel(f)}:{a}-{b}  § {h[:80]}")
        print(body.rstrip())
    if len(hits) > len(out):
        print(f"\n({len(hits) - len(out)} more section(s) would not fit the budget; "
              f"raise --budget or name fewer with --k {len(out)})")


def _context_pack(cfg: Cfg, hits: list, budget: int) -> list:
    """As many of the ranked sections as fit the byte budget, in rank order.

    A section is included whole or not at all: a half-printed section reads as a
    sentence cut mid-claim, which is worse than an omitted one, and the omission is
    named instead. The budget counts the body, not the path header — the header is what
    makes the text usable, so it is never what the budget removes.
    """
    out: list = []
    left = budget
    for s, f, h, a, b, body in hits:
        if not body.strip():
            continue
        need = len(body) + 1
        if need > left:
            break
        out.append((s, f, h, a, b, body))
        left -= need
    return out


def routing_rows(cfg: Cfg, question: str, k: int = 3) -> list[tuple[str, str]]:
    """The routing table's rows whose QUESTION this query asks, best first.

    `rows()` reads every table in the file, so the old code matched a question against
    the FIRST column of whichever table came first — the modules table, whose first
    column holds `core`, `records`, `integrity`. A question can never overlap a module
    name, so `ask` either printed nothing (and a reader concluded there was no routing
    table) or matched by accident and sent the reader to the wrong file. Measured
    2026-12-02: `ask "where does a new script belong"` matched the module table and
    printed `where does the project stand right now → STATE.md`.

    The table is found by its heading and read by its header cells, so a question
    column is the question column, not "whatever is in column zero of the first table".
    """
    if not cfg.has("agents"):
        return []
    f = cfg.path("agents")
    sec = section_by_heading(f, "Routing table", 1)
    if sec is None:
        return []
    start = sec[0]
    lines = read(f).splitlines()
    # the tables that START under this heading, BY LINE, not by index: `tables()` returns
    # them in file order with no line numbers, and comparing an index against a line
    # number made every comparison false. Measured 2026-12-02: `routing_rows()` returned
    # () for every query — a false clean that looked like "no routing table exists".
    starts: list[tuple[int, list[str], list[list[str]]]] = []
    for i, ln in enumerate(lines):
        if not ln.lstrip().startswith("|") or is_sep(ln):
            continue
        if i + 1 < len(lines) and is_sep(lines[i + 1]):
            starts.append((i + 1, cells(ln), []))
        elif starts and lines[i - 1].lstrip().startswith("|"):
            starts[-1][2].append(cells(ln))
    tbl = next(({"header": h, "rows": rs} for lno, h, rs in starts
                if lno >= start and any(c.lower().startswith("question") for c in h)), None)
    if tbl is None:
        return []
    qi = next((n for n, c in enumerate(tbl["header"]) if c.lower().startswith("question")), 0)
    ai = next((n for n, c in enumerate(tbl["header"]) if "answer" in c.lower() or "lives" in c.lower()), -1)
    qt = toks(question)
    if ai < 0 or not qt:
        return []
    out = []
    for r in tbl["rows"]:
        if len(r) <= max(qi, ai):
            continue
        rt = toks(r[qi])
        if not rt:
            continue
        shared, j = len(qt & rt), len(qt & rt) / len(qt | rt)
        # Both signals, and the second is what stops a short question from claiming a
        # long row: "how do I lint the repo" shares {lint, repo} with "how are the lint
        # rules declared" and gets in, while a 5-word question sharing one noun with a
        # 9-word row does not.
        if shared >= 2 and j >= 0.35:
            out.append((j, r[qi], r[ai]))
    return [(qq, aa) for _, qq, aa in sorted(out, key=lambda t: -t[0])[:k]]


def cmd_ask(args) -> None:
    cfg = find_cfg()
    q = " ".join(args.question)
    _inject(cfg, "ask", q, stream=sys.stderr if getattr(args, "json", False) else None)
    # Two SHARED tokens is not an overlap. Measured 2026-12-02: "where does a new
    # script belong" matched the routing row "where does the project stand right now"
    # on `where` + `does` — both stopwords the old guard counted, because `toks()`
    # removes STOP only from the query side it is given, and the row's cell was
    # checked raw. So `ask` printed a routing line pointing at STATE.md for a
    # question about where a script belongs, and a resuming agent read it as the
    # answer. The guard now counts only CONTENT tokens, and additionally requires
    # Jaccard >= 0.35 of the cells' own words, so a two-word question cannot match
    # a six-word row by sharing one subject noun.
    route = routing_rows(cfg, q)
    if args.all:  # across every repo that has published a card
        hits_ = cards_ask(q, args.k, cfg)
        if args.json:
            jprint({"question": q, "hits": hits_})
            return
        for h in hits_:
            print(f"{h['score']:5.1f}  {h['pointer']}  {h['where']}  § {h['match']}")
        if not hits_:
            print(f"ask --all: no card matches in {cards_dir(cfg)} — `genome federate` at the meta root builds them")
        return
    ents: list[dict] = []
    inc_arch = bool(getattr(args, "include_archive", False))
    if args.index or cfg.get("core", "ask_index", False):  # BM25 from the rebuildable index; also finds entities
        hits, ents = index_ask(cfg, q, args.k)
        if inc_arch:
            arch_hits = [h for h in ask_rank(cfg, q, args.k, include_archive=True) if is_archived(cfg, cfg.rel(h[1]))]
            hits = sorted(hits + arch_hits, key=lambda x: -x[0])[:args.k]
    else:
        hits = ask_rank(cfg, q, args.k, include_archive=inc_arch)
    if args.json:
        jprint({"question": q, "routing": [{"question": a, "answer": b} for a, b in route], "entities": ents,
                "hits": [{"score": round(s, 1), "path": cfg.rel(f), "start": a, "end": b, "heading": h}
                         for s, f, h, a, b, _ in hits]})
        return
    for a, b in route:  # routing-table rows whose question cell matches
        print(f"routing  {a[:70]} → {b[:90]}")
    for e in ents:
        where = f"  @{e['origin']}" if e.get("origin") and e["origin"] != cfg.root.name else ""
        print(f"entity  {e['id']}  [{e['kind']}] {e['title'][:80]}  ({e['score']}){where}  → `genome show {e['id']}`")
        for nb in (e.get("neighbors") or [])[:4]:
            print(f"    graph  --{nb['rel']}--> {nb['other']}")
    if not hits and not ents:
        print("ask: no section matches — try other words, or `genome ask --k 12`")
        return
    qt = toks(q)
    for s, f, h, a, b, _ in hits:
        head, _, leads = h.partition(" › ")
        if leads:  # show the merged lead the question matched, not merely the first
            h = f"{head[:50]} › " + max(leads.split(" · "), key=lambda ld: len(qt & toks(ld)))
        print(f"{s:6.1f}  {cfg.rel(f)}:{a}-{b}  § {h[:100]}  ({b - a + 1} lines)")
    if args.show:
        _, f, h, a, b, body = hits[0]
        lines = body.splitlines()
        print(f"\n--- {cfg.rel(f)}:{a}-{b} ---")
        print("\n".join(lines[:args.show]))
        if len(lines) > args.show:
            print(f"... {len(lines) - args.show} more lines (Read {cfg.rel(f)} offset {a + args.show})")


