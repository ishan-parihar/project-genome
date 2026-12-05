# ---------------------------------------------------------------- declarative governance
# Ported from pioneer-qf's genome_lib fork (2026-12-05, operator ruling: port hooks+rules
# to the kernel before the fork retires). Four mechanisms, all SILENT WHEN UNDECLARED so
# the rest of the fleet is untouched:
#
#   [hooks.<cmd>]      BM25 corpus injection into wake/ask/close/plan/q/rec/hyp/prereg
#   [rules.<id>]       declarative artefact refusals at plan / hyp.add / prereg.freeze
#   [ops] alternation_*  open-cycle gate: a round's synthesis must be integrated first
#   [ops] currency_*   banned-vocabulary lint over declared normative surfaces
#
# The fork hardcoded pioneer-qf paths and vocabulary; the port takes them from config so
# the mechanism is fleet-generic and each repo declares its own corpus, rules and terms.

_HOOK_TOKEN = re.compile(r"[a-z0-9_]+")


def _hook_toks(s: str) -> list[str]:
    return _HOOK_TOKEN.findall(s.lower())


def _hook_bm25(query: list[str], docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Okapi BM25, stdlib only, deterministic."""
    if not docs:
        return []
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n or 1.0
    df: dict[str, int] = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    scores = [0.0] * n
    for i, d in enumerate(docs):
        dl = len(d) or 1
        counts: dict[str, int] = {}
        for t in d:
            counts[t] = counts.get(t, 0) + 1
        for q in query:
            if q not in counts:
                continue
            idf = math.log(1 + (n - df.get(q, 0) + 0.5) / (df.get(q, 0) + 0.5))
            tf = counts[q]
            scores[i] += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl))
    return scores


def _hook_corpus(root: Path, spec: str) -> list[Path]:
    """Resolve one corpus entry: a path or a glob. `role:<role>` is resolved by the caller."""
    hits = sorted(root.glob(spec))
    return [h for h in hits if h.is_file()]


def hook_lines(cfg, subcommand: str, query: str) -> tuple[list[str], list[str]]:
    """(pointer lines, problems) for one subcommand. Problems are returned, never swallowed.

    `chunk = "table_row"` indexes the rows of a markdown table separately, because a lens
    register whose lenses share one `## ` heading is N controls behind one pointer.
    """
    problems: list[str] = []
    hook = (getattr(cfg, "hooks", None) or {}).get(subcommand)
    if not hook:
        return [], []
    if not isinstance(hook, dict):
        return [], [f"[hooks] {subcommand}: the table is not a table"]
    specs = hook.get("corpus") or []
    if not specs:
        return [], [f"[hooks] {subcommand}: declares no corpus -- a hook that injects nothing is the "
                    f"defect this exists to prevent"]
    chunk = hook.get("chunk", "section")
    k = int(hook.get("k", 3))
    minimum = float(hook.get("min_score", 0.0))
    query = str(hook.get("query") or query)
    entries: list[tuple[str, str, str]] = []
    for spec in specs:
        if spec.startswith("role:"):
            role = spec[5:]
            v = cfg.paths.get(role, "")
            spec = v.split(":", 1)[-1].split("#", 1)[0] if v else ""
            if not spec:
                problems.append(f"[hooks] {subcommand}: corpus role:{role} names no role file")
                continue
        paths = _hook_corpus(cfg.root, spec)
        if not paths:
            problems.append(f"[hooks] {subcommand}: corpus {spec} resolves to no file")
            continue
        for p in paths:
            rel = str(p.relative_to(cfg.root))
            if chunk == "table_row":
                for n, ln in enumerate(p.read_text(errors="replace").splitlines(), 1):
                    if ln.lstrip().startswith("|") and ln.count("|") >= 3:
                        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                        body = " | ".join(c for c in cells if c)
                        entries.append((rel, f"{rel}:{n}", body))
            else:
                for head, a, b, body in md_sections(p.read_text(errors="replace"), "(top)"):
                    entries.append((rel, f"{rel}:{a}-{b} § {head or '(no heading)'}", body))
    docs = [_hook_toks(f"{h} {b}") for _, h, b in entries]
    scores = _hook_bm25(_hook_toks(query), docs)
    out = []
    for i in sorted(range(len(entries)), key=lambda j: scores[j], reverse=True)[:k]:
        if scores[i] <= minimum:
            continue
        rel, head, body = entries[i]
        # The FORBIDS clause is the control's teeth; a pointer without it is vocabulary.
        forbids = ""
        if chunk == "table_row":
            cells = [c.strip() for c in body.split("|")]
            if len(cells) > 3 and cells[3]:
                forbids = " — FORBIDS: " + cells[3][:160]
        else:
            m = re.search(r"FORBIDS?\s*:\s*([^|\n]+)", body)
            if m and m.group(1).strip():
                forbids = " — FORBIDS: " + m.group(1).strip()[:160]
        out.append(f"  {scores[i]:5.2f}  {head}{forbids}")
    return out, problems


def _inject(cfg, subcommand: str, query: str, *, stream=None) -> bool:
    """Print the pointer block for a subcommand. Returns True iff a hook fired cleanly.

    FAIL-CLOSED: a declared hook whose corpus does not resolve is reported to the caller's
    stream AND returned False, so `close` can mark the run red. `stream` exists because a
    hook that prints to stdout corrupts `--json` output — JSON callers pass sys.stderr.
    """
    out = stream or sys.stdout
    lines, problems = hook_lines(cfg, subcommand, query)
    for p in problems:
        print(p, file=out)
    if lines:
        print(f"\n## INJECTED CONTEXT ({subcommand}) — pointers, not copies; read the owner", file=out)
        print("\n".join(lines), file=out)
    return bool(lines) and not problems


# ---------------------------------------------------------------- declarative rules
#
# THE SHAPE. `[rules.<id>]` with:
#   owner          the record that states the rule (a pointer, never a copy)
#   when           subcommands that must satisfy it ("hyp.add, prereg.freeze, plan")
#   scope          globs the rule reads (the surfaces it governs)
#   require_fields a field the artefact must carry
#   forbid         a regex the artefact must not match
#   message        what to tell the author when it fires
#
# SILENT WHEN UNDECLARED: a repo with no `[rules]` gets no new behaviour.


def declared_rules(cfg: Cfg) -> dict:
    return getattr(cfg, "rules", None) or {}


def check_rules(cfg: Cfg, when: str, text: str) -> list[str]:
    """The refusals for one subcommand. Empty list means the artefact satisfies every rule."""
    out = []
    for rid, spec in sorted(declared_rules(cfg).items()):
        if not isinstance(spec, dict):
            out.append(f"E212 [rules.{rid}] is not a table")
            continue
        triggers = [t.strip() for t in str(spec.get("when", "")).split(",") if t.strip()]
        if when not in triggers:
            continue
        msg = spec.get("message") or f"violates [rules.{rid}] (owner: {spec.get('owner', '?')})"
        for field in (spec.get("require_fields") or []):
            if field and field not in text:
                out.append(f"E212 {msg} -- missing required field `{field}`")
        for pat in (spec.get("forbid") or []):
            if pat and re.search(pat, text):
                out.append(f"E212 {msg} -- matches forbidden pattern /{pat}/")
    return out


# ---------------------------------------------------------------- the alternation gate
#
# A round's synthesis must be INTEGRATED before the next round opens: the cycle binds both
# parties. `ops.alternation_cycles` is the glob naming round directories;
# `ops.alternation_settlement` names a JSON registry {"rows": [{"pack": name, "state", "why"}]}
# that settles pre-protocol rounds once, explicitly — fabricating INTEGRATION.md files for
# them would be the defect the protocol exists to prevent.


def settled_cycles(cfg: Cfg) -> dict:
    rel = cfg.get("ops", "alternation_settlement", None)
    p = cfg.root / rel if rel else None
    if not p or not p.is_file():
        return {}
    return {r["pack"]: r for r in json.loads(p.read_text()).get("rows", [])}


def open_cycles(cfg: Cfg) -> list[str]:
    """Cycles whose synthesis is not yet integrated, net of the settlement registry."""
    pattern = cfg.get("ops", "alternation_cycles", None)
    if not pattern:
        return []
    settled = settled_cycles(cfg)
    out = []
    for p in sorted(cfg.root.glob(pattern)):
        if p.is_file():
            continue
        if not (p / "VERIFICATION.md").is_file() and not (p / "RESPONSE.md").is_file():
            continue                       # never produced a synthesis: nothing to integrate
        if (p / "INTEGRATION.md").is_file() or p.name in settled:
            continue
        out.append(str(p.relative_to(cfg.root)))
    return out


def check_alternation(cfg: Cfg, when: str) -> list[str]:
    """The refusals. Empty when the operator has set no quota (the gate reports, never invents)."""
    quota = cfg.get("ops", "alternation_rd_quota", None)
    if quota in (None, "", 0):
        return []
    out = []
    opened = open_cycles(cfg)
    if when in ("round.open", "audit", "plan.audit") and opened:
        out.append(f"E214 REFUSED [alternation]: {len(opened)} open cycle(s) -- a round's synthesis is "
                   f"unintegrated ({', '.join(opened[:3])}). Write INTEGRATION.md naming the record or "
                   f"file each adopted finding changed before opening another round.")
    return out


def lint_alternation(cfg: Cfg) -> list[str]:
    """W203: the cycle state, reported whether or not a quota is set."""
    opened = open_cycles(cfg)
    if not opened:
        return []
    quota = cfg.get("ops", "alternation_rd_quota", None)
    tail = (f"and the operator's quota is {quota}, so the next round is REFUSED"
            if quota not in (None, "", 0) else
            "no quota is set (ops.alternation_rd_quota), so this is reported, not refused")
    return [f"W203 {len(opened)} open alternation cycle(s): {', '.join(opened[:4])} -- {tail}"]


def lint_rules(cfg: Cfg) -> list[str]:
    """E213: a declared rule naming a scope glob that matches nothing, or no `when`."""
    out = []
    for rid, spec in sorted(declared_rules(cfg).items()):
        if not isinstance(spec, dict):
            continue
        if not str(spec.get("when", "")).strip():
            out.append(f"E213 [rules.{rid}] declares no `when`, so it can never fire")
        for g_ in (spec.get("scope") or []):
            if not list(cfg.root.glob(g_)):
                out.append(f"E213 [rules.{rid}] scope {g_} matches no file")
    return out


# ---------------------------------------------------------------- banned vocabulary
#
# WHY THIS IS A LINT AND NOT A PROSE RULE. A ban enforced nowhere is vocabulary: a banned
# figure can sit in any file and lint reports clean. The check names the SURFACES that quote
# the vocabulary — it does not judge the sentence, which needs a reader.
#
# `ops.currency_terms` declares the banned vocabulary; `ops.currency_scope` the globs where
# the ban binds (new normative writing — never history, never calculators);
# `ops.currency_exempt` the surfaces that legitimately discuss the ban;
# `ops.frozen_globs` dated-frozen records, which are out of scope by mutability law.


def lint_currency(cfg: Cfg) -> list[str]:
    """W202: a normative surface quotes the declared banned vocabulary."""
    terms = [str(t) for t in (cfg.get("ops", "currency_terms", []) or [])]
    scope = list(cfg.get("ops", "currency_scope", []) or [])
    if not terms or not scope:
        return []
    exempt = set(cfg.get("ops", "currency_exempt", []) or [])
    frozen = list(cfg.get("ops", "frozen_globs", []) or [])
    pat = re.compile("|".join(re.escape(x) for x in terms))
    out = []
    for g_ in scope:
        for f in sorted(cfg.root.glob(g_)):
            if not f.is_file():
                continue
            rel = str(f.relative_to(cfg.root))
            if rel in exempt or any(fnmatch.fnmatch(rel, e) for e in exempt):
                continue
            if any(fnmatch.fnmatch(rel, fg) for fg in frozen):
                continue
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for n, ln in enumerate(text.splitlines(), 1):
                if pat.search(ln) and not ln.lstrip().startswith(("#", "//", ">", "|")):
                    out.append(f"W202 {rel}:{n} uses banned vocabulary ({pat.search(ln).group(0)}) "
                               f"-- exempt it in ops.currency_exempt with the reason, or rewrite")
                    break
    return out


def lint_hooks(cfg: Cfg) -> list[str]:
    """E211: a declared hook whose corpus resolves to nothing.

    A hook that cannot inject is a control an agent believes it has and does not.
    Silent when no hook is declared.
    """
    hooks = getattr(cfg, "hooks", None) or {}
    if not isinstance(hooks, dict):
        return ["E211 [hooks] is not a table"]
    out = []
    for cmd, hook in sorted(hooks.items()):
        if not isinstance(hook, dict):
            out.append(f"E211 [hooks.{cmd}] is not a table")
            continue
        specs = hook.get("corpus") or []
        if not specs:
            out.append(f"E211 [hooks.{cmd}] declares no corpus, so it can inject nothing")
            continue
        for spec in specs:
            if spec.startswith("role:"):
                role = spec[5:]
                v = cfg.paths.get(role, "")
                spec = v.split(":", 1)[-1].split("#", 1)[0] if v else ""
                if not spec:
                    out.append(f"E211 [hooks.{cmd}] corpus role:{role} names no role file")
                    continue
            if not _hook_corpus(cfg.root, spec):
                out.append(f"E211 [hooks.{cmd}] corpus {spec} resolves to no file")
    return out
