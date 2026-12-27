# ---------------------------------------------------------------- lint checks

import difflib

# W00A/W00B suppression audit — ported 2026-12-05 from holon's F1 patch
# (vendored commit 9510b35, re-applied by holon/scripts/genome_apply_f1.py): three rules
# upstream never carried. An unexplained `pointer_ignore` entry is a suppression that can
# hide the check it excuses; an entry that suppresses nothing — or a glob that matches no
# file — is drift the audit names.
_PI_KEY = re.compile(r"^\s*pointer_ignore\s*=\s*", re.M)
_QSTR = re.compile(r'"([^"\n]*)"')
_QSTR1 = re.compile(r"'([^'\n]*)'")


def _reasoned_entries(raw: str, key: str = "pointer_ignore") -> set[str]:
    """The entries of `key` that carry an inline reason, read from raw text.

    The parser strips TOML comments, so a parsed `pointer_ignore` entry loses the reason that
    was written beside it — and the suppression audit needs that reason: an entry a reviewer
    can read is a dated decision (exempt), while an unexplained one is exactly what the audit
    is for. The block is located by key so an unrelated section's commented string can never
    exempt a suppression by coincidence, and the comment must sit INSIDE the entry's own
    extent (after its value, before the next value) so a list-level note after the closing
    bracket does not exempt whichever entry it happens to precede. A `#` before the key's value
    (the key itself being commented out) is not a reason."""
    m = _PI_KEY.search(raw)
    if not m:
        return set()
    rest = raw[m.end():]
    # The value's form, decided by what immediately follows the `=` — not by the first `[` in
    # the rest of the file: a string form with a bracket in its trailing comment ("... [core]
    # ...") would otherwise capture an unrelated array several hundred characters away.
    # A list reads its inner text and stops at its own `]`; a string reads to the end of its line.
    if rest.lstrip().startswith("["):
        inner = re.match(r"\s*\[(.*?)\]", rest, re.S)
        if not inner:
            return set()          # an unclosed list: nothing can be reasoned from it
        body = inner.group(1)
    else:
        body = rest.splitlines()[0]
    # Tokens are double- or single-quoted strings only. A reason like "every pool's contract"
    # contains an apostrophe, and an `'...'` alternative will happily pair it with the next
    # apostrophe and emit a garbage token that sends the walk backwards. The offsets are
    # explicit (`at`) for the same reason: `re.search` on a slice returns slice-relative
    # positions, and re-feeding one as an index into the whole body walks in circles.
    out: set[str] = set()
    at = 0
    while True:
        tok = _QSTR.search(body, at) or _QSTR1.search(body, at)
        if not tok:
            break
        after = body[tok.end():]
        nxt = _QSTR.search(after) or _QSTR1.search(after)
        tail = after[:nxt.start()] if nxt else after
        if tok.group(1).strip() and "#" in tail:   # a comment before the next value is its reason
            out.add(tok.group(1) if tok.group(1) is not None else tok.group(2))
        at = tok.end()
    return out


def _is_reasoned(token: str, reasoned: set[str]) -> bool:
    """Is this parsed `ign` token explained by a reasoned raw entry?

    A list form holds one path per entry, so the token matches its entry exactly. A string
    form (`pointer_ignore = "docs/brief.md docs/absent.md"  # reason`) holds several
    space-separated paths in ONE entry whose reason covers every path in it — and the audit's
    token, split from that single string, would match nothing and lose its exemption."""
    return any(token == e or token in e.split() for e in reasoned)


def lint_pointer_ignore(cfg: Cfg) -> list[str]:
    """W00A/W00B: audit `core.pointer_ignore` — a suppression that suppresses nothing
    hides the check it excuses, and a glob that matches no file is drift."""
    out = []
    ign = cfg.ignore()
    if not ign:
        return out
    cfg_file = cfg.root / "genome.toml"
    if not cfg_file.is_file():
        cfg_file = cfg.root / "kb.toml"
    raw_cfg = read(cfg_file) if cfg_file.is_file() else ""
    reasoned = _reasoned_entries(raw_cfg)
    for token in sorted(ign):
        if _is_reasoned(token, reasoned):
            continue  # carries an inline reason: an auditable decision, not an unexplained suppression
        # `lstrip("./")` would eat the dots of `.tmp-test/` and the `..` of a sibling
        # path; strip leading `./` segments and fold a leading `/` instead.
        rel = token
        while rel.startswith("./"):
            rel = rel[2:]
        rel = rel.lstrip("/")
        if "/" not in rel:
            continue  # a bare name (BRIEF.md, INDEX.md): nothing on disk can be checked against it
        if token.startswith(("$", "~")):
            continue  # an instance path the distribution does not carry, by design
        # A suppression is live when its target resolves under ANY declared root —
        # `evidence_roots` siblings carry the cross-checkout paths a federation cites,
        # and `pointer_exists` does not consult them, so a sibling-only hit still needs
        # the suppression. W00A is narrower: "exists in THIS repo" means cfg.root.
        roots = [cfg.root] + cfg.evidence_roots()
        globby = any(c in rel for c in "*?[")
        def _hit(r):
            return any(r.glob(rel)) if globby else (r / rel).exists()
        if _hit(cfg.root):
            out.append(f"W00A core.pointer_ignore names `{token}`, which exists in this repo: "
                       f"a suppression that suppresses nothing hides the check it excuses")
        elif not any(_hit(r) for r in roots):
            base = re.split(r"[*?\[]", rel, maxsplit=1)[0].rstrip("/")
            if globby and base and any((r / base).is_dir() for r in roots):
                out.append(f"W00B core.pointer_ignore names `{token}`, a glob whose directory "
                           f"exists here but which matches no file: the reason may have been "
                           f"'not in this repo'")
            elif not globby and any((r / rel).parent.is_dir() for r in roots):
                out.append(f"W00B core.pointer_ignore names `{token}`, whose directory exists here "
                           f"but whose file does not: the reason may have been 'not in this repo'")
    return out


def _owner_row_hint(cfg: Cfg) -> str:
    """An E301 row, ready to paste — because writing the map row by hand is the whole fix.

    The check fires, names the file, and leaves the reader to invent a 5-column row in a
    house shape they must re-derive from the rows above it. This prints the row and the
    two questions the two free cells must answer, so the fix is a paste.
    """
    return "\n        | `<file>` | LIVE | what it owns | what it is NOT for |"


def _place_hint(cfg: Cfg, rel: str) -> str:
    """Where a misplaced file goes, per the declarations the repo already made.

    E306 said "move it under docs/, or give it a role" — a restatement of the rule, not
    the target. A reader with `stray_script.py` in hand needs the ONE place, the naming
    pattern and a warning when a near-duplicate already exists; that is what
    `genome place --file` answers, so the finding names the command that answers it.
    """
    try:
        rows = place_file_rows(cfg, rel)
        if rows:
            top = rows[0]
            tgt = f"{top['dir']} ({top['role']}, named {top['naming']})"
        else:
            tgt = "no declared home — add an `ops.dir_roles` entry"
    except Exception:
        tgt = "?"
    return f" — `genome place --file {rel} \"what belongs here\"` says: {tgt}"


def _key_hint(cfg: Cfg, key: str) -> str:
    """`[docs] min_line = 5` → `did you mean min_lines?`.

    An unknown key is a check switched off by a typo, and the reader's next step is
    always the same: find the name they meant. src/02_config.py:22-30 counts it as an
    error precisely because the config is where a check silently goes dark, so the
    finding owes the name — asking the operator to guess `min_line` vs `min_lines`
    against CONFIG_KEYS by hand is the turn this removes.
    """
    k = key.split("] ")[-1].strip()
    sec = key.split("]")[0].lstrip("[")
    near = difflib.get_close_matches(k.replace("-", "_"), sorted(CONFIG_KEYS.get(sec, ())), 1, 0.6)
    return f" — did you mean `[sec] {near[0]}`?".replace("[sec]", f"[{sec}]") if near else ""


_PLAN_TITLE_STOPWORDS = {
    "prereg", "plan", "question", "questions", "answer", "answers", "same",
    "dated", "form", "version", "final", "draft", "the", "and", "for", "with",
}


# A hypothesis-id-shaped token in a title (`a85`, `h12`): letter + 2-3 digits. Pioneer-qf's
# fork hardcoded `a(\d{2,3})` for its own A### ids; upstream generalizes to any single-letter
# prefix so `research.hyp_prefix = "H"` ids discriminate the same way.
_HYP_ID_RE = re.compile(r"\b[a-z]\d{2,3}\b")


def plan_question_tokens(title: str) -> set[str]:
    """Title tokens that distinguish two plan questions (ported from pioneer-qf's fork).

    Dates and file-format words are metadata, not question identity; a declared
    hypothesis id IS identity — two preregs testing different hypotheses are
    different questions even when their titles differ only by a number.
    """
    lower = title.lower()
    raw = re.findall(r"[a-z0-9]{4,}", lower)
    toks = {t for t in raw if t not in _PLAN_TITLE_STOPWORDS and not (len(t) == 4 and t.isdigit())}
    toks |= {f"hyp{m}" for m in _HYP_ID_RE.findall(lower)}
    return toks


def lint_core(cfg: Cfg) -> list[str]:
    out: list[str] = [f"E017 genome.toml: unknown key {k} (a typo here switches a check off silently)"
                      f"{_key_hint(cfg, k)}"
                      for k in cfg.unknown]
    # AN UNMIGRATED SCHEMA IS AN ERROR, NOT A WARNING. A repo at schema_version 1 with a
    # CLI that knows schema 2 reads every membership glob with the WRONG dialect — it
    # matches at any depth where the CLI meant a top-level file — so every check over
    # those patterns is checking the wrong thing and reporting clean. Measured 2026-10-31
    # on the live machine: a schema-1 KB linted with 0 errors and no schema finding at
    # all, while `genome migrate` happily rewrote it. That is the silent-failure shape:
    # the lint cannot see a repo it is reading wrong, so the gate has to be the version.
    #
    # A schema_version that is NOT DECLARED is a different fact and stays a
    # `genome init`-shaped one: the key is absent, so nothing was migrated away from
    # anything, and calling that "behind" would flag every repo written before the key
    # existed. 0 means undeclared here, because that is what the config reader defaults
    # to, and an undeclared schema is not the same defect as a declared old one.
    if 0 < cfg.schema_version < SCHEMA_VERSION:
        fname = "kb.toml" if cfg.legacy else "genome.toml"
        out.append(f"E018 {fname} is schema_version {cfg.schema_version}; this CLI knows "
                   f"{SCHEMA_VERSION} — `genome migrate` (an unmigrated repo reads every "
                   f"membership glob with the old dialect, so its checks read the wrong patterns)")
    out += lint_layout(cfg)   # root placement is a core invariant, not an ops option
    # A directory's NAME is a core invariant too: a collision is a defect with no config to
    # declare it, so it runs everywhere. The tracked-but-ignored contradiction is likewise a fact
    # about git, not an option, so it runs everywhere too.
    out += lint_dir_names(cfg)
    out += lint_tracked_but_ignored(cfg)
    out += lint_sensitive(cfg)
    out += lint_ci_triggers(cfg)
    # E020: every dated plan and audit has a transients row, and every terminal row says
    # where its durable knowledge went. This is a LINT and not only a mint gate because
    # agents create files with their editor, not with `genome plan` — a gate on the command
    # alone would leave the register incomplete for every file that arrived another way,
    # which is the whole reason the check lives here rather than only in the mint path.
    out += lint_transients(cfg)
    out += lint_agent_load(cfg)
    out += [f"W507 [paths] {k} is retired (no role uses it); `genome migrate` removes it" for k in RETIRED_PATHS
            if k in cfg.declared]
    if cfg.schema_version < 2:  # the one-dialect change: say what `genome migrate` will rewrite
        out += [f"W506 [{s}] {k}: `{p}` matches at any depth on schema_version {cfg.schema_version}; "
                f"`genome migrate` writes `**/{p}`" for s, k, p in membership_problems(cfg.sec)]
    names = tracked(cfg)
    ign = cfg.ignore()
    out += lint_pointer_ignore(cfg)
    # agent contract pointers
    if cfg.has("agents"):
        text = read(cfg.path("agents"))
        for n, t in pointers(text, ign):
            if not pointer_exists(cfg, t, names):
                out.append(f"E001 {cfg.paths['agents']}:{n} points at missing `{t}`")
            elif "/" in t and (cfg.root / t).is_file() and is_tombstone(read(cfg.root / t)):
                out.append(f"E005 {cfg.paths['agents']}:{n} points at a tombstone `{t}`")
    elif cfg.form("agents")[0] == "file":
        out.append("W000 no agent contract (AGENTS.md) — the entry point for every future agent")
    # register
    if cfg.has("register"):
        reg_rows = register_rows(cfg)
        if reg_rows is None:
            out.append(f"E001 register {cfg.paths['register']}: no heading `{cfg.paths['register'].partition('#')[2]}` in the file")
        for r in reg_rows or []:
            rid, st = r[0], (r[1] if len(r) > 1 else "")
            if st and st not in STATUS_VOCAB:
                out.append(f"E002 register {rid}: status `{st}` not in {STATUS_VOCAB}")
            if st in TERMINAL and (len(r) < 3 or "→ [" not in r[2]):
                out.append(f"E003 register {rid}: terminal without `→ [YYYY-MM-DD] <evidence>`")
            if st in TERMINAL and len(r) > 2:
                # THE REGISTER'S EVIDENCE USES THE SAME GRAMMAR AS THE LEDGER'S. It did
                # not: E010 matched every backticked run with a slash in it
                # (`re.findall(r"`([^`]+)`")`), while E009 — the same question asked of
                # the same kind of cell — used `pointers()`, which reads a token as a
                # FILE only when it is file-shaped. So the identical prose was a missing
                # file in the register and prose in the ledger, and a register row
                # written by any human being was a lint error: measured 2026-11-05 on
                # switchpost, 4 rows, 10 findings, every one of them a shell command
                # (`cp ~/.local/bin/... && systemctl --user restart ...`), an API route
                # (`GET /api/providers`) or a diff invocation — none of them a file
                # path, and all of them the evidence a careful row is supposed to cite.
                # One grammar for one question: the strict one, plus the repo's own
                # pointer_ignore list (a repo that names a path in prose says so once).
                ev_roots = [cfg.root] + cfg.evidence_roots()
                for tok, t in evidence_tokens(r[2], ign, split_ws=False):
                    if "/" not in tok or any((b / t).exists() for b in ev_roots):
                        continue
                    out.append(f"E010 register {rid}: evidence `{tok}` missing")
    # ledger evidence
    if cfg.has("ledger"):
        for n, t in pointers(read(cfg.path("ledger")), ign):
            if "/" in t and not pointer_exists(cfg, t, names):
                out.append(f"E009 ledger:{n} cites missing evidence `{t}`")
    # dated plans/audits
    pat = re.compile(cfg.get("core", "dated_pattern", "."))
    living = set(cfg.get("core", "living_plans", []))
    seen_dirs = set()
    for role in ("plans", "audits"):
        d = cfg.path(role)
        if cfg.form(role)[0] == "file" and d.is_dir() and d.resolve() not in seen_dirs:
            seen_dirs.add(d.resolve())
            for f in d.glob("*.md"):
                if f.name in ("README.md", "INDEX.md"):  # a directory's index is not a plan
                    continue
                body = read(f)
                if is_tombstone(body):
                    # A tombstone is the ARCHIVE's record of a file, not a plan (see
                    # cmd_archive), so the date rule does not apply to it.  The
                    # exemption must not be a blind spot: the tombstone's TARGET is
                    # checked instead, so a stub whose archived file is gone is named.
                    m = TOMBSTONE.search(body)
                    if m and not (cfg.root / m.group(1)).exists():
                        out.append(f"E019 {role} tombstone points at missing `{m.group(1)}`: {cfg.rel(f)}")
                    continue
                if cfg.rel(f) not in living and pat.search(f.name) and not re.search(r"\d{4}-\d{2}-\d{2}", f.name):
                    out.append(f"E004 {role} file without a date stamp: {cfg.rel(f)}")
    # living plans
    resume = cfg.get("core", "resume_heading", "Resume here")
    for lp in living:
        p = cfg.root / lp
        if not p.is_file():
            out.append(f"E001 core.living_plans names missing `{lp}`")
            continue
        heads = [h for h, *_ in sections(p)]
        if section_by_heading(p, resume, 1) is None:
            out.append(f"W012 living plan {lp} has no '{resume}' section — a resuming agent reads only that")
        for h in heads:
            if re.search(r"\bsuperseded\b", h, re.I):
                out.append(f"W011 living plan {lp}: section '{h[:60]}' is superseded — `genome archive {lp} --section ...`")
    # generated zones: hand edits
    zfiles = {f.resolve(): f for f in corpus(cfg) + [cfg.root / t for t in record_zone_targets(cfg)]
              + [p for p, _ in ledger_toc(cfg)]
              + ([worklog_index(cfg)] if worklog_numbered(cfg) else [])}
    # A ledger's TOC is generated, so a new entry that did not re-emit it is drift
    # with a known fix — the same E015 the numbered worklog index carries. Without
    # this the zone would be advisory: `genome log` appends, nobody runs `emit`,
    # and the contents block quietly stops listing the newest work.
    for p, name in ledger_toc(cfg):
        z = zones(read(p)).get(name)
        if z is None or z[1] != render_ledger_toc(cfg, p):
            out.append(f"E015 {cfg.rel(p)}: zone `{name}` {'absent' if z is None else 'stale'} — `genome emit`")
    for f in zfiles.values():
        out += [f"E006 {cfg.rel(f)}: zone `{n}` start marker without its end, or duplicated" for n in broken_zones(read(f))]
        for name, (sha, body) in zones(read(f)).items():
            if zone_sha(body) != sha:
                out.append(f"E006 {cfg.rel(f)}: generated zone `{name}` was hand-edited — fix the source, re-emit")
    # budgets
    for rel, limit in (cfg.get("core", "budgets", {}) or {}).items():
        p = cfg.root / rel
        if p.is_file() and p.stat().st_size > limit:
            out.append(f"E016 {rel} is {p.stat().st_size} bytes > budget {limit} — move history out, do not add prose")
    # TOC on long docs. Two forms count: a hand-written heading / anchor link, and a
    # GENERATED `ledger-toc` zone — which is how an append-only ledger carries its
    # contents, because a manual block is stale on the next append. Blanking the zone
    # bodies hides the latter, so the zone MARKERS are tested before the blanking:
    # measured 2026-11-17, the derived ledger TOCs landed and W010 still fired on both
    # files, the rule contradicting the tree it was judging.
    toc = cfg.get("core", "toc_lines", 300)
    for f in listed_docs(cfg):
        text = read(f)
        has_toc = (re.search(r"^#+\s*(contents|table of contents|toc)\b|\]\(#", blank_zones(text), re.I | re.M)
                   or "<!-- genome:zone ledger-toc" in text)
        if len(text.splitlines()) > toc and not has_toc:
            out.append(f"W010 {cfg.rel(f)} has {len(text.splitlines())} lines and no table of contents "
                       f"(`genome ask` still finds its sections)")
    # asks / rulings
    if cfg.has("asks"):
        days = cfg.get("core", "ask_days", 3)
        seen_asks: dict[str, list[tuple[str, str]]] = {}
        for r in rows(cfg.path("asks")):
            if len(r) < 6:
                continue
            rid, asked, st, _ask, _, applied = r[:6]
            if st not in ASK_VOCAB:
                out.append(f"E013 asks {rid}: status `{st}` not in {ASK_VOCAB}")
            if st == "ruled" and applied in ("", "—"):
                out.append(f"W013 asks {rid}: ruling not applied to any owner doc/record (feedback amends its owner the same session)")
            for t in re.findall(r"`([^`]+)`", applied):
                if not pointer_exists(cfg, t, names):
                    out.append(f"E013 asks {rid}: applied-to `{t}` missing")
            try:
                age = (dt.date.today() - dt.date.fromisoformat(asked[:10])).days
            except ValueError:
                age = 0
            if st == "open" and age > days:
                out.append(f"W014 asks {rid}: open for {age} days — re-ask the operator or withdraw it")
            # A live question asked twice is a routing defect (ported from pioneer-qf's fork):
            # the same question text on two rows means one supersedes the other, and only the
            # live row naming the twin is the fix. EVERY row registers — the withdrawn twin is
            # exactly the case that has to be on file for the next live row to compare against.
            if len(_ask) >= 40:
                key = " ".join(_ask.lower().split())[:80]
                if st == "open":
                    for other in seen_asks.get(key, ()):
                        # the twin may be named in ANY cell; the live row naming it is the fix
                        if f"{other[0]}" in str(r) or f"{other[0]}" in _ask:
                            continue
                        out.append(f"W205 asks {rid} (open) and {other[0]} ({other[1]}) ask the SAME question "
                                   f"({len(_ask)} chars) — one supersedes the other; name it in the live row")
                seen_asks.setdefault(key, []).append((rid, st))
    # numbered worklog
    if worklog_numbered(cfg):
        nums: dict[str, list[str]] = {}
        for f in worklog_files(cfg):
            nums.setdefault(re.match(r"\d+[a-z]?", f.name).group(0), []).append(f.name)
        out += [f"E014 worklog number {n} used by {len(v)} files: {', '.join(v)}" for n, v in nums.items() if len(v) > 1]
        z = zones(read(worklog_index(cfg))).get("worklog")
        if worklog_files(cfg) and (z is None or z[1] != render_worklog_index(cfg)):
            out.append(f"E015 {cfg.rel(worklog_index(cfg))}: worklog zone {'absent' if z is None else 'stale'} — `genome emit`")
    # archive manifests
    arch = cfg.path("archive")
    if cfg.form("archive")[0] == "file" and arch.is_dir():
        if cfg.get("core", "archive_form", "flat") == "generations":
            for gen in [d for d in arch.iterdir() if d.is_dir()]:
                man = read(gen / "README.md")
                if not man:
                    n = sum(1 for f in gen.rglob("*") if f.is_file())
                    out.append(f"W007 archive generation {gen.name}/ has no README manifest ({n} files)")
                    continue
                for f in gen.rglob("*"):
                    rel = f.relative_to(gen).as_posix()
                    parents = [p.as_posix() + "/" for p in Path(rel).parents if p.as_posix() != "."]
                    if f.is_file() and f.name != "README.md" and rel not in man and f.name not in man \
                            and not any(p in man for p in parents):
                        out.append(f"W007 archive {gen.name}/{f.relative_to(gen)} missing from its README manifest")
        else:
            idx = read(arch / "INDEX.md")
            out += [f"W007 archive file not in INDEX.md: {f.name}" for f in arch.glob("*.md")
                    if f.name != "INDEX.md" and f.name not in idx]
    # duplicate-question plans (dated form)
    plans = cfg.path("plans")
    if cfg.form("plans")[0] == "file" and plans.is_dir():
        titles = []
        for f in sorted(plans.glob("*.md")):
            body = read(f)
            if is_tombstone(body):
                continue
            h = next((ln for ln in body.splitlines() if ln.startswith("#")), "")
            # The dates are not part of the question (F1 port): two plans named `2026-10-24`
            # and `2026-10-17` shared `2026` and scored exactly 0.50 against the threshold —
            # a false positive on the document pair an operator is most likely to open.
            # Fork port (pioneer-qf): hypothesis ids discriminate, boilerplate stopwords
            # drop, threshold 0.60 — the stock-cohort false positive.
            ids = set(_HYP_ID_RE.findall(h.lower()))
            titles.append((f.name, plan_question_tokens(h), ids))
        for i in range(len(titles)):
            for j in range(i + 1, len(titles)):
                a, b = titles[i][1], titles[j][1]
                ai, bi = titles[i][2], titles[j][2]
                if ai and bi and ai != bi:
                    continue
                if a and b and len(a & b) / len(a | b) >= 0.60:
                    out.append(f"W006 plans `{titles[i][0]}` and `{titles[j][0]}` answer the same question — keep one owner")
    out += lint_seed(cfg)  # the declared project contract: core, not integrity, so a
                           # repo that names its surfaces is checked with core alone
    out += lint_outward(cfg)
    out += lint_doc_claims(cfg)
    out += lint_library_pages(cfg)
    out += lint_gates_present(cfg)
    return out


def lint_outward(cfg: Cfg) -> list[str]:
    """W008 README and a docs page answer the same question; W009 unreachable docs page."""
    out = []
    readme, docs = cfg.path("readme"), cfg.path("docs")
    text = read(readme) if readme.is_file() else ""
    pages = sorted(docs.rglob("*.md")) if docs.is_dir() else []
    if not (text and pages):
        return out

    def heads(t, levels=("## ", "### ")):
        return {re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", "", ln.lstrip("# ").lower())).strip()
                for ln in t.splitlines() if ln.startswith(levels)} - {""}

    internal = set()
    for role in DEFAULT_PATHS:
        if role not in ("readme", "docs") and cfg.form(role)[0] == "file":
            internal.add(cfg.path(role).resolve())
    internal |= {(cfg.root / str(v["into"]).partition("#")[0]).resolve() for v in cfg.views.values() if v.get("into")}  # generated view docs
    internal.add((docs / "playbooks").resolve())  # a blueprint's playbooks: reached through the AGENTS.md routing table
    outward = [f for f in pages if not any(f.resolve() == d or d in f.resolve().parents for d in internal)]
    rh = {h for h in heads(text) if len(h) >= 4}
    for f in outward:
        for h in sorted(rh & heads(read(f), ("# ", "## ", "### "))):
            out.append(f"W008 README and {cfg.rel(f)} both answer '{h}' — the README links, it does not paraphrase")
    linked = set(re.findall(r"\]\(([^)#\s]+\.md)", text))
    linked |= {l.split("/", 1)[1] for l in linked if l.startswith(docs.name + "/")}
    for f in outward:
        rel = f.relative_to(docs).as_posix()
        if rel in linked or f.name in linked or rel.lower() in ("readme.md", "index.md"):  # the docs landing page
            continue
        if not any(rel in read(p) or f.name in read(p) for p in outward if p != f):
            out.append(f"W009 docs page not linked from README or any docs page: {rel}")
    return out


def lint_records(cfg: Cfg) -> list[str]:
    out = []
    active, gone = records(cfg), records(cfg, True)
    seen: dict[str, str] = {}
    for r in active:
        if r["id"] in seen:
            out.append(f"E102 record id {r['id']} used twice: {seen[r['id']]} and {cfg.rel(r['path'])}")
        seen[r["id"]] = cfg.rel(r["path"])
        if r["status"] in ("Superseded", "Retired"):
            out.append(f"E103 {cfg.rel(r['path'])} is {r['status']} but still active — `genome rec supersede/retire` moves it")
        if not r["title"]:
            out.append(f"E101 {cfg.rel(r['path'])}: no title")
    # Two records carrying the same title or description is a one-owner-per-question
    # violation that duplicate-ID (E102) cannot see (ported from pioneer-qf's fork).
    # Normalization folds case and punctuation; short titles/descriptions are exempt —
    # two records may legitimately share a terse label, never a 25+ char question.
    def _norm(s: str) -> str:
        s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
        return " ".join(s.split())
    titles: dict[str, list[str]] = {}
    for r in active:
        t = _norm(r["title"])
        if len(t) >= 25:
            titles.setdefault(t[:70], []).append(r["id"])
    for t, ids in titles.items():
        if len(ids) > 1:
            out.append(f"W204 records {', '.join(sorted(ids))} carry the SAME title ({len(t)} chars) — "
                       f"one owner per question; merge, supersede or delete one")
    descs: dict[str, list[str]] = {}
    for r in active:
        d = _norm(r.get("desc", ""))
        if len(d) >= 120:
            descs.setdefault(d[:200], []).append(r["id"])
    for _, ids in descs.items():
        if len(ids) > 1:
            out.append(f"W204 records {', '.join(sorted(ids))} carry the SAME description — "
                       f"one owner per question")
    known = {r["id"] for r in active + gone}
    pat = re.compile(rf"\b{re.escape(rec_prefix(cfg))}(?:AD|RG)-\d+\b")
    for r in active:
        for cited in set(pat.findall(r["text"])) - known:
            out.append(f"W105 {r['id']} cites unknown record {cited}")
    # a retired record has no successor: a live doc citing it cites law that no longer exists
    hist = tuple(cfg.paths[r].rstrip("/") for r in APPEND_ONLY if cfg.form(r)[0] == "file")
    for r in gone:
        if r["status"] == "Retired" and not r["by"]:
            for f in readers(cfg, r["id"]):
                if not f.startswith(hist) and f != cfg.rel(r["path"]):
                    out.append(f"W106 {f} cites retired record {r['id']} (no successor) — drop the citation or cite the owner")
    # frontmatter contract: the id in the file matches its name; required fields; vocabularies
    req = cfg.get("records", "required", {})
    for r in active + gone:
        rel, fm = cfg.rel(r["path"]), r["fm"]
        if fm.get("ID") and fm["ID"] != r["file_id"]:
            out.append(f"E105 {rel}: ID `{fm['ID']}` does not match the file name")
        if r in active:  # archived records are frozen history: required fields bind live law only
            out += [f"E105 {rel}: frontmatter `{k}` missing" for k in req.get(r["kind"], []) if not fm.get(k)]
        if fm.get("Date") and fm["Date"] != "unrecorded" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fm["Date"]):
            out.append(f"E105 {rel}: Date `{fm['Date']}` is not YYYY-MM-DD")
        # Severity binds live law only, exactly like `required` above: an archived record is
        # frozen history and its frontmatter cannot be edited (`genome rec supersede` moves the
        # file; it does not rewrite it). Checking the enum on `gone` records therefore produces a
        # permanently red gate with no escape hatch: the only way to clear E105 on an archived
        # record with a bad casing would be to rewrite immutable history. Measured 2026-11-21:
        # RG-001 archived with Severity "medium" (lowercase), superseded by RG-002 with "Medium",
        # and E105 kept firing on the archive. Required fields are already guarded by `if r in
        # active` above; severity was not, which is an inconsistency rather than a policy.
        if r in active and r["sev"] and r["sev"] not in SEVERITIES:
            out.append(f"E105 {rel}: Severity `{r['sev']}` not in {SEVERITIES}")
    # supersession is two-sided: a record that supersedes X names a retired X
    by_id = {r["id"]: r for r in active + gone}
    for r in active:
        for t in re.findall(rf"{re.escape(rec_prefix(cfg))}(?:AD|RG)-\d+", r["fm"].get("Supersedes", "")):
            if t not in by_id:
                out.append(f"E106 {r['id']} supersedes {t}, which no record or archive holds")
            elif by_id[t] in active:
                out.append(f"E106 {r['id']} supersedes {t}, which is still active — `genome rec supersede {t} --by {r['id']}`")
    # governance map: every active record is named by the doctrine outside its generated zones
    gov = cfg.get("records", "governed_by")
    if gov:
        text = read(cfg.root / gov)
        for _, (_, body) in zones(text).items():
            text = text.replace(body, "")
        for r in active:
            if not re.search(rf"\b{re.escape(r['id'])}\b", text):
                out.append(f"E107 {r['id']} is governed by no row of {gov} — name it where its topic lives")
    for target, names in record_zone_targets(cfg).items():
        z = zones(read(cfg.root / target))
        for n in names:
            want = RENDER[n](cfg) if n in RENDER else ""
            if n not in RENDER:
                out.append(f"E104 {target}: unknown zone `{n}` (known: {', '.join(RENDER)})")
            elif n in z and z[n][1] != want + ("" if want.endswith("\n") else "\n"):
                out.append(f"E104 {target}: zone `{n}` is stale — `genome rec emit`")
            elif n not in z and (active or gone) and (not cfg.legacy or cfg.zones_declared):
                out.append(f"E104 {target}: zone `{n}` absent — `genome rec emit`")
    return out


def figure_re(cfg: Cfg) -> re.Pattern:
    return re.compile(cfg.get("research", "figure_pattern", r"(?<![\w.])[+\-−]?\d+(?:\.\d+)?\s?%"))


def class_re(cfg: Cfg) -> re.Pattern:
    cl = cfg.get("research", "classes", list(CLASSES))
    return re.compile(r"\[(" + "|".join(map(re.escape, cl)) + r")\]")


def research_surfaces(cfg: Cfg) -> list[Path]:
    s = cfg.get("research", "surfaces")
    return cfg.globs(s) if s else [cfg.path(r) for r in ("state", "agents") if cfg.has(r)]


def quarantine_surfaces(cfg: Cfg) -> list[Path]:
    """Where a quarantined figure may not appear: the research surfaces plus every skill reference and audit that
    quotes measurements (RG-040). The narrow `surfaces` key left the skill references unguarded, so a struck figure
    could be re-quoted there with no check."""
    s = cfg.get("research", "quarantine_surfaces")
    return cfg.globs(s) if s else research_surfaces(cfg)


def quarantined(cfg: Cfg) -> list[tuple[str, str]]:
    if not cfg.has("quarantine"):
        return []
    # only the figures table: a quarantine file may carry other tables, whose first column is not figures
    return [(t, r[0]) for h, rs in tables(cfg.path("quarantine")) if not h or re.search(r"figure", h[0], re.I)
            for r in rs for t in re.findall(r"`([^`]+)`", r[0])]


def lint_research(cfg: Cfg) -> list[str]:
    out = []
    fig, cls = figure_re(cfg), class_re(cfg)
    q = quarantined(cfg)
    qpath = cfg.path("quarantine").resolve()
    for f in quarantine_surfaces(cfg):
        text = read(f)
        text = blank_zones(text)
        for h, a, b, body in md_sections(text, "(top)"):
            if f in set(research_surfaces(cfg)) and fig.search(body) and not cls.search(body) and not cls.search(h):
                n = a + next(i for i, ln in enumerate(body.splitlines()) if fig.search(ln))
                out.append(f"W201 {cfg.rel(f)}:{n} figure without an evidence class in section '{h[:50]}'")
        if f.resolve() != qpath:
            pats = [(t, re.compile(r"(?<![\w.])" + re.escape(t) + r"(?![\w])")) for t, _ in q]
            for n, ln in enumerate(text.splitlines(), 1):
                for t, rx in pats:
                    if rx.search(ln):
                        out.append(f"E202 {cfg.rel(f)}:{n} quotes quarantined figure `{t}` — strike it")
    if cfg.has("prereg"):
        latest: dict[str, list[str]] = {}
        for r in rows(cfg.path("prereg")):
            if len(r) >= 3:
                latest[r[1].strip("`")] = r
        for spec, r in latest.items():
            p = cfg.root / spec
            if not p.is_file():
                out.append(f"E203 pre-registration `{spec}` is missing")
            elif r[2].strip("`") not in spec_hashes(p.read_bytes()):
                out.append(f"E203 pre-registration `{spec}` changed after freezing — revert it, or re-freeze with a reason")
    if cfg.has("hypotheses"):
        reg, vocab = Register(cfg, "hypotheses"), hyp_vocab(cfg)
        for r in reg.rows:
            if reg.col("status") is None or len(r) < 2:
                break
            hid, st = r[0], status_word(reg.get(r, "status"))
            if st not in vocab:
                out.append(f"E204 hypothesis {hid}: status `{reg.get(r, 'status')[:40]}` does not start with one of "
                           f"{vocab} (research.hyp_statuses adds words)")
            if st in HYP_TERMINAL and reg.col("evidence") is not None:
                ok, bad = evidence_refs(cfg, reg.get(r, "evidence") + " " + reg.get(r, "status"))
                if not ok:
                    out.append(f"E205 hypothesis {hid}: {st} without evidence (a backticked path or `worklog NNNN`)")
                out += [f"E205 hypothesis {hid}: evidence {e} missing" for e in bad]
            if st == "rejected" and reg.col("reopen") is not None and reg.get(r, "reopen") in ("", "—"):
                out.append(f"E206 hypothesis {hid}: rejected without a re-open condition")
    return out


def hyp_vocab(cfg: Cfg) -> tuple[str, ...]:
    return HYP_VOCAB + tuple(cfg.get("research", "hyp_statuses", []))


def live_surfaces(cfg: Cfg, files: list[str]) -> list[str]:
    s = {cfg.rel(p) for p in cfg.globs(cfg.get("ops", "link_surfaces", []))}
    s |= {cfg.rel(p) for p in listed_docs(cfg)}
    s |= {cfg.paths[r] for r in ("agents", "state", "entry", "ownership_map", "runbook") if cfg.has(r)}
    roots = cfg.get("ops", "code_roots", [])
    s |= {f for f in files if any(gmatch(f, g, cfg) for g in roots) and not is_archived(cfg, f)}
    if "records" in cfg.modules:
        s |= {cfg.rel(r["path"]) for r in records(cfg)}
    return sorted(s)


def lint_ops(cfg: Cfg) -> list[str]:
    out = []
    files = tracked(cfg)
    names = files
    ign = cfg.ignore()
    # ownership map: every owner-location doc is listed
    if cfg.has("ownership_map"):
        mp = read(cfg.path("ownership_map"))
        exempt = set(cfg.get("ops", "owner_exempt", []))
        for g in cfg.get("ops", "owner_globs", []):
            for f in files:
                if gmatch(f, g, cfg) and f not in exempt and not is_archived(cfg, f) \
                        and f not in mp and f"`{Path(f).name}`" not in mp:
                    out.append(f"E301 {f} is in an owner location but not listed in {cfg.paths['ownership_map']}"
                                f"{_owner_row_hint(cfg)}")
    # links across surfaces
    for rel in sorted(set(cfg.rel(p) for p in cfg.globs(cfg.get("ops", "link_surfaces", []))) |
                      ({cfg.paths["ownership_map"]} if cfg.has("ownership_map") else set())):
        for n, t in pointers(read(cfg.root / rel), ign, tuple(cfg.get("ops", "link_prefixes", []))):
            if "/" in t and not pointer_exists(cfg, t, names) and not list(cfg.root.glob(t)):
                out.append(f"E303 {rel}:{n} cites `{t}`, which does not exist")
    # unreachable code
    globs = cfg.get("ops", "code_globs", [])
    if globs:
        code = [f for f in files if any(gmatch(f, g, cfg) for g in globs) and not is_archived(cfg, f)]
        by_stem: dict[str, list[str]] = {}
        for f in code:
            by_stem.setdefault(Path(f).stem, []).append(f)
        tok = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

        def refs(p: str) -> set[str]:
            # Two passes (pioneer-qf kernel fix, ported 2026-12-23): exact identifier
            # tokens first, then the file's full basename stem as a substring — a
            # hyphenated module (`my-tool.py`) is never a token, so its stem can only
            # be found by text, and an E304 false positive is a file archived while
            # still live.
            text = read(cfg.root / p)
            out = {c for t in set(tok.findall(text)) for c in by_stem.get(t, ())}
            for stem, paths in by_stem.items():
                if stem and stem in text:
                    out |= set(paths)
            return out

        live = live_surfaces(cfg, files)
        seen: set[str] = set()
        todo: set[str] = set(live) & set(code)
        todo |= set().union(*(refs(r) for r in live if (cfg.root / r).is_file())) if live else set()
        while todo:
            f = todo.pop()
            if f not in seen:
                seen.add(f)
                todo |= refs(f) - seen
        out += [f"E304 {f} is reachable from no live surface — archive it or cite it from its owner" for f in
                sorted(set(code) - seen)]
    out += lint_external(cfg)
    out += lint_coverage(cfg)
    # tracked bulk — committed files only: an uncommitted bulk file on disk is work in
    # progress, not yet "tracked in git" (same rule as E035/E316/E317/E318).
    bulk, big = cfg.get("ops", "bulk_globs", []), cfg.get("ops", "max_bytes", 0)
    allow = set(cfg.get("ops", "bulk_allow", []))
    for f in tracked_committed(cfg):
        if f in allow:
            continue
        if any(gmatch(f, g, cfg) for g in bulk):
            out.append(f"E305 {f} is regenerable bulk tracked in git — `git rm --cached` + .gitignore")
        elif big:
            try:
                sz = (cfg.root / f).stat().st_size
            except OSError:
                continue
            if sz > big:
                out.append(f"E305 {f} is {sz / 1e6:.1f} MB > {big / 1e6:.0f} MB and not in ops.bulk_allow")
    out += lint_agent_residue(cfg)
    out += lint_binary_bloat(cfg)
    out += lint_runtime_state(cfg)
    out += lint_vendored_cli(cfg)
    return out


# E316: agent-tool residue — the scratch/state dirs coding agents leave behind.
# A tracked `.claude/` or `.serena/` is machine-local state committed as if it
# were project truth; the fix is always `git rm --cached` + .gitignore, with
# `ops.agent_residue_exempt` for a dir a repo deliberately tracks.
_AGENT_RESIDUE_DIRS = frozenset((".claude", ".omo", ".cortexkit", ".scratch", ".wrangler",
                                 ".continue", ".cursor", ".serena", ".memsearch",
                                 ".jcode-scratch", ".freebuff", ".contexty"))
_AGENT_RESIDUE_FILES = frozenset((".token-savior-cache.json",))
_AGENT_RESIDUE_PREFIXES = (".aider",)


def _agent_residue(rel: str) -> bool:
    parts = rel.split("/")
    base = parts[-1]
    if base in _AGENT_RESIDUE_FILES or base.startswith(_AGENT_RESIDUE_PREFIXES):
        return True
    return any(seg in _AGENT_RESIDUE_DIRS or seg.startswith(_AGENT_RESIDUE_PREFIXES)
               for seg in parts[:-1])


def lint_agent_residue(cfg: Cfg) -> list[str]:
    """E316: tracked agent-tool residue. Git-tracked only — in a non-git tree
    nothing is 'tracked', and a scratch dir on disk is not yet a defect."""
    if not is_git(cfg):
        return []
    exempt = cfg.get("ops", "agent_residue_exempt", [])
    if isinstance(exempt, str):
        exempt = [exempt]
    out = []
    for f in tracked_committed(cfg):
        if not _agent_residue(f):
            continue
        if any(gmatch(f, g, cfg) for g in exempt):
            continue
        out.append(f"E316 {f} is agent-tool residue tracked in git — `git rm --cached` it "
                   f"and ignore it, or declare the path in ops.agent_residue_exempt")
    return out


# E317: binary/audit bloat the configured bulk_globs do not name. Three nets beyond
# E305: the extended binary extensions (parquet/pkl/npz were already coverable via
# ops.bulk_globs — onnx/ex5/ex4/h5 are the ones no repo remembers to declare),
# `*.log` inside a dump directory (audit litter is regenerable at ANY size — a
# context-pack SEND.log is small but still not project truth), and dump
# directories whose other CONTENTS are individually small but collectively a dump.
_E317_BINARY_EXTS = frozenset((".parquet", ".pkl", ".npz", ".onnx", ".ex5", ".ex4", ".h5"))
_E317_DUMP_DIRS = frozenset(("audit", "audits", "ops_audit", "visual-audit"))


def lint_binary_bloat(cfg: Cfg) -> list[str]:
    """E317: regenerable bulk tracked in git that ops.bulk_globs/max_bytes miss.
    `ops.bulk_allow` exempts a sanctioned path exactly as it does for E305."""
    big = int(cfg.get("ops", "max_bytes", 0) or 0)
    allow = set(cfg.get("ops", "bulk_allow", []))
    out = []
    for f in tracked_committed(cfg):
        if f in allow or any(gmatch(f, g, cfg) for g in allow):
            continue
        if Path(f).suffix.lower() in _E317_BINARY_EXTS:
            out.append(f"E317 {f} is a tracked binary bulk file ({Path(f).suffix}) — "
                       f"`git rm --cached` + .gitignore, or ops.bulk_allow with a reason")
            continue
        in_dump = any(seg in _E317_DUMP_DIRS for seg in f.split("/")[:-1])
        if Path(f).suffix.lower() == ".log" and in_dump:
            out.append(f"E317 {f} is a tracked log inside a dump directory — "
                       f"`git rm --cached` + .gitignore, or ops.bulk_allow with a reason")
            continue
        if big and in_dump:
            try:
                sz = (cfg.root / f).stat().st_size
            except OSError:
                continue
            if sz > big:
                out.append(f"E317 {f} is {sz / 1e6:.1f} MB inside a dump directory "
                           f"(> ops.max_bytes) — `git rm --cached` + .gitignore")
    return out


# E318: runtime state committed as source. `.genome/` is the tool's own state
# dir, `*.genome-lock`/`*.genome-tmp` are its atomic-write litter, `*.pyc` is
# interpreter cache — none of it is ever project truth.
def lint_runtime_state(cfg: Cfg) -> list[str]:
    """E318: tracked runtime-state files. Git-tracked only, like E316."""
    if not is_git(cfg):
        return []
    out = []
    for f in tracked_committed(cfg):
        base = f.rsplit("/", 1)[-1]
        if f.startswith(".genome/") or base.endswith((".genome-lock", ".genome-tmp", ".pyc")):
            out.append(f"E318 {f} is runtime state tracked in git — `git rm --cached` it "
                       f"and ignore it (`genome state migrate` does both)")
    return out


# E319: a vendored CLI whose bytes are not the release it claims. `scripts/genome`
# or `bin/genome` declares `VERSION = "..."`; if that version is in the release
# ledger but the file's sha256 is not that release's checksum — and no
# `[core] vendored_cli_patch` declaration explains the delta — the copy is stale
# or hand-edited and every lint it runs is against unknown code.
def lint_vendored_cli(cfg: Cfg) -> list[str]:
    """E319: vendored `scripts/genome`/`bin/genome` checksum vs `scripts/releases.txt`.
    A version NOT in the ledger is skipped — an unreleased/local stamp has nothing
    to compare against (that is `installs verify`'s question, not lint's)."""
    ledger = _release_ledger()
    if not ledger:
        return []
    out = []
    for rel in ("scripts/genome", "bin/genome"):
        p = cfg.root / rel
        if not p.is_file():
            continue
        try:
            head = p.read_text(errors="replace")[:8192]
        except OSError:
            continue
        m = re.search(r'^VERSION = "([^"]+)"', head, re.M)
        if not m:
            continue  # a launcher stub (bin/genome wrapper) declares no version
        ver = m.group(1)
        known = ledger.get(ver, "")
        if not known:
            continue
        try:
            sha = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            continue
        if sha.startswith(known):
            continue
        if _declares_local_patch(cfg.root):
            continue
        out.append(f"E319 {rel} claims VERSION {ver} but its bytes differ from the release "
                   f"ledger and no [core] vendored_cli_patch is declared — `genome upgrade "
                   f"--apply`, restore the released bytes, or declare the patch")
    return out


def _allowed_root_scripts(cfg: Cfg) -> list[str]:
    """Root-entrypoint globs the typology profile declares (infra-docker's
    `deploy-*.sh`): a declared root script is never 'a script no role points at'.
    Empty when typology is undeclared — the exemption exists only where declared."""
    try:
        v = resolve_typology(cfg).get("allowed_root_scripts") or []
    except Exception:
        return []
    return [str(g) for g in v] if isinstance(v, list) else [str(v)]


def lint_external(cfg: Cfg) -> list[str]:
    """A tracked symlink out of the repo makes it depend on one machine and lets outside text steer it."""
    ok, out = cfg.get("ops", "external_ok", []), []
    for ln in sh(cfg.root, "git", "ls-files", "-s").splitlines():
        if not ln.startswith("120000"):
            continue
        f = ln.split("\t", 1)[1]
        try:
            (cfg.root / f).resolve().relative_to(cfg.root.resolve())
        except ValueError:
            if not any(gmatch(f, g, cfg) for g in ok):
                out.append(f"E307 {f} is a symlink out of the repo (-> {os.readlink(cfg.root / f)}): vendor it, "
                           "remove it, or list it in ops.external_ok")
    return out


def files_of_units(cfg: Cfg, globs_: list[str]) -> list[str]:
    """Tracked files matching the coverage-unit globs. A unit is one source file:
    the lexical name a doc must carry is its stem (`agent/run.rs` -> `run`)."""
    out = []
    for f in tracked(cfg):
        if any(gmatch(f, g, cfg) for g in globs_):
            out.append(f)
    return sorted(out)


def cites(body: str, rel: str, name: str) -> bool:
    """Does this page REALLY cite the unit? A full repo path, or the module
    token as its own word. Deliberately not a bare substring: `space` is an
    English word, so `space in body` passes for a page that never mentions
    `space.rs`. Measured 2026-11-17: 267 of 926 units passed that way."""
    if rel in body:
        return True
    token = name + ".rs"
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])", body) is not None


def lint_coverage(cfg: Cfg) -> list[str]:
    """E311: every code unit is named by at least one doc in `ops.coverage_surfaces`.

    A mechanism library's real failure mode is SILENT: a page goes stale, or a new
    subsystem ships and nobody writes its page, and nothing anywhere says so. The
    ownership map (`E301`) only asks whether a doc is LISTED; this asks the other
    direction — whether a code unit is COVERED — which is the half a reader feels.
    The rule is deliberately lexical (the unit's name appears in the doc), because
    a semantic "is this documented well enough" check cannot be a gate; depth is a
    reviewer's judgement, existence is mechanical.
    """
    surfaces = cfg.get("ops", "coverage_surfaces", [])
    units = cfg.get("ops", "coverage_units", [])
    if not surfaces or not units:
        return []
    # Rows are "<path> -> <reason>" (2026-11-17 iter-2554): the reason lives
    # INSIDE the string so the gate can check it. The old trailing-comment form
    # was unreadable by any gate, so its "owned by X" claims went unverified.
    exempt = {row.split("->", 1)[0].strip() for row in cfg.get("ops", "coverage_exempt", [])}
    # 2026-11-17 iter-2554: an exemption REASON is a claim, so it is checked.
    # The original rows said "owned by docs/library/X.md" while X never named
    # the unit -- 18 rows of unauditable paperwork, exactly what genome.toml's
    # own comment forbids ("an exemption nobody audits is an E311 false
    # negative with better manners"). Rule: if the reason names a library page,
    # that page must really contain the unit, or the exemption is a lie.
    reason_by_unit: dict[str, str] = {}
    for row in cfg.get("ops", "coverage_exempt", []):
        if "->" in row:
            unit, why = row.split("->", 1)
            reason_by_unit[unit.strip()] = why.strip()
    label = cfg.get("ops", "coverage_label", "docs")
    docs = {cfg.rel(p): read(p) for p in cfg.globs(surfaces) if (cfg.root / p).is_file()}
    if not docs:
        return [f"E311 ops.coverage_surfaces matches no file — the coverage gate has nothing to read"]
    out = []
    for rel in files_of_units(cfg, units):
        name = Path(rel).stem
        if rel in exempt:
            why = reason_by_unit.get(rel, "")
            named = [p for p in docs if p in why]
            # The lexical unit a reader looks for is the COMMAND for a CLI
            # wrapper (`cmd_auth.rs` is found as `auth`, its command name), and
            # the module stem for everything else. Comparing `cmd_auth` against
            # the page is the wrong string: cli-surface.md documents the command.
            probe = name[4:] if name.startswith("cmd_") else name
            if named and not any(probe in docs[p] for p in named):
                out.append(f"E311 {rel} is exempt as 'owned by {named[0]}' but that page never names "
                           f"`{name}` — put the unit in the page or fix the exemption reason")
            continue
        if is_archived(cfg, rel):
            continue
        # 2026-11-17 iter-2556: a BARE STEM is not a citation. The original
        # check was `name in body`, so `space.rs` passed because "space" is an
        # English word and `parse.rs` passed because "parse" appears in prose --
        # MEASURED: 267 of 926 units passed that way, on coincidence. A citation
        # is now the full repo path, or the module token as its own backticked
        # word (`gateway_session.rs`), which is what a reader would search for.
        if not any(cites(body, rel, name) for body in docs.values()):
            out.append(f"E311 {rel} is named by no {label} page — cite its path or "
                       f"`{name}.rs`, or add it to ops.coverage_exempt with the reason")
    return out


def lint_doc_claims(cfg: Cfg) -> list[str]:
    """E312: a doc's DERIVED claim about the code disagrees with the code.

    A prose inventory of the code drifts in both directions — it keeps entries that
    were deleted and misses entries that were added — and reading the list and
    judging it "looks right" is how that happens (the reason
    `scripts/check-doc-claims.sh` exists at all). That script has been right and
    UNRUN for weeks: it is wired only into the slow `self-test.sh`, so the drift it
    detects sat in `AGENTS.md` until something ran it by hand. Measured 2026-11-17:
    `CLI (52 command variants)` against 53 in the `Commands` enum, the list missing
    `continue`, and `66 TUI modules (328 .rs files)` against 68 and 342.

    This runs the SAME script rather than reimplementing its derivations, so there is
    one authority for each claim instead of two that can disagree. `ops.doc_claims`
    names it; a repo without one simply has no such gate.
    """
    script = cfg.get("ops", "doc_claims", "")
    if not script:
        return []
    p = cfg.root / script
    if not p.is_file():
        return [f"E312 ops.doc_claims names missing `{script}`"]
    r = sh(cfg.root, "bash", script)
    return [f"E312 {ln}" for ln in r.splitlines() if ln.startswith("DRIFT")]


def lint_library_pages(cfg: Cfg) -> list[str]:
    """E313: a library page breaks its own internal contract.

    E303 catches a stale PATH, and E312 catches a wrong COUNT, but neither notices
    that a page lost its `Source:` header, dropped its `Owns:` / `Not for:`
    boundary, broke a sibling link, or put a tool name in a heading that no module
    registers. Those four are the library's whole promise to a reader -- "this page
    owns this question, and the symbols it names are real" -- and before this gate
    they were checkable only by reading all 35 pages one at a time.

    Like E312, this runs the script that already implements the checks rather than
    reimplementing them, so the gate and the tool a human runs cannot disagree.
    The script decides its own failure signal (a line starting `NO-` or
    `UNKNOWN-` or `DEAD-`), so the contract between them is one line of output
    rather than an exit code alone.
    """
    script = cfg.get("ops", "library_pages", "")
    if not script:
        return []
    p = cfg.root / script
    if not p.is_file():
        return [f"E313 ops.library_pages names missing `{script}`"]
    r = sh(cfg.root, "bash", script)
    # Every failure signal the script can print. Listed rather than prefix-matched
    # so a NEW check in the script fails loudly here instead of silently not
    # gating (the same trap E312 documents).
    bad = ("NO-SOURCE", "NO-OWNS", "NO-NOTFOR", "NO-INTENTION", "UNKNOWN-TOOL", "DEAD-LINK")
    unknown = [ln for ln in r.splitlines() if ln[:2].isupper() and "  " in ln[:14]
               and ln.split("  ")[0] not in ("library-check:", "INFO", "NOTE")]
    out = [f"E313 {ln}" for ln in r.splitlines() if ln.startswith(bad)]
    # A line the script prints that this list does not recognise is itself a defect
    # in the gate: it would otherwise pass unnoticed.
    for ln in unknown:
        if not ln.startswith(bad) and "  " in ln and ln.split("  ")[0] not in ("library-check:",):
            out.append(f"E313 unknown failure signal from {script}: {ln.strip()}")
    return out


def lint_gates_present(cfg: Cfg) -> list[str]:
    """E314: a gate script no longer CONTAINS one of its checks.

    A rebase onto a peer's reorganized tree silently drops same-region edits, and a
    gate that loses a check still exits 0 -- so the loss is invisible. Proven twice
    on 2026-11-17: iter-2551 (verify-library.sh reverted to a phantom-name allowlist)
    and iter-2549 (check-doc-claims.sh lost its library tool-count block, then a wrong
    count 106-vs-105 sat undetected). `scripts/check-gates-present.sh` asserts each
    gate script still contains the semantic core of every check, so deletion fails
    here instead of passing unnoticed. Like E312/E313 it RUNS the script rather than
    reimplementing it, so the gate and the tool a human runs cannot disagree.
    """
    script = cfg.get("ops", "gates_present", "")
    if not script:
        return []
    p = cfg.root / script
    if not p.is_file():
        return [f"E314 ops.gates_present names missing `{script}`"]
    r = sh(cfg.root, "bash", script)
    return [f"E314 {ln}" for ln in r.splitlines() if ln.startswith("MISSING-MARKER")
            or ln.startswith("MISSING-GATE") or ln.startswith("FORBIDDEN-MARKER")]


def misplaced_paths(cfg) -> list[str]:
    """Root files that no role points at.

    With an explicit ops.root_files the rule is the strict allow-list it has
    always been. With the derived default the rule is scoped to documents,
    because a Cargo.toml, a LICENSE and a genome.toml are the repo's own
    machinery and flagging them would train the agent to ignore the check.

    A TOMBSTONE IS NOT MISPLACED. Measured 2026-10-31 on the live fleet: the
    post-upgrade sweep found `E306 PLAN_SESSION_PICKER_UPGRADE.md: no role
    points here` in operant, on a file that is exactly what the archive
    workflow writes — a root-level pointer whose whole job is to say "this
    moved to docs/archive/X". Flagging it makes the one prescribed act
    (move the document, leave the pointer) an error, so the operator's choices
    reduce to committing the error or deleting the pointer and losing the
    breadcrumb. Every other check already honours the marker: `lint_core`
    skips a tombstoned plan in its duplicate-title pass (line 162 above), and
    E005 fires when something *points* at one. This is that exemption, in the
    place that decides, so `lint_root_placement` and `close` share it.
    """
    legal = legal_root_files(cfg)
    root_scripts = _allowed_root_scripts(cfg)
    derived = cfg.get("ops", "root_files") is None
    out = []
    for f in sh(cfg.root, "git", "ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        if not f or "/" in f:
            continue
        if not (cfg.root / f).is_file():
            continue    # a staged deletion is not a file in the wrong place
        name = f.rsplit("/", 1)[-1]
        if name.startswith(".") or name in legal:
            continue
        if root_scripts and any(gmatch(f, g, cfg) for g in root_scripts):
            continue    # a declared root entrypoint (typology allowed_root_scripts)
        if derived and not name.lower().endswith((".md", ".markdown")):
            continue
        if is_tombstone(read(cfg.root / f)):
            continue    # a pointer into docs/archive is where it belongs
        out.append(f)
    return sorted(out)


def legal_root_files(cfg) -> set[str]:
    """The root-level files this repo may have.

    Derived when the repo has not said otherwise: the conventional root docs
    plus every role this repo has moved to the root. ops.root_files, when set,
    REPLACES the derived set, so an existing config keeps exactly the behaviour
    it was written for.
    """
    explicit = cfg.get("ops", "root_files")
    if explicit is not None:
        return set(explicit)
    out = set(CONVENTIONAL_ROOT_DOCS)
    for role in cfg.paths:
        if cfg.form(role)[0] != "file":
            continue
        p = cfg.paths[role].split("#", 1)[0]
        if "/" not in p:
            out.add(p)
    return out


def lint_root_placement(cfg: Cfg) -> list[str]:
    """A file may only live where a role points at.

    One source of truth: `misplaced_paths` decides, this reports. The lint and
    `close` must agree — a file the lint calls misplaced and a file `close`
    refuses to name for commit are the same set, or the lint is advisory.
    """
    return [f"E306 {rel}: no role points here{_place_hint(cfg, rel)}"
            for rel in misplaced_paths(cfg)]


def lint_dir_state(cfg: Cfg) -> list[str]:
    """W015 a flat directory with no index; W016 near-duplicate live docs; W017 a stray script or unmapped dir.

    All three ask "where does this live, and can a reader tell?", and all three are
    answered from declarations the repo already made — never from a second policy that
    could disagree with the first. W015 reuses E656's `role_homes` exemption
    (src/09b_integrity.py): a genome role directory is created empty and fills as the
    work happens, so treating one as fan-out would fire on `docs/` and `blueprints/`
    of every repo on earth. W017 reuses `legal_root_files`, the same derived
    allow-list `misplaced_paths` reads, so the lint and `close` can never disagree
    about what is stray. W016 generalises the duplicate-title rule `lint_core`
    already applies to dated plans (line ~206), because a repo that must keep one
    owner per question among `docs/plans/` must not keep two owners elsewhere.

    The `ops` keys are what gate these three, and they are absent by default: a repo
    that has declared no directory policy is not lectured about one.
    """
    out: list[str] = []
    # -- W015: fan-out. Counted from the filesystem, because a directory that holds
    #    25 untracked scratch files is exactly the one this check exists for.
    cap = int(cfg.get("ops", "max_flat_files", 20) or 20)
    roles = cfg.get("ops", "dir_roles", {}) or {}
    role_homes = {Path(str(cfg.path(r))).resolve() for r in cfg.paths}
    legal = legal_root_files(cfg)
    root_scripts = _allowed_root_scripts(cfg)
    for dirpath, dirnames, filenames in os.walk(cfg.root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith((".", "__")))
        d = Path(dirpath)
        rel = cfg.rel(d)
        if rel in ("", ".") or d.resolve() in role_homes or rel.startswith(("docs/archive", "docs/kb")):
            continue
        live = [f for f in filenames if not f.startswith((".", "..."))]
        if len(live) > cap and not (d / "README.md").exists() and not (d / "INDEX.md").exists():
            out.append(f"W015 {rel}/ holds {len(live)} files with no README.md or INDEX.md (> "
                       f"ops.max_flat_files = {cap}) — write an index that says what belongs here, "
                       f"or split it into sub-directories")
    # -- W017: a file or a top-level directory no role points at.
    for f in sh(cfg.root, "git", "ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        if not f or "/" in f or not (cfg.root / f).is_file():
            continue
        name = f.rsplit("/", 1)[-1]
        if name.startswith(".") or name in legal or not name.lower().endswith((".py", ".sh", ".ps1")):
            continue
        if root_scripts and any(gmatch(f, g, cfg) for g in root_scripts):
            continue    # a declared root entrypoint (typology allowed_root_scripts)
        if is_tombstone(read(cfg.root / f)):
            continue    # a pointer into docs/archive is where it belongs
        if roles:
            out.append(f"W017 {f} is a script no role points at — `genome place --file {f}` names "
                       f"its canonical home (ops.dir_roles is declared)")
        else:
            out.append(f"W017 {f} is a script no role points at — move it under the directory that "
                       f"owns its question, or declare it in ops.root_files")
    for dirpath, dirnames, _ in os.walk(cfg.root):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "__"))]
        for dn in dirnames:
            d = Path(dirpath) / dn
            if cfg.rel(d).count("/") != 0:
                continue
            rel = cfg.rel(d)
            if rel in ("", ".") or rel in roles or d.resolve() in role_homes:
                continue
            out.append(f"W017 {rel}/ is a top-level directory no role points at — "
                       f"`genome place --file {rel}/` names its canonical home, or add it to "
                       f"ops.dir_roles")
    # -- W016: near-duplicate live docs. Archive, worklog and record dirs hold
    #    history by design, so they are exempt; a living doc with a twin is the defect.
    thr = float(cfg.get("ops", "doc_dup_threshold", 0.6) or 0.6)
    docs = cfg.path("docs")
    # Both the docs tree and the root: a stray `deploy-guide.md` beside `deployment.md`
    # in the repo root is the same duplication, and the root is where sprawl lands first.
    cands = sorted(docs.rglob("*.md")) if docs.is_dir() else []
    cands += [f for f in sorted(cfg.root.glob("*.md")) if f.is_file()]
    live_docs = []
    _recs = cfg.path("records") if "records" in cfg.paths else None
    _rec_rel = cfg.rel(_recs).rstrip("/") if _recs is not None else None
    for f in cands:
        rel = cfg.rel(f)
        if rel.startswith(("docs/archive", "docs/kb")):
            continue
        if _rec_rel and (rel == _rec_rel or rel.startswith(_rec_rel + "/")):
            continue
        if rel.rsplit("/", 1)[-1] in ("INDEX.md", "RECORDS.md"):
            continue
        body = read(f)
        if is_tombstone(body):
            continue
        h1 = next((ln for ln in body.splitlines() if ln.startswith("# ")), "")
        heads = {re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", "", ln.lstrip("# ").lower())).strip()
                 for ln in body.splitlines() if ln.startswith(("## ", "### "))} - {""}
        words = set(re.findall(r"[a-z0-9]{4,}", h1.lower()))
        live_docs.append((rel, words, heads))
    for i in range(len(live_docs)):
        for j in range(i + 1, len(live_docs)):
            a, b = live_docs[i], live_docs[j]
            if a[1] and b[1] and (a[1] & b[1]) and len(a[1] & b[1]) / len(a[1] | b[1]) >= thr:
                out.append(f"W016 `{a[0]}` and `{b[0]}` answer the same question — keep one owner, "
                           f"link the other")
            elif a[2] and b[2] and len(a[2] & b[2]) / len(a[2] | b[2]) >= thr:
                out.append(f"W016 `{a[0]}` and `{b[0]}` share {len(a[2] & b[2])} section headings "
                           f"(>= {thr:.0%}) — they are one document split in two")
    return out


def lint_dir_names(cfg: Cfg) -> list[str]:
    """E308: a directory whose name breaks a declared pattern, or collides with a sibling.

    The absorbed workspace-lint validator carried two checks genome had no answer
    for. Both are about a directory's NAME, not its contents, so neither belongs
    in `dir_suffixes` (what may live inside) or `dir_requires` (what must exist).

    **Patterns** (`ops.dir_name_patterns`) catch names that are illegal by
    convention rather than by placement: leading/trailing whitespace, a stray
    prefix left by a copy, an unnormalized unicode dash. A pattern like
    `^\\s|\\s$` is the usual one, but any regex the repo declares is honoured, so
    a project with its own naming law states it once instead of in prose.

    **Collisions** (`ops.dir_name_exempt` may name one) are surfaced separately
    because they are the half people do not expect. Two directories whose names
    differ only by case, whitespace or a zero-width mark are one directory to a
    reader and two to git: `PHANTOM` beside `phantom`, or `Docs` beside `docs`.
    Git tracks both, they never merge, and every agent that opens one wonders
    which is live. No config declares a collision, which is why it is reported
    with no pattern at all — but the exemption still applies, because a repo that
    carries `fonts/Font` and `fonts/font` on purpose has said so, and a gate that
    cannot be satisfied stops being read.
    """
    out = []
    pats = cfg.get("ops", "dir_name_patterns", [])
    exempt = cfg.get("ops", "dir_name_exempt", [])

    def pattern_bad(d: str) -> str | None:
        for p in pats:
            try:
                if re.search(p, d):
                    return p
            except re.error:
                continue    # a bad pattern is a config error reported by lint, not a crash here
        return None

    # Siblings are grouped and THEN judged, rather than judged in walk order. Two
    # directories that normalize to one name are a group, and a group is reported
    # once: naming every member would print N lines for one defect, and reporting
    # only the pair the readdir happened to yield first would make the answer
    # depend on the filesystem. os.walk's order is the directory's, not ours.
    for dirpath, dirnames, _ in os.walk(cfg.root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith((".", "__")))
        groups: dict[str, list[str]] = {}
        for d in dirnames:
            # Case, whitespace and the invisible marks are folded, because
            # `PHANTOM-PHASE` and `PHANTOM\u2010PHASE` are one directory to a reader
            # and two to git. `\u200b` is stripped rather than normalized to keep the
            # CLI import-free for the class that actually occurs.
            groups.setdefault(d.casefold().strip().replace(" ", "").replace("\u200b", ""), []).append(d)
        for norm, members in groups.items():
            rels = [cfg.rel(Path(dirpath) / d) for d in members]
            # A colliding group is judged on its NON-EXEMPT members. Exempting one
            # name is a statement about that name, not about its siblings: a repo with
            # `fonts/Font` and `fonts/font` on purpose exempts them, and a stray third
            # is still reported. Fewer than two non-exempt members is not a defect.
            live = [(r, d) for r, d in zip(rels, members)
                    if not any(gmatch(r, g, cfg) for g in exempt)]
            if not live:                     # the whole group is exempt: nothing to judge
                continue
            if len(live) == 1:
                # the pattern half: a NAME the project forbids, wherever it sits
                p = pattern_bad(live[0][1])
                if p:
                    out.append(f"E308 {live[0][0]}/ matches ops.dir_name_patterns `{p}` — rename it")
                continue
            # the collision half: one group, one line, every non-exempt member named
            names = ", ".join(f"{r}/" for r, _ in live)
            out.append(f"E308 {names} normalize to the same directory name — merge them, "
                       f"rename one, or add an ops.dir_name_exempt entry")
            # a pattern in a colliding group is still worth saying: fixing the
            # spelling does not fix the collision, but it is the same file's fault
            for r, d in live:
                p = pattern_bad(d)
                if p:
                    out.append(f"E308 {r}/ matches ops.dir_name_patterns `{p}` — rename it")
    return out


def lint_tracked_but_ignored(cfg: Cfg) -> list[str]:
    """E309: a file git tracks and .gitignore ignores at the same time.

    `git ls-files -i -c --exclude-standard` names tracked files matching an
    ignore pattern. Both facts are true simultaneously, which is the defect:
    tracking wins on `git status`, so the file is committed and diffed as normal,
    while the ignore rule that supposedly excludes it applies to nothing. Every
    generator that writes that path produces an untracked sibling beside a
    tracked one, and the next `git add` of the directory adds the wrong file.

    This is NOT E305 (regenerable bulk in git) and NOT E306 (misplaced file):
    both of those run `ls-files -co` and answer what is tracked; only `-i` names
    the contradiction, which is why the check did not exist. Genome never passed
    `-i`, so no lint path could see it.

    The remedy is the one the absorbed validator gave, and it is a git decision,
    not a rename: `git rm --cached` keeps the working file and stops tracking
    it, which is what an ignore rule that already matches it wants.
    """
    out = []
    allow = set(cfg.get("ops", "bulk_allow", []))
    for f in sh(cfg.root, "git", "ls-files", "-i", "-c", "--exclude-standard", "-z").split("\0"):
        f = f.strip()
        if not f or not (cfg.root / f).exists():
            continue    # a staged deletion is already the resolution
        if f in allow or any(gmatch(f, g, cfg) for g in allow):
            continue
        out.append(f"E309 {f} is tracked and also matches .gitignore — `git rm --cached {f}` "
                   f"(keeps the file, stops the contradiction)")
    return out


def lint_sensitive(cfg: Cfg) -> list[str]:
    """E310: a `.env` or sensitive-dictionary file is tracked, staged, or unignored on disk.

    Local `.env`/`.env.*` files are allowed on disk ONLY when properly git-ignored.
    Example templates (`.env.example`, `.env.sample`, `.env.template`, plus any
    `sensitive.example_exemptions`) are always exempt so normal project templates never
    false-positive. Non-git directories have no `.gitignore` contract and are skipped.
    """
    if not is_git(cfg):
        return []
    seen: dict[str, set[str]] = {}

    def _scan(cmd: tuple[str, ...], state: str, require_exists: bool = False) -> None:
        raw = sh(cfg.root, *cmd)
        for f in raw.split("\0"):
            f = f.strip()
            if not f:
                continue
            if require_exists and not os.path.lexists(cfg.root / f):
                continue
            reason = sensitive_match(f, cfg)
            if reason:
                seen.setdefault(f, set()).add(state)

    _scan(("git", "ls-files", "-z"), "tracked", require_exists=True)
    _scan(("git", "diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z"), "staged", require_exists=False)
    _scan(("git", "ls-files", "--others", "--exclude-standard", "-z"), "unignored", require_exists=True)

    out: list[str] = []
    for f in sorted(seen):
        states = "/".join(sorted(seen[f]))
        reason = sensitive_match(f, cfg) or "sensitive pattern"
        if "tracked" in seen[f] or "staged" in seen[f]:
            fix = f"`git rm --cached {f}` + add to .gitignore (and rotate if ever committed/pushed)"
        else:
            fix = f"add `{f}` (or its pattern) to .gitignore or move it outside the repo (`chmod 600`)"
        out.append(f"E310 {f} is {states} and {reason} — {fix}")
    return out


# W018: GitHub Actions quota guard (operator ruling 2026-12). Private-repo
# minutes are metered, and an agent's bare `git push` must never be what spends
# them — so a workflow may only fire on things the operator deliberately
# causes: a `v*` tag push, a manual `workflow_dispatch`, a GitHub `release`, a
# `workflow_call`/`workflow_run` chained off one of those, or an issue/PR-comment
# surface. Everything automatic — push to branches, pull_request*, schedule,
# merge_group — runs on every commit and is the burn the ruling removed.
# `on:` is parsed as TEXT (the CLI is stdlib-only, no YAML): both the flow form
# (`on: [push, pull_request]`) and the block form are read; a `push:` counts as
# compliant only when its own block narrows to `tags:` with no `branches` /
# `branches-ignore` — `push:` bare or branch-scoped fires on commits.
_CI_AUTO_EVENTS = {"pull_request", "pull_request_target", "pull_request_review",
                   "pull_request_review_comment", "schedule", "merge_group"}
_ON_LINE = re.compile(r"(?m)^\s*[\"']?on[\"']?\s*:(.*)$")
_EVT_KEY = re.compile(r"^ {2}([A-Za-z_]+)\s*:")


def _workflow_auto_events(text: str) -> set:
    """The automatic triggers a workflow file declares, as a set of event names.

    `push` appears in the set only when it is NOT tags-only: a bare `push:`, a
    flow-list `on: [push]`, or a block carrying `branches`/`branches-ignore`
    (with or without `tags`) all fire on commits. `tags:`-only push, and the
    operator-caused events (workflow_dispatch/call/run, release, issues,
    comment surfaces), never appear.
    """
    m = _ON_LINE.search(text)
    if not m:
        return set()
    inline = m.group(1).strip()
    if inline.startswith("["):
        events = set(re.findall(r"[A-Za-z_]+", inline))
        return (events & _CI_AUTO_EVENTS) | ({"push"} if "push" in events else set())
    if inline and not inline.startswith("#"):
        # `on: push` / `on: workflow_dispatch` scalar form
        events = set(re.findall(r"[A-Za-z_]+", inline.split("#", 1)[0]))
        return (events & _CI_AUTO_EVENTS) | ({"push"} if "push" in events else set())
    # Block form: event keys sit at two-space indent under `on:`.
    body, indent = [], None
    for ln in text[m.end():].splitlines()[1:]:
        if not ln.strip():
            continue
        cur = len(ln) - len(ln.lstrip())
        if indent is None:
            indent = cur
        if cur < indent:
            break
        body.append(ln)
    events, push_bad = set(), False
    i = 0
    while i < len(body):
        km = _EVT_KEY.match(body[i])
        if not km:
            i += 1
            continue
        ev = km.group(1)
        # collect this event's sub-block (deeper-indented lines)
        sub = []
        j = i + 1
        while j < len(body) and (not body[j].strip() or
                                 len(body[j]) - len(body[j].lstrip()) > 2):
            sub.append(body[j])
            j += 1
        events.add(ev)
        if ev == "push":
            joined = "\n".join(sub)
            has_tags = re.search(r"^\s+tags\s*:", joined, re.M) is not None
            has_branches = re.search(r"^\s+branches(-ignore)?\s*:", joined, re.M) is not None
            # A push block with neither tags nor branches still fires on every
            # push; tags AND branches together still fires on branch pushes.
            push_bad = push_bad or not (has_tags and not has_branches)
        i = j
    bad = events & _CI_AUTO_EVENTS
    if push_bad:
        bad = bad | {"push"}
    return bad


def lint_ci_triggers(cfg: Cfg) -> list[str]:
    """W018: a workflow with an automatic trigger spends metered minutes on bare pushes.

    Warn, not error: public repos meter nothing, and a repo whose CI genuinely
    gates every commit declares the exemption in `ops.ci_trigger_exempt`
    (fnmatch globs over `.github/workflows/` paths). The check exists so the
    2026-12 quota ruling is visible in `genome lint` instead of living only in
    commit messages — and so an agent that adds a `push:` trigger is named.
    """
    wfdir = cfg.root / ".github" / "workflows"
    if not wfdir.is_dir():
        return []
    exempt = cfg.get("ops", "ci_trigger_exempt", [])
    if exempt is True:
        # `ci_trigger_exempt = true` exempts the whole repo — the kernel's own ruling
        # for a repo whose CI genuinely gates every commit (OD-2, 2026-12-23).
        return []
    if isinstance(exempt, str):
        exempt = [exempt]
    out = []
    for f in sorted(wfdir.glob("*.y*ml")):
        rel = cfg.rel(f)
        if any(gmatch(rel, g, cfg) for g in exempt):
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        bad = _workflow_auto_events(text)
        if bad:
            out.append(f"W018 {rel} auto-fires on {', '.join(sorted(bad))} — metered Actions "
                       f"minutes burn on every push/PR/schedule; keep `v*` tags + "
                       f"workflow_dispatch, or exempt via ops.ci_trigger_exempt")
    return out


def lint_layout(cfg: Cfg) -> list[str]:
    """Where files may live: root allow-list, per-directory suffixes, required per-directory files, stale terms."""
    out = []
    # A runtime database tracked in git is a binary diff nobody reviews and a merge
    # nobody can resolve, and it changes on every run. It is unconditional on purpose:
    # when it lived in `lint_ops` it never ran, because few repos enable the `ops`
    # module — measured on this repo, whose `modules` are core/records/integrity.
    # `.genome/` is the tool's own state dir and is already ignored, so it needs no
    # exemption here; `ops.bulk_allow` exempts a state dir the repo chose on purpose.
    allow = set(cfg.get("ops", "bulk_allow", []))
    for f in sh(cfg.root, "git", "ls-files", "-c", "--exclude-standard", "-z").split("\0"):
        f = f.strip()
        if not f or not (cfg.root / f).exists() or f.lower().endswith(tuple(HEAVY_DIRS)):
            continue
        if f in allow or any(gmatch(f, g, cfg) for g in allow):
            continue
        if f.lower().endswith((".db", ".sqlite", ".sqlite3")):
            out.append(f"E022 {f} is a runtime database tracked in git — it changes on every run and "
                       f"merges as a conflict nobody can resolve; `git rm --cached {f}` (keeps the "
                       f"file) and move it outside the repo, under `.genome/`, or into a gitignored "
                       f"state dir")
    out += lint_root_placement(cfg)   # its legal set is derived, so it runs with no config
    roots, suf = cfg.get("ops", "root_files"), cfg.get("ops", "dir_suffixes", {})
    req, stale = cfg.get("ops", "dir_requires", {}), cfg.get("ops", "stale_terms", [])
    # the ops-only half stays gated on its keys: a repo that declares no directory
    # policy is never lectured about one, and root placement runs regardless above.
    if not (suf or req or stale):
        return out
    files = [f for f in sh(cfg.root, "git", "ls-files", "-co", "--exclude-standard", "-z").split("\0") if f]
    files = [f for f in files if (cfg.root / f).is_file()]
    for f in files:
        name = f.rsplit("/", 1)[-1]
        if "truncated" in name or name.startswith("..."):
            out.append(f"E306 {f}: named like a truncation artefact")
        key = max((d for d in suf if f.startswith(d.rstrip("/") + "/")), key=len, default=None)
        if key is not None and suf[key] != "*" and not f.endswith(tuple(suf[key])):
            out.append(f"E306 {f}: suffix not allowed under {key} ({', '.join(suf[key])})")
    for pat, need in req.items():
        for d in sorted(p for p in cfg.root.glob(pat.rstrip("/")) if p.is_dir() and not p.name.startswith((".", "__"))):
            if not (d / need).exists():
                out.append(f"E306 {cfg.rel(d)}/ has no {need}")
    exempt = cfg.get("ops", "stale_exempt", [])
    for term in stale:
        rx = re.compile(r"(?<![\w/.-])" + re.escape(term))  # not inside a longer path (its archived copy)
        for f in sh(cfg.root, "git", "grep", "-l", "-F", "-e", term, "--", *STALE_DOCS).split():
            if f in ("genome.toml", "kb.toml") or is_archived(cfg, f) or any(gmatch(f, g, cfg) for g in exempt) \
                    or any(f.startswith(cfg.paths[r].rstrip("/") + "/") or f == cfg.paths[r]
                           for r in APPEND_ONLY if cfg.form(r)[0] == "file"):
                continue
            text = read(cfg.root / f)
            text = re.sub(r"(?ms)^##\s+Revisions\b.*?(?=^##\s|\Z)", "", text)  # revision lines are history
            if rx.search(text):
                out.append(f"E306 {f} names the stale path `{term}`")
    return out


def lint_agents(cfg: Cfg) -> list[str]:
    out = []
    d = cfg.path("workflows")
    if cfg.form("workflows")[0] == "file" and d.is_dir():
        for f in sorted(d.glob("*.md")):
            for r in rows(f):
                if len(r) > 3 and r[1] == "in-progress" and not re.search(r"claimed-by `[A-Za-z0-9_.@-]+`", r[3]):
                    out.append(f"E008 {f.name} {r[0]}: in-progress without a well-formed claim (`genome claim`)")
    return out


def lint_outline(cfg: Cfg) -> list[str]:
    """The same E-rule the records zones use, so a stale outline fails `genome lint` and
    `genome close` by the code a reader already knows, not a new one."""
    out = []
    for s in outline_stale(cfg):
        head = s.rsplit(" (", 1)[0]
        zone = head.rsplit("#", 1)[-1]
        out.append(f"E104 {head}: zone `{zone}` is stale — `genome outline`")
    return out


def lint_orphan_zones(cfg: Cfg) -> list[str]:
    """W509 goes the other direction from the stale-zone checks: a zone in a generated file
    that NO live emitter writes. Every check above iterates the declared views, so it is
    structurally blind to a zone whose view was deleted - which is exactly the hole that let
    an empty table sit in a generated doc after the audit told the repo to remove the view.
    `genome emit` drops what it can prove derived; a hand-edited orphan is reported, never
    deleted."""
    return [f"W509 {z} is a generated zone no declared view writes — `genome emit` drops it (never hand-delete it)"
            for z in orphan_zones(cfg)]


CHECKS = {"core": lint_core, "records": lint_records, "research": lint_research, "ops": lint_ops,
          "agents": lint_agents, "outline": lint_outline,
          # guard/daemon own no lint surface — they are runtime opt-ins (the guard
          # IS the check; the daemon serves queries). The entries exist so a repo
          # that enables them does not KeyError the module loop.
          "guard": lambda cfg: [], "daemon": lambda cfg: []}


def run_lint(cfg: Cfg, only: str | None = None, *, include_app: bool = True) -> list[str]:
    """Every enabled module's findings.

    `include_app=False` skips the [app] toolchain phases — build/test/lint of the app
    itself. Those phases are the slowest part of a lint (this repo's own `test_genome.py`
    is ~84s) and they answer a gate question, so `wake` — whose whole job is to be fast —
    reads the cached verdict instead of re-running them.
    """
    out = []
    _v3s = globals().get("V3_STRUCTURED")   # schema_version=3 findings channel (18f_v3)
    if _v3s is not None:
        _v3s.clear()
    # `learn` is presence-gated on `[skills]` (Contract C): the section opts the
    # repo into the skill-debt surface without a modules-list edit, the same
    # shape `[layout]` uses — `enabled = false` still resolves `--only learn`
    # while the emitter itself stays silent.
    learn_on = bool(getattr(cfg, "skills", None))
    for mod in MODULES:
        if (mod in cfg.modules or (mod == "learn" and learn_on)) \
                and (only is None or only == mod):
            # `integrity` is the module that owns lint_app; skipping it skips the app
            # phases, and nothing else in that module is app-relative.
            if mod == "integrity" and not include_app:
                continue
            out += CHECKS[mod](cfg)
    if only is None:
        out += lint_kinds(cfg) if cfg.kinds else []
        out += lint_drift(cfg)
        # the directory-topology checks are `ops`-owned but gated on their own keys, so
        # a repo that declares no `[ops]` directory policy is never lectured about one.
        # They run here rather than inside `lint_ops` because they are the half of the
        # ops module that must be paid for only when something was declared.
        if cfg.get("ops", "max_flat_files") is not None or cfg.get("ops", "dir_roles") is not None \
                or cfg.get("ops", "doc_dup_threshold") is not None:
            out += lint_dir_state(cfg)
        # declarative governance (ported from pioneer-qf's fork): silent when undeclared
        out += lint_hooks(cfg)        # E211: a declared hook that can inject nothing
        out += lint_currency(cfg)     # W202: banned vocabulary outside its exemptions
        out += lint_rules(cfg)        # E213: a declared rule that can never fire
        out += lint_alternation(cfg)  # W203: the open alternation cycles
        if isinstance(getattr(cfg, "typology", None), dict) and cfg.typology:
            out += lint_typology_profile(cfg)   # E607/W607: declared-name checks, enabled or not
            if cfg.typology.get("enabled"):
                out += lint_typology(cfg)
        if cfg.get("code_budgets", "enabled", False):
            out += lint_code_budgets(cfg)
        # `[extensions]` is presence-gated like `learn`: the section declares the
        # seam, GENOME_ALLOW_EXTENSIONS=1 decides whether repo-local code runs.
        out += lint_extensions(cfg)
        out += lint_orphan_zones(cfg)
    return out


def _lint_parts(f: str) -> tuple[str, str, str]:
    """(code, severity, text) for one finding line.

    Classic codes are `E|W|I` + 3 digits; the schema_version=3 modules (18f_v3)
    mint `OB###`/`PR###` codes whose first letter is not a severity. Those are
    governance-spine rules: an objective missing its board approval or a process
    with no entrypoint is a defect, so they read as errors. The text channel
    prints the line verbatim either way — this only decides the bucket."""
    code = f.split(None, 1)[0]
    sev = SEVERITY.get(code[0])
    if sev is None:
        sev = "error" if code.startswith(("OB", "PR")) else "warning"
    return code, sev, f[len(code):].strip()


def cmd_lint(args) -> None:
    cfg = find_cfg()
    fast = getattr(args, "fast", False)
    if args.only:
        # `learn` resolves on `[skills]` presence even when it is not in
        # [genome] modules — same presence-gate run_lint applies.
        if not (args.only == "learn" and getattr(cfg, "skills", None)):
            cfg.need(args.only)
    found = run_lint(cfg, args.only, include_app=not fast)
    unfiltered_n = len(found)  # pre-filter total; a --code filter must not be able to claim "clean"
    hidden_counts = None      # set only when a filter hid actionable findings; carried in --json
    if args.code:
        # A code that matches nothing is a fact the caller needs. Measured 2026-11-03: this
        # repo's own `core.gate` listed `E601 E603 E604 E605 E606 E607 E608` after the
        # integrity module took the E65x range, and every one of them matched NOTHING — the
        # gate looked green and was checking eight conditions that no longer existed. A typo'd
        # or retired code in a gate makes it weaker in silence, which is the one failure a gate
        # must not have. The test is deliberately unfiltered-relative rather than against a
        # hardcoded registry: a registry would itself drift, and "this filter matched nothing
        # while findings exist" is the fact that matters.
        filtered = [f for f in found if f.startswith(tuple(args.code))]
        # The note fires only when the unfiltered lint holds an ACTIONABLE finding. An I651
        # fingerprint is not one: a repo whose only finding is the toolchain info line is
        # effectively clean, and nagging it about a filter would be the same defect the note
        # exists to prevent — a message nobody can act on. `--code I` matches those.
        if not filtered and any(_lint_parts(f)[1] in ("error", "warning") for f in found):
            # The note names no code at all. A code in the text would be matched by the very
            # filter that did not match: `lint --code E015` on an E015-free tree would read
            # "E015" in the note and conclude the stale finding was present. Measured
            # 2026-11-03 — the first form of this note broke redteam3 exactly that way.
            #
            # The severity COUNTS are safe to name (they are counts, not codes) and they are
            # the whole point: a gate that reads "lint: clean" while the tree holds a real
            # error is the silent weakening this note exists to prevent. Measured 2026-11-03.
            hid_e = sum(1 for f in found if _lint_parts(f)[1] == "error")
            hid_w = sum(1 for f in found if _lint_parts(f)[1] == "warning")
            hid = [f"{hid_e} error(s)", f"{hid_w} warning(s)"]
            hid = ", ".join(p for p in hid if not p.startswith("0"))
            # JSON stdout is a CONTRACT: an agent pipes it into json.loads(). Measured
            # 2026-11-04 — this note was printed to stdout ahead of the document, so
            # `lint --json --code <dead>` emitted two lines and every consumer's
            # json.loads(stdout) raised. The defect predates -72; the fix does not.
            #
            # The note stays on STDOUT in the text form — that is where it has always
            # been, and redteam3 reads stdout for it. Only the JSON form moves it to
            # stderr, because there stdout is the document and nothing else may share
            # it. The counts travel INSIDE the document as `hidden`, where a consumer
            # can act on them instead of merely reading them.
            if args.json:
                hidden_counts = {"errors": hid_e, "warnings": hid_w}
                print(f"note: the given --code filter matched no finding — the unfiltered lint reports "
                      f"{hid} (`genome lint --all` to see them)", file=sys.stderr)
            else:
                hidden_counts = None
                print(f"note: the given --code filter matched no finding — the unfiltered lint reports "
                      f"{hid} (`genome lint --all` to see them)")
        else:
            hidden_counts = None
        found = filtered
    # Three severities, and only one of them stops the build. An `I` finding is a
    # fact an operator should see (this repo declares a Rust build but no cargo
    # binary is on PATH) that no check can call a defect: flagging it as a warning
    # would train the reader to ignore warnings, and as an error it would block a
    # commit for something the environment, not the repo, owns.
    parts_l = [_lint_parts(f) for f in found]
    errs = [f for f, (_, s, _) in zip(found, parts_l) if s == "error"]
    infos = [f for f, (_, s, _) in zip(found, parts_l) if s == "info"]
    warns = [f for f, (_, s, _) in zip(found, parts_l) if s == "warning"]
    if args.json:
        doc = {"errors": len(errs), "warnings": len(warns), "info": len(infos), "modules": sorted(cfg.modules),
               "findings": [{"code": c, "severity": s, "text": t} for c, s, t in parts_l]}
        # schema_version=3 modules (src/18f_v3.py) additionally emit STRUCTURED
        # findings — {code, severity, path, record_id, why, fix_hint} — for
        # consumers like dept_lint that need fields, not prose. Absent when empty.
        structured = globals().get("V3_STRUCTURED") or []
        if structured:
            doc["structured"] = list(structured)
        # The hidden counts ride along so a JSON consumer sees what the filter hid, rather
        # than reading an empty findings list as a clean tree. Absent, not zero, when
        # nothing was hidden — "hidden: {errors: 0}" would read as "the filter hid nothing
        # worth naming" and blur the difference between no filter and a clean tree.
        if hidden_counts:
            doc["hidden"] = hidden_counts
        jprint(doc)
        raise SystemExit(ERR if errs and not args.advisory else 0)
    by: dict[str, list[str]] = {}
    for f in sorted(found):
        by.setdefault(_lint_parts(f)[0], []).append(f)
    for code, items in by.items():  # capped per code: lint output is read by agents, every line costs
        for f in items if args.all else items[:5]:
            print(f)
        if not args.all and len(items) > 5:
            print(f"{code} ... {len(items) - 5} more (`genome lint --code {code} --all`)")
    parts = [f"{len(errs)} error(s)"]
    if warns:
        parts.append(f"{len(warns)} warning(s)")
    if infos:
        parts.append(f"{len(infos)} info")
    # The [app] verdict is cached here, and ONLY here or in `close`: those are the two
    # commands that ran the build/test phases unfiltered, so they are the ones that may
    # name the verdict for them. A `--only`/`--code` run did not see the whole tree and
    # must not stamp it. Measured 2026-12-02: `write_app_cache` had zero callers, so
    # wake's cached line read "not run" forever and the ~84s phase ran for no reader.
    if not args.only and not args.code:
        write_app_cache(cfg, found, head_sha(cfg))
    # "clean" is a claim about the tree, not about the filter. When a --code filter is
    # in force and something was hidden by it, saying "clean" is a lie a gate log will be
    # read as truth — the exact failure this path is documented against. Measured 2026-11-03.
    hidden = bool(args.code) and len(found) < unfiltered_n
    print(f"lint: {', '.join(parts)} [{', '.join(sorted(cfg.modules))}]"
          if found else f"lint: clean{' (filtered)' if hidden else ''} [{', '.join(sorted(cfg.modules))}]")
    raise SystemExit(ERR if errs and not args.advisory else 0)


