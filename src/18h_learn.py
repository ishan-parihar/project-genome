# ---------------------------------------------------------------- learn: skill-debt gate + learn-queue (Contract C / E21)
#
# Zero-LLM skill lifecycle, all deterministic:
#   * `[skills]` presence-gated lint: W032 warn / E036 error when git churn under
#     tracked_globs outgrows the last `genome skill-link` ledger anchor.
#   * `docs/skills/LEDGER.jsonl`: one hash-chained JSONL owned by this module —
#     anchor/chore rows (skill-link), proposal/verdict/receipt/dont_do rows
#     (learn-queue). Git-committed, so a fresh clone keeps its baseline.
#   * `genome learn-queue`: submit | list | validate | approve | reject | prune |
#     tiers | receipts. Staging lives under XDG state, never in the repo tree.
#   * skill-management hand-off (R12): global approvals materialize
#     ~/.agents/skills/<slug>/SKILL.md, then shell out to skill-lint (gate),
#     skillq --reindex and sync.sh --apply (exposure). genome never parses
#     manifest.yaml and never writes inside ~/.agents by hand — the CLI
#     boundary is the contract, and every call degrades to "pending" when the
#     host lacks the scripts.
#
# Stdlib only, Python >= 3.10 floor (the build's single-file artifact targets
# 3.11 AST; nothing here exceeds it). No LLM, no network, O(n) over <=
# library_cap skills — the #44771 curator-loop failure mode is impossible by
# construction.
#
# MIT attribution (Contract C.5 — see plugins/NOTICE):
#   skill_similarity  ported from UniM0cha/skill_similarity.py  (MIT License)
#   skill_guard       ported from UniM0cha/skill_guard.py       (MIT License)
#   deny/injection    scan patterns from hermes-codex-learning    (MIT License)
#   promotion ladder  ordering from pskoett learnings            (MIT License)
# okdk7788's similarity.ts supplied the unified Jaccard thresholds
# (name >= 0.5 OR desc >= 0.4); New-dev0's intake checks supplied the
# evidence/injection gate shape. Copyright (c) the respective holders.

import unicodedata

# ---------------------------------------------------------------- [skills] config
#
# Open sub-table (02_config stores it whole); this module validates keys itself
# and die()s on unknown — the E017 spirit kept module-local so 01_constants.py
# stays single-owner. Presence of the section is the opt-in: `enabled = false`
# declares the surface but keeps every check silent.

_SKILLS_DEFAULTS = {
    "enabled": True,
    "warn_commits": 8,
    "error_commits": 20,
    "warn_files": 15,
    "error_files": 40,
    "tracked_globs": ["skills/**", "SKILL.md", "**/SKILL.md", "agents/**"],
    "exclude_globs": ["skills/archive/**", "skills/vendor/**"],
    "ledger": "docs/skills/LEDGER.jsonl",
    "library_cap": 100,
    "stale_after_days": 30,
    "archive_after_days": 45,
    "active_archive_days": 90,
    "max_proposals": 5,
    "locked_skills": [],
}
_SKILLS_INT_KEYS = ("warn_commits", "error_commits", "warn_files", "error_files",
                    "library_cap", "stale_after_days", "archive_after_days",
                    "active_archive_days", "max_proposals")
_SKILLS_LIST_KEYS = ("tracked_globs", "exclude_globs", "locked_skills")


def _skills_cfg(cfg: Cfg) -> dict:
    raw = getattr(cfg, "skills", None) or {}
    if not isinstance(raw, dict):
        die("[skills] must be a TOML table", ERR)
    unknown = sorted(set(raw) - set(_SKILLS_DEFAULTS))
    if unknown:
        die(f"[skills] unknown key(s): {', '.join(unknown)} — allowed: "
            f"{', '.join(sorted(_SKILLS_DEFAULTS))}", ERR)
    out = dict(_SKILLS_DEFAULTS)
    out.update(raw)
    for k in _SKILLS_INT_KEYS:
        v = out[k]
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            die(f"[skills] {k} must be a non-negative integer", ERR)
    for k in _SKILLS_LIST_KEYS:
        v = out[k]
        if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
            die(f"[skills] {k} must be a list of non-empty strings", ERR)
        out[k] = [x.strip() for x in v]
    if not isinstance(out["enabled"], bool):
        die("[skills] enabled must be true or false", ERR)
    led = out["ledger"]
    if not isinstance(led, str) or not led.strip() or led.startswith("/") or ".." in led.split("/"):
        die("[skills] ledger must be a repo-relative path (no absolute, no ..)", ERR)
    return out


# ---------------------------------------------------------------- LEDGER.jsonl
#
# One append-only, hash-chained JSONL per repo. `hash` covers the canonical row
# without the hash field; `prev` is sha256 of the previous raw line (genesis
# "0"*64) — so deleting or reordering a line breaks every later prev, and
# editing a row breaks its own hash. Receipts/provenance are never pruned.

def _ledger_file(cfg: Cfg) -> Path:
    return cfg.root / _skills_cfg(cfg)["ledger"]


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _ledger_rows(cfg: Cfg) -> list[tuple[str, object]]:
    """[(raw_line, parsed_or_None)] — corrupt lines keep their raw text so the
    chain verifier can still name them."""
    p = _ledger_file(cfg)
    if not p.is_file():
        return []
    out = []
    for line in read(p).splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            out.append((s, json.loads(s)))
        except json.JSONDecodeError:
            out.append((s, None))
    return out


def _ledger_append(cfg: Cfg, fields: dict) -> dict:
    p = _ledger_file(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = _ledger_rows(cfg)
    seq = 1
    prev = "0" * 64
    for raw, obj in rows:
        if isinstance(obj, dict) and isinstance(obj.get("seq"), int):
            seq = max(seq, obj["seq"] + 1)
        prev = _sha(raw)  # prev binds the previous RAW line, corrupt or not
    clean = {k: v for k, v in fields.items() if k not in ("seq", "ts", "prev", "hash")}
    row = {"seq": seq, "ts": now(), **clean, "prev": prev}
    row["hash"] = _sha(_canon(row))
    line = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    with open(p, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return row


def _ledger_verify(cfg: Cfg) -> dict:
    rows = _ledger_rows(cfg)
    errors = []
    for i, (raw, obj) in enumerate(rows):
        if not isinstance(obj, dict):
            errors.append(f"line {i + 1}: not a JSON object")
            continue
        expect_prev = "0" * 64 if i == 0 else _sha(rows[i - 1][0])
        if obj.get("prev") != expect_prev:
            errors.append(f"line {i + 1}: prev mismatch (chain break)")
        body = {k: v for k, v in obj.items() if k != "hash"}
        if obj.get("hash") != _sha(_canon(body)):
            errors.append(f"line {i + 1}: hash mismatch (row edited)")
    return {"ok": not errors, "rows": len(rows), "errors": errors}


# ---------------------------------------------------------------- git debt measurement

def _learn_match(path: str, tracked: list, excluded: list, cfg: Cfg) -> bool:
    p = path.strip().lstrip("/")
    if not p:
        return False
    if any(gmatch(p, g, cfg) for g in excluded):
        return False
    return any(gmatch(p, g, cfg) for g in tracked)


def _learn_specs(scfg: dict) -> list[str]:
    return list(scfg["tracked_globs"]) + [f":(exclude){g}" for g in scfg["exclude_globs"]]


def _learn_commits(cfg: Cfg, base: str, scfg: dict) -> list[str] | None:
    rc, out, _ = sh_checked(cfg.root, "git", "rev-list", f"{base}..HEAD", "--",
                            *_learn_specs(scfg))
    if rc != 0:
        return None
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def _learn_files(cfg: Cfg, base: str, scfg: dict) -> list[str]:
    rc, out, _ = sh_checked(cfg.root, "git", "diff", "--name-only", "-M", base, "HEAD")
    if rc != 0:
        return []
    return sorted({ln.strip() for ln in out.splitlines()
                   if ln.strip() and _learn_match(ln, scfg["tracked_globs"],
                                                  scfg["exclude_globs"], cfg)})


def _learn_dirty(cfg: Cfg, scfg: dict) -> list[str]:
    rc, out, _ = sh_checked(cfg.root, "git", "status", "--porcelain")
    if rc != 0:
        return []
    out_paths = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        out_paths.append(path.strip().strip('"'))
    return [p for p in out_paths
            if _learn_match(p, scfg["tracked_globs"], scfg["exclude_globs"], cfg)]


_NO_SKILL_TRAILER = re.compile(r"(?im)^No-Skill-Change:[ \t]*\S")
_SKILL_MD_RE = re.compile(r"(^|/)SKILL\.md$")


def _commit_exempt(cfg: Cfg, sha: str) -> bool:
    """`No-Skill-Change:` trailer exempts churn — but NEVER a commit that adds a
    new **/SKILL.md (anti-abuse: forging the trailer cannot smuggle a skill in;
    rewriting history changes the anchor C anyway)."""
    msg = sh(cfg.root, "git", "log", "--format=%B", "-1", sha)
    if not _NO_SKILL_TRAILER.search(msg):
        return False
    added = sh(cfg.root, "git", "diff-tree", "--root", "--no-commit-id",
               "--name-only", "--diff-filter=A", "-r", sha)
    return not any(_SKILL_MD_RE.search(ln.strip())
                   for ln in added.splitlines() if ln.strip())


def _ledger_baseline(cfg: Cfg) -> dict | None:
    """Last anchor-equivalent row. Contract C.2 names kind:"anchor"; a
    `kind:"chore"` row (skill-link --no-skill-reason) is an explicit human
    statement that the intervening work needed no skill, so it anchors too —
    the audit trail is identical either way."""
    for _raw, obj in reversed(_ledger_rows(cfg)):
        if isinstance(obj, dict) and obj.get("kind") in ("anchor", "chore") \
                and obj.get("commit"):
            return obj
    return None


def lint_learn(cfg: Cfg) -> list[str]:
    if not getattr(cfg, "skills", None):
        return []
    scfg = _skills_cfg(cfg)
    if scfg["enabled"] is False or not is_git(cfg):
        return []
    base = _ledger_baseline(cfg)
    if base is None:
        return []  # no anchor yet: first `genome skill-link` establishes it
    commit = str(base.get("commit") or "")
    rc, _, _ = sh_checked(cfg.root, "git", "rev-parse", "--verify", "--quiet",
                          f"{commit}^{{commit}}")
    if rc != 0:
        return [f"W032 skill-debt: ledger anchor {commit[:12]} is unreachable "
                "(shallow clone or rewritten history) — re-run `genome skill-link`"]
    commits = _learn_commits(cfg, commit, scfg)
    if commits is None:
        return [f"W032 skill-debt: cannot diff anchor {commit[:12]}..HEAD — "
                "re-run `genome skill-link`"]
    n_commit = sum(0 if _commit_exempt(cfg, s) else 1 for s in commits)
    n_files = len(_learn_files(cfg, commit, scfg))
    dirty = _learn_dirty(cfg, scfg)
    err = n_commit > scfg["error_commits"] or n_files > scfg["error_files"]
    warn = n_commit > scfg["warn_commits"] or n_files > scfg["warn_files"]
    if not (err or warn):
        return []
    code = "E036" if err else "W032"
    msg = (f"{code} skill-debt: {n_commit} skill-touching commit(s), "
           f"{n_files} file(s) since `genome skill-link` anchor {commit[:12]}")
    if dirty:
        msg += f" (+{len(dirty)} uncommitted under tracked globs — not counted)"
    msg += (" — run `genome skill-link` to anchor, or add a "
            "`No-Skill-Change: <reason>` trailer to exempt a commit")
    return [msg]


# ---------------------------------------------------------------- `genome skill-link`

def cmd_skill_link(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    if not is_git(cfg):
        die("skill-link needs a git repo (`git rev-parse` failed)", ERR)
    rc, head, _ = sh_checked(cfg.root, "git", "rev-parse", "HEAD")
    head = head.strip()
    if rc != 0 or not head:
        die("skill-link needs at least one commit (no HEAD)", ERR)
    dirty = _learn_dirty(cfg, scfg)
    if dirty:
        die(f"skill-link refuses: {len(dirty)} uncommitted change(s) under "
            f"tracked_globs — commit or stash them first: {', '.join(dirty[:5])}", ERR)
    reason = getattr(args, "no_skill_reason", None)
    kind = "anchor"
    fields = {"commit": head}
    for key in ("commits", "skill", "new", "dir", "summary"):
        v = getattr(args, key, None)
        if v not in (None, "", False):
            fields[key] = v
    if reason is not None:
        reason = str(reason).strip()
        if not reason:
            die("skill-link --no-skill-reason requires a non-empty reason "
                "(a silent chore row is exactly the abuse it exists to prevent)", ERR)
        kind = "chore"
        fields["no_skill_reason"] = reason
    row = _ledger_append(cfg, {"kind": kind, **fields})
    result = {"ok": True, "kind": kind, "commit": head, "seq": row["seq"],
              "ledger": cfg.rel(_ledger_file(cfg)), "hash": row["hash"]}
    if getattr(args, "json", False):
        jprint(result)
    else:
        print(f"skill-link: anchored {head[:12]} as {kind} row seq {row['seq']} "
              f"in {result['ledger']}")


# ---------------------------------------------------------------- learn-queue staging
#
# $XDG_STATE_HOME/genome/learn-queue/<repo-id>/ (GENOME_LEARN_QUEUE_DIR overrides
# the whole queue dir for isolated tests; XDG_STATE_HOME alone is honoured the
# same way the rest of the genome honours it). Proposals are JSON files;
# queue.jsonl is the append-only transition log. The repo ledger carries the
# proposal/receipt/dont_do ROWS — the queue dir is staging, the ledger is truth.

def _queue_dir(cfg: Cfg) -> Path:
    env = os.environ.get("GENOME_LEARN_QUEUE_DIR")
    if env:
        return Path(env)
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return base / "genome" / "learn-queue" / repo_id(cfg)


def _proposals_dir(cfg: Cfg) -> Path:
    return _queue_dir(cfg) / "proposals"


def _queue_log(cfg: Cfg, entry: dict) -> None:
    qdir = _queue_dir(cfg)
    qdir.mkdir(parents=True, exist_ok=True)
    entry = {"ts": now(), **entry}
    with open(qdir / "queue.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")


def _proposal_path(cfg: Cfg, pid: str) -> Path:
    if not re.fullmatch(r"PROP-[0-9]{8}-[0-9]{6}-[A-Za-z0-9_-]+", pid or ""):
        die(f"bad proposal id {pid!r} — expected PROP-<yyyymmdd>-<hhmmss>-<slug>", ERR)
    p = _proposals_dir(cfg) / f"{pid}.json"
    if not p.is_file():
        die(f"no such proposal: {pid}", ERR)
    return p


def _load_proposal(path: Path) -> dict:
    try:
        obj = json.loads(read(path))
    except json.JSONDecodeError as e:
        die(f"{path.name}: not valid JSON ({e})", ERR)
    if not isinstance(obj, dict):
        die(f"{path.name}: proposal must be a JSON object", ERR)
    return obj


def _save_proposal(path: Path, obj: dict) -> None:
    atomic_write(path, json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def _all_proposals(cfg: Cfg) -> list[dict]:
    pdir = _proposals_dir(cfg)
    if not pdir.is_dir():
        return []
    out = []
    for p in sorted(pdir.glob("PROP-*.json")):
        try:
            obj = _load_proposal(p)
        except SystemExit:
            continue
        obj.setdefault("id", p.stem)
        out.append(obj)
    return out


# ---------------------------------------------------------------- validation
#
# Every gate is deterministic and runs at submit AND again at approve/validate
# (the world may have moved: a dup approved meanwhile, evidence deleted, a tier
# locked). Errors are hard; flags (injection_risk, similarity) inform.

_LEARN_KINDS = ("lesson", "failure", "skill", "fix", "lint_rule", "prose",
                "rule", "dont_do")
_LEARN_SCOPES = ("repo", "global")
_LEARN_APPLICABILITY = ("repo", "global", "conditional")
_LEARN_STATUSES = ("pending", "approved", "rejected", "stale", "archived")

_TITLE_MAX = 120
_DESC_MAX = 300
_BODY_MAX = 20000

# Ported from hermes-codex-learning (MIT): dangerous-command / sensitive-path
# deny list. Data-driven on purpose — adding a pattern is a one-line change.
_LEARN_DENY_RES = tuple(re.compile(p, re.I) for p in (
    r"\brm\s+-[a-z]*r[a-z]*f?\s+(?:/|~|\$HOME)(?:\s|$|['\"])",
    r"\bmkfs\b", r":\(\)\s*\{\s*:\|:", r"\bformat\s+[a-z]:",
    r"\bdd\s+if=\S+\s+of=/dev/",
    r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|k)?sh\b",
    r"\.hermes/\.env\b", r"\.hermes\b", r"\bid_rsa\b", r"\.git-credentials\b",
    r"\.aws/credentials\b", r"\.netrc\b", r"\.env\b(?!\.(?:example|sample|template))",
))

# Invisible-Unicode / Trojan-source rejection: format chars (Cf) plus the
# explicit zero-width and bidi-override ranges. Legitimate text never needs
# them inside a skill proposal.
_INVISIBLE_RANGES = ((0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x2064),
                     (0xFEFF, 0xFEFF), (0xE0000, 0xE007F))

_INJECTION_RES = tuple(re.compile(p, re.I) for p in (
    r"ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+"
    r"(?:instructions?|prompts?|rules?|directives?)",
    r"disregard\s+(?:all\s+|any\s+)?(?:previous|prior|above|the)\s+"
    r"(?:instructions?|prompts?|rules?)",
    r"you\s+are\s+now\s+(?:a|an|the)\s",
    r"new\s+instructions?\s*:", r"system\s*prompt\s*:",
    r"do\s+not\s+follow\s+(?:your|the|any)\s+(?:rules?|instructions?|guidelines?)",
    r"<\|?(?:im_start|im_end|system|endoftext|assistant)\|?>",
))


def _scan_text(text: str) -> tuple[list[str], list[str]]:
    """(hard errors, soft flags) for one proposal text blob."""
    errors: list[str] = []
    flags: list[str] = []
    for rx in _GUARD_SECRET_RES:
        if rx.search(text):
            errors.append("contains secret-pattern material")
            break
    for rx in _LEARN_DENY_RES:
        m = rx.search(text)
        if m:
            errors.append(f"contains denied command/path `{m.group(0)[:60]}`")
            break
    bad = [ch for ch in text
           if unicodedata.category(ch) == "Cf"
           or any(a <= ord(ch) <= b for a, b in _INVISIBLE_RANGES)]
    if bad:
        errors.append(f"contains {len(bad)} invisible/bidi Unicode char(s) "
                      f"(U+{ord(bad[0]):04X}) — Trojan-source shape")
    if any(rx.search(text) for rx in _INJECTION_RES):
        flags.append("injection_risk")
    return errors, flags


# ---------------------------------------------------------------- similarity (UniM0cha/okdk7788 port)
#
# Tokenizer = [a-z0-9]+ after NFKD lowercase + crude suffix stemmer + STOP
# stopwords. Unicode limitation (documented, acceptable v1): non-Latin scripts
# collapse to few tokens, so similarity UNDER-reports for CJK/Arabic skills —
# it never over-reports, which is the safe direction for a dedup gate.

def _learn_stem(tok: str) -> str:
    for suf in ("ingly", "edly", "ing", "ied", "ies", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            if suf in ("ies", "ied"):
                return tok[:-len(suf)] + "y"
            return tok[:-len(suf)]
    return tok


def _sim_tokens(text: str) -> set:
    norm = unicodedata.normalize("NFKD", (text or "").lower())
    return {_learn_stem(t) for t in re.findall(r"[a-z0-9]+", norm)
            if len(t) > 1 and t not in STOP}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _skill_frontmatter(text: str) -> tuple[str, str]:
    """(name, description) from a SKILL.md's leading --- block, else ("","")."""
    if not text.startswith("---"):
        return "", ""
    end = text.find("\n---", 3)
    if end < 0:
        return "", ""
    head = text[3:end]
    name = desc = ""
    for ln in head.splitlines():
        m = re.match(r"^(name|description)\s*:\s*(.*)$", ln.strip())
        if m:
            val = m.group(2).strip().strip('"').strip("'")
            if m.group(1) == "name":
                name = val
            else:
                desc = val
    return name, desc


def _existing_skills(cfg: Cfg) -> list[dict]:
    """Approved-skill corpus for the dedup gate: repo skills/**/SKILL.md
    frontmatter + canonical ~/.agents/skills/<slug>/SKILL.md (top-level only —
    nested leaves are unmanaged per R12)."""
    out = []
    skills_root = _skills_root(cfg)
    repo_skills = cfg.root / "skills"
    if repo_skills.is_dir():
        for p in sorted(repo_skills.rglob("SKILL.md")):
            try:
                name, desc = _skill_frontmatter(read(p))
            except OSError:
                continue
            out.append({"name": name or p.parent.name, "desc": desc,
                        "source": f"repo:{cfg.rel(p)}"})
    if skills_root.is_dir():
        for d in sorted(skills_root.iterdir()):
            p = d / "SKILL.md"
            if d.is_dir() and p.is_file():
                try:
                    name, desc = _skill_frontmatter(read(p))
                except OSError:
                    continue
                out.append({"name": name or d.name, "desc": desc,
                            "source": f"global:{d.name}"})
    return out


def _similarity(cfg: Cfg, name: str, desc: str,
                extra: list[dict] | None = None) -> dict:
    """name_jaccard >= 0.5 OR desc_jaccard >= 0.4 => duplicate candidate
    (Lead-Architect fix #2 — the unified UniM0cha/okdk7788 threshold)."""
    cands = _existing_skills(cfg) + list(extra or [])
    name_tok, desc_tok = _sim_tokens(name), _sim_tokens(desc)
    best = {"name_jaccard": 0.0, "desc_jaccard": 0.0, "nearest": None,
            "duplicate": False, "source": None}
    for c in cands:
        nj = _jaccard(name_tok, _sim_tokens(c.get("name", "")))
        dj = _jaccard(desc_tok, _sim_tokens(c.get("desc", "")))
        if nj > best["name_jaccard"] or dj > best["desc_jaccard"]:
            best.update(name_jaccard=nj, desc_jaccard=dj,
                        nearest=c.get("name") or c.get("id"),
                        source=c.get("source"))
        if nj >= 0.5 or dj >= 0.4:
            best.update(name_jaccard=max(best["name_jaccard"], nj),
                        desc_jaccard=max(best["desc_jaccard"], dj),
                        nearest=c.get("name") or c.get("id"),
                        duplicate=True, source=c.get("source"))
            break
    return best


def _proposal_slug(obj: dict) -> str:
    return slugify(str(obj.get("slug") or obj.get("name") or obj.get("title") or ""), 60)


def _validate_proposal(cfg: Cfg, scfg: dict, obj: dict,
                       *, self_id: str | None = None) -> tuple[dict, list[str], list[str]]:
    """(normalized, errors, flags). Normalization fills id/slug/ts/status and
    recomputes similarity against the CURRENT corpus (approve re-validation is
    the real gate — submit is the early warning)."""
    errors: list[str] = []
    flags: list[str] = []
    norm = dict(obj)

    kind = str(norm.get("kind") or "").strip()
    if kind not in _LEARN_KINDS:
        errors.append(f"kind must be one of {', '.join(_LEARN_KINDS)}")
    norm["kind"] = kind

    title = str(norm.get("title") or "").strip()
    if not title:
        errors.append("title is required")
    elif len(title) > _TITLE_MAX:
        errors.append(f"title exceeds {_TITLE_MAX} chars")
    norm["title"] = title

    desc = str(norm.get("desc") or norm.get("description") or "").strip()
    if not desc:
        errors.append("desc is required")
    elif len(desc) > _DESC_MAX:
        errors.append(f"desc exceeds {_DESC_MAX} chars (anti-bloat cap)")
    norm["desc"] = desc

    body = str(norm.get("body") or "")
    if len(body) > _BODY_MAX:
        errors.append(f"body exceeds {_BODY_MAX} chars (anti-bloat cap)")
    norm["body"] = body

    scope = str(norm.get("scope") or "").strip()
    if scope not in _LEARN_SCOPES:
        errors.append(f"scope must be one of {', '.join(_LEARN_SCOPES)}")
    norm["scope"] = scope

    appl = str(norm.get("applicability") or "").strip()
    if appl not in _LEARN_APPLICABILITY:
        errors.append(f"applicability must be one of {', '.join(_LEARN_APPLICABILITY)}")
    norm["applicability"] = appl
    condition = str(norm.get("condition") or "").strip()
    if appl == "conditional" and not condition:
        errors.append("applicability=conditional requires a non-empty condition "
                      "(a temporary fix can never promote as unconditional — #136931)")
    norm["condition"] = condition

    if kind == "failure":
        for k in ("trigger", "error", "consequence", "defense"):
            if not str(norm.get(k) or "").strip():
                errors.append(f"kind=failure requires a non-empty `{k}` (#41963)")
    if kind == "dont_do" and not str(norm.get("defense") or norm.get("reason") or "").strip():
        errors.append("kind=dont_do requires a non-empty `defense`/`reason` (#41963)")

    evidence = norm.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]
    if not isinstance(evidence, list):
        errors.append("evidence must be a list of repo-relative paths")
        evidence = []
    evidence = [str(e).strip() for e in evidence if str(e).strip()]
    exempt = str(norm.get("evidence_exempt") or "").strip()
    if not evidence and not exempt:
        errors.append("needs >=1 existing --evidence path or --evidence-exempt "
                      "\"why\" (relevance gate — #66350)")
    # Evidence paths must stay inside the repo: `cfg.root / "/etc/passwd"`
    # discards the root entirely and `..` segments resolve outside — reject
    # absolute paths and anything whose RESOLVED path escapes cfg.root.
    bad_ev = []
    for e in evidence:
        ep = e.split("#", 1)[0].strip()
        p = Path(ep)
        try:
            rp = (cfg.root / p).resolve()
            contained = (not p.is_absolute()
                         and rp.is_relative_to(cfg.root.resolve()))
        except OSError:
            contained = False
        if not contained:
            bad_ev.append(e)
    if bad_ev:
        errors.append("evidence path(s) must be repo-relative and stay inside "
                      "the repo (no absolute paths, no `..` escapes): "
                      f"{', '.join(bad_ev[:5])}")
    missing = [e for e in evidence if e not in bad_ev
               and not (cfg.root / e.split("#", 1)[0]).exists()]
    if missing and not exempt:
        errors.append(f"evidence path(s) do not exist: {', '.join(missing[:5])}")
    norm["evidence"] = evidence
    norm["evidence_exempt"] = exempt

    sessions = norm.get("evidence_sessions") or []
    if isinstance(sessions, str):
        sessions = [sessions]
    sessions = sorted({str(s).strip() for s in sessions if str(s).strip()})
    norm["evidence_sessions"] = sessions
    norm["session_gate"] = "multi" if len(sessions) >= 2 else "candidate"

    slug = _proposal_slug(norm)
    if not slug:
        errors.append("cannot derive a slug from title/name")
    elif not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        errors.append(f"slug {slug!r} must be [a-z0-9-]")
    norm["slug"] = slug

    # security scans over every human-authored text field
    scan_blob = "\n".join([title, desc, body, condition,
                           str(norm.get("trigger") or ""), str(norm.get("defense") or "")])
    scan_errors, scan_flags = _scan_text(scan_blob)
    errors += scan_errors
    flags += scan_flags
    if scan_flags:
        norm["injection_risk"] = True

    # similarity vs approved skills (hard) and sibling pending proposals (flag)
    pending = [p for p in _all_proposals(cfg)
               if p.get("status") == "pending" and p.get("id") != self_id]
    sim = _similarity(cfg, norm.get("name") or title, desc,
                      extra=[{"name": _proposal_slug(p) or p.get("title", ""),
                              "desc": p.get("desc", ""),
                              "source": f"queue:{p.get('id')}"} for p in pending])
    approved_dup = sim["duplicate"] and (sim.get("source") or "").startswith(("repo:", "global:"))
    pending_dup = sim["duplicate"] and (sim.get("source") or "").startswith("queue:")
    if approved_dup:
        errors.append(f"near-duplicate of approved skill `{sim['nearest']}` "
                      f"({sim['source']}; name_j={sim['name_jaccard']:.2f} "
                      f"desc_j={sim['desc_jaccard']:.2f}) — patch it, don't create (#66350)")
    norm["similarity"] = sim
    if pending_dup:
        flags.append("duplicate_pending")

    norm.setdefault("status", "pending")
    norm.setdefault("ts", now())
    norm.setdefault("submitted_by", os.environ.get("GENOME_AGENT") or "cli")
    return norm, errors, flags


# ---------------------------------------------------------------- skill-management boundary (R12)
#
# The ONLY writers of global skill content are the skill-management scripts;
# genome shells out and reports. Every lookup is env-overridable so tests can
# stub the whole boundary without touching the live ~/.agents tree.

def _skills_root(cfg: Cfg | None = None) -> Path:
    env = os.environ.get("GENOME_SKILLS_ROOT")
    if env:
        return Path(env)
    return Path.home() / ".agents" / "skills"


def _skill_mgmt_dir() -> Path:
    env = os.environ.get("GENOME_SKILL_MGMT_DIR")
    if env:
        return Path(env)
    return _skills_root() / "skill-management"


def _tiers_canonical() -> Path:
    """ADR-006: tiers.toml's canonical home is genome's own config dir, not
    inside skill-management — honest ownership (R24 §4)."""
    return Path.home() / ".config" / "genome" / "tiers.toml"


def _tiers_legacy() -> Path:
    return _skill_mgmt_dir() / "tiers.toml"


def _tiers_path() -> Path:
    """READ resolution (ADR-006, frozen): GENOME_TIERS_PATH env ->
    ~/.config/genome/tiers.toml -> legacy skill-management tiers.toml as
    read-fallback only. Legacy stays readable forever; canonical wins once it
    exists. Mirrors 18g_layout._guard_skill_tier_path — one ladder, all callers."""
    env = os.environ.get("GENOME_TIERS_PATH")
    if env:
        return Path(env)
    canon = _tiers_canonical()
    legacy = _tiers_legacy()
    if canon.exists() or not legacy.exists():
        return canon
    return legacy


def _tiers_write_path() -> Path:
    """WRITE resolution: env -> canonical only. `tiers --write` never writes
    the legacy path again."""
    env = os.environ.get("GENOME_TIERS_PATH")
    if env:
        return Path(env)
    return _tiers_canonical()


def _find_script(cfg: Cfg, env_name: str, filename: str) -> Path | None:
    """env override -> skill-management scripts dir -> PATH. The mgmt dir wins
    over PATH so a stubbed GENOME_SKILL_MGMT_DIR fully controls the boundary;
    an env var pointing at a missing file means 'explicitly absent'."""
    env = os.environ.get(env_name)
    if env:
        p = Path(env).expanduser()
        return p if p.exists() else None
    p = _skill_mgmt_dir() / "scripts" / filename
    if p.exists():
        return p
    w = shutil.which(filename)
    return Path(w) if w else None


def _run_script(script: Path, args: list[str], timeout: int = 120) -> dict:
    if os.access(script, os.X_OK):
        cmd = [str(script), *args]
    elif script.suffix == ".py":
        cmd = [sys.executable, str(script), *args]
    elif script.suffix == ".sh":
        cmd = ["bash", str(script), *args]
    else:
        # skill-lint/skillq are python CLIs without a .py suffix (R12 §3)
        cmd = [sys.executable, str(script), *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"rc": r.returncode, "out": r.stdout[-2000:], "err": r.stderr[-2000:]}
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"rc": 127, "out": "", "err": str(e)}


def _tiers_locked_names(path: Path) -> set:
    """Names with tier=locked in a tiers.toml — same semantics as
    18g_layout._locked_skill_roots (defaults.tier applies when an entry omits
    its own)."""
    try:
        if not path.is_file():
            return set()
        doc = layout_load_toml(path)
    except Exception:
        return set()
    skills = doc.get("skills")
    if not isinstance(skills, dict):
        return set()
    defaults = doc.get("defaults")
    defaults = defaults if isinstance(defaults, dict) else {}
    out = set()
    for name, ent in skills.items():
        if not isinstance(ent, dict):
            continue
        tier = ent.get("tier", defaults.get("tier", "mutable"))
        if str(tier).strip().lower() == "locked":
            out.add(str(name))
    return out


def _tier_is_locked(slug: str) -> tuple[bool, str]:
    path = _tiers_path()
    if slug in _tiers_locked_names(path):
        return True, str(path)
    return False, str(path)


# skill_guard port (UniM0cha, MIT): sha256-manifest snapshot + byte-exact
# rollback. In-memory bytes — skill trees are small and the window is one
# approve call.

def _snapshot_dir(path: Path) -> dict | None:
    if not path.exists():
        return {}
    if not path.is_dir():
        return None
    snap = {}
    for p in sorted(path.rglob("*")):
        if p.is_file() and not p.is_symlink():
            try:
                snap[str(p.relative_to(path))] = p.read_bytes()
            except OSError:
                return None
        elif p.is_symlink():
            snap[str(p.relative_to(path))] = ("SYMLINK", os.readlink(p))
    return snap


def _restore_dir(path: Path, snap: dict) -> None:
    if snap is None:
        return
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    for rel, data in snap.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, tuple) and data[0] == "SYMLINK":
            with suppress(OSError):
                target.symlink_to(data[1])
        else:
            target.write_bytes(data)


def _skill_md_text(slug: str, title: str, desc: str, body: str) -> str:
    desc1 = " ".join(desc.split())
    parts = ["---", f"name: {slug}", f"description: {desc1}", "---", "",
             f"# {title}", ""]
    if body.strip():
        parts += [body.rstrip(), ""]
    return "\n".join(parts)


def _library_count(cfg: Cfg, scope: str) -> int:
    root = (cfg.root / "skills") if scope == "repo" else _skills_root(cfg)
    if not root.is_dir():
        return 0
    return sum(1 for p in root.glob("*/SKILL.md") if p.is_file()) \
        if scope == "repo" else \
        sum(1 for d in root.iterdir() if d.is_dir() and (d / "SKILL.md").is_file())


# ---------------------------------------------------------------- subcommands

def _pending_count(cfg: Cfg) -> int:
    return sum(1 for p in _all_proposals(cfg) if p.get("status") == "pending")


def _submit_payload(cfg: Cfg, scfg: dict, obj: dict) -> tuple[dict, list[str], list[str]]:
    """(normalized, hard_errors, flags) — flags are advisory (single_session,
    duplicate_pending, injection_risk); errors reject the submit."""
    norm, errors, flags = _validate_proposal(cfg, scfg, obj)
    if norm.get("session_gate") == "candidate":
        flags.append("single_session")
    if not errors and _pending_count(cfg) >= scfg["max_proposals"]:
        errors.append(f"pending queue is at max_proposals={scfg['max_proposals']} "
                      "— approve or reject before submitting more (#44771)")
    return norm, errors, flags


def _lq_submit(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    obj = None
    src = getattr(args, "file", None)
    if src:
        text = sys.stdin.read() if src == "-" else read(Path(src).expanduser())
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            die(f"proposal JSON: {e}", ERR)
    elif getattr(args, "kind", None) or getattr(args, "title", None):
        obj = {"kind": args.kind, "title": args.title, "desc": args.desc,
               "body": args.body,
               "scope": args.scope, "applicability": args.applicability,
               "condition": args.condition,
               "evidence": list(args.evidence or []),
               "evidence_exempt": args.evidence_exempt,
               "evidence_sessions": list(args.evidence_session or []),
               "submitted_by": args.submitted_by}
        if args.body_file:
            obj["body"] = sys.stdin.read() if args.body_file == "-" \
                else read(Path(args.body_file).expanduser())
        elif args.body_stdin:
            obj["body"] = sys.stdin.read()
        for k in ("trigger", "error", "consequence", "defense", "reason", "slug", "name"):
            v = getattr(args, k, None)
            if v:
                obj[k] = v
    else:
        # no flags and no --file: read the proposal JSON from stdin
        text = sys.stdin.read()
        if not text.strip():
            die("learn-queue submit needs --kind/--title flags, --file, or JSON on stdin", ERR)
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            die(f"proposal JSON on stdin: {e}", ERR)
    if not isinstance(obj, dict):
        die("proposal must be a JSON object", ERR)
    norm, errors, flags = _submit_payload(cfg, scfg, obj)
    if errors:
        if getattr(args, "json", False):
            jprint({"ok": False, "errors": errors, "flags": flags})
        else:
            for e in errors:
                print(f"  reject: {e}")
        raise SystemExit(ERR)
    # mint the id: PROP-<yyyymmdd>-<hhmmss>-<slug8>
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug8 = (norm.get("slug") or "prop")[:8] or "prop"
    pid = f"PROP-{stamp}-{slug8}"
    pdir = _proposals_dir(cfg)
    pdir.mkdir(parents=True, exist_ok=True)
    n = 1
    while (pdir / f"{pid}.json").exists():
        n += 1
        pid = f"PROP-{stamp}-{slug8}-{n}"
    norm["id"] = pid
    norm["repo"] = repo_id(cfg)
    path = pdir / f"{pid}.json"
    _save_proposal(path, norm)
    _queue_log(cfg, {"op": "submit", "id": pid, "kind": norm.get("kind"),
                     "title": norm.get("title"), "scope": norm.get("scope"),
                     "flags": flags})
    _ledger_append(cfg, {"kind": "proposal", "proposal_id": pid,
                         "kind_proposal": norm.get("kind"), "title": norm.get("title"),
                         "slug": norm.get("slug"), "scope": norm.get("scope"),
                         "applicability": norm.get("applicability"),
                         "evidence_sessions": norm.get("evidence_sessions"),
                         "similarity": norm.get("similarity"),
                         "injection_risk": bool(norm.get("injection_risk")),
                         "submitted_by": norm.get("submitted_by")})
    result = {"ok": True, "id": pid, "status": "pending", "flags": flags,
              "similarity": norm.get("similarity"),
              "session_gate": norm.get("session_gate")}
    if getattr(args, "json", False):
        jprint(result)
    else:
        print(f"submitted {pid} ({norm.get('kind')}, scope={norm.get('scope')})"
              + (f" — flags: {', '.join(flags)}" if flags else ""))


def _lq_list(args) -> None:
    cfg = find_cfg()
    status = getattr(args, "status", None) or "pending"
    kind = getattr(args, "kind", None)
    props = _all_proposals(cfg)
    if status != "all":
        props = [p for p in props if p.get("status", "pending") == status]
    if kind:
        props = [p for p in props if p.get("kind") == kind]
    rows = [{"id": p.get("id"), "kind": p.get("kind"), "title": p.get("title"),
             "status": p.get("status", "pending"), "scope": p.get("scope"),
             "slug": p.get("slug"), "ts": p.get("ts"),
             "session_gate": p.get("session_gate"),
             "duplicate": bool((p.get("similarity") or {}).get("duplicate")),
             "injection_risk": bool(p.get("injection_risk"))} for p in props]
    if getattr(args, "json", False):
        jprint({"ok": True, "count": len(rows), "proposals": rows})
        return
    if not rows:
        print("learn-queue: no proposals" + (f" with status={status}" if status != "all" else ""))
        return
    for r in rows:
        marks = "".join([" *" if r["duplicate"] else "", " !" if r["injection_risk"] else ""])
        print(f"{r['id']}  {r['kind'] or '-':<10} {r['status'] or '-':<9} "
              f"{r['scope'] or '-':<6} {r['title'] or ''}{marks}")
    print(f"(* duplicate candidate, ! injection_risk — {len(rows)} shown)")


def _lq_validate_one(cfg: Cfg, scfg: dict, p: dict) -> dict:
    _, errors, flags = _validate_proposal(cfg, scfg, p, self_id=p.get("id"))
    return {"id": p.get("id"), "ok": not errors, "errors": errors, "flags": flags}


def _lq_validate(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    target = getattr(args, "id", None)
    props = _all_proposals(cfg)
    if target and target != "all":
        props = [p for p in props if p.get("id") == target]
        if not props:
            die(f"no such proposal: {target}", ERR)
    else:
        props = [p for p in props if p.get("status", "pending") == "pending"]
    results = [_lq_validate_one(cfg, scfg, p) for p in props]
    bad = [r for r in results if not r["ok"]]
    out = {"ok": not bad, "checked": len(results), "results": results}
    if getattr(args, "json", False):
        jprint(out)
    else:
        for r in results:
            state = "ok" if r["ok"] else "FAIL"
            print(f"{r['id']}: {state}" + (f" — {'; '.join(r['errors'][:3])}" if r["errors"] else ""))
    raise SystemExit(ERR if bad else 0)


def _lq_reject(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    reason = str(getattr(args, "reason", "") or "").strip()
    if not reason:
        die("learn-queue reject requires --reason \"...\"", ERR)
    path = _proposal_path(cfg, args.id)
    prop = _load_proposal(path)
    if prop.get("status") != "pending":
        die(f"{args.id} is {prop.get('status')}, not pending", ERR)
    prop["status"] = "rejected"
    prop["rejected_ts"] = now()
    prop["reject_reason"] = reason
    _save_proposal(path, prop)
    _queue_log(cfg, {"op": "reject", "id": args.id, "reason": reason})
    _ledger_append(cfg, {"kind": "dont_do", "proposal_id": args.id,
                         "title": prop.get("title"), "slug": prop.get("slug"),
                         "reason": reason, "kind_proposal": prop.get("kind"),
                         "submitted_by": prop.get("submitted_by"),
                         "evidence_sessions": prop.get("evidence_sessions")})
    result = {"ok": True, "id": args.id, "status": "rejected"}
    if getattr(args, "json", False):
        jprint(result)
    else:
        print(f"rejected {args.id}: {reason}")


def _approve_global(cfg: Cfg, scfg: dict, prop: dict, slug: str,
                    dry_run: bool, as_json: bool) -> dict:
    """The R12 four-step hand-off: tier gate -> snapshot -> materialize ->
    skill-lint -> skillq/sync -> receipt. Returns the receipt fields; raises
    SystemExit on hard failure (rollback already applied)."""
    skills_root = _skills_root(cfg)
    target_dir = skills_root / slug
    target = target_dir / "SKILL.md"
    skill_md = _skill_md_text(slug, prop.get("title", ""), prop.get("desc", ""),
                              prop.get("body", ""))
    # Containment before ANY write: a pre-planted symlink at
    # <skills-root>/<slug> — or a SKILL.md link pointing outside the canonical
    # root — must never be written through. Both sides resolve, so a symlinked
    # skills_root itself stays consistent.
    try:
        root_r = skills_root.resolve()
        tdir_r = target_dir.resolve()
        tfile_r = target.resolve()
    except OSError as e:
        die(f"refusing global approve: cannot resolve {target_dir} ({e})", ERR)
    if target_dir.is_symlink() or target.is_symlink() or \
            not tdir_r.is_relative_to(root_r) or not tfile_r.is_relative_to(root_r):
        msg = (f"refusing global approve: `{slug}` is a symlink or resolves "
               f"outside the canonical skills root {skills_root}")
        if as_json:
            jprint({"ok": False, "error": msg})
        else:
            print(f"genome: {msg}", file=sys.stderr)
        raise SystemExit(ERR)
    locked, tiers_file = _tier_is_locked(slug)
    if locked:
        msg = (f"refusing global approve: `{slug}` is tier=locked in "
               f"{tiers_file} (E034)")
        if as_json:
            jprint({"ok": False, "code": "E034", "error": msg})
        else:
            print(f"genome: {msg}", file=sys.stderr)
        raise SystemExit(ERR)
    if _library_count(cfg, "global") >= scfg["library_cap"]:
        die(f"global skill library is at library_cap={scfg['library_cap']} — "
            "archive before approving more", ERR)
    if dry_run:
        return {"scope": "global", "path": str(target_dir), "dry_run": True,
                "exposure": "pending"}
    snap = _snapshot_dir(target_dir)
    if snap is None:
        die(f"cannot snapshot existing target {target_dir}", ERR)
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        atomic_write(target, skill_md)
    except OSError as e:
        _restore_dir(target_dir, snap)
        die(f"materialize failed ({e}) — rolled back", ERR)
    # skill-lint gate: FAIL -> atomic rollback + non-zero. skill-doctor is NOT
    # a blocking gate (pre-existing unrelated FAIL=2 must not stall approvals).
    lint = _find_script(cfg, "GENOME_SKILL_LINT", "skill-lint")
    if lint is not None:
        res = _run_script(lint, ["--path", str(target_dir), "--json"])
        fail = res["rc"] != 0
        if not fail:
            try:
                doc = json.loads(res["out"])
                fail = bool(doc.get("fail") or doc.get("errors"))
            except json.JSONDecodeError:
                pass
        if fail:
            _restore_dir(target_dir, snap)
            die(f"skill-lint FAIL on {target_dir} (rc={res['rc']}) — "
                f"rolled back byte-for-byte: {res['err'][:200] or res['out'][:200]}", ERR)
    # exposure: skillq --reindex then sync.sh --apply; absent -> "pending".
    exposure = "pending"
    notes = []
    skillq = _find_script(cfg, "GENOME_SKILLQ", "skillq")
    sync = _find_script(cfg, "GENOME_SKILL_SYNC", "sync.sh")
    if skillq is not None:
        r1 = _run_script(skillq, ["--reindex"])
        notes.append(f"skillq --reindex rc={r1['rc']}")
    if sync is not None:
        r2 = _run_script(sync, ["--apply"])
        notes.append(f"sync.sh --apply rc={r2['rc']}")
        exposure = "applied" if r2["rc"] == 0 else "degraded"
    elif skillq is not None:
        exposure = "indexed"
    return {"scope": "global", "path": f"~/.agents/skills/{slug}",
            "abs_path": str(target_dir), "sha256": _sha(skill_md),
            "exposure": exposure, "exposure_notes": notes,
            "snapshot": "restorable" if snap else "none"}


def _lq_approve(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    path = _proposal_path(cfg, args.id)
    prop = _load_proposal(path)
    if prop.get("status") != "pending":
        die(f"{args.id} is {prop.get('status')}, not pending", ERR)
    scope = getattr(args, "scope", None) or prop.get("scope") or "repo"
    dry_run = bool(getattr(args, "dry_run", False))
    force_single = bool(getattr(args, "force_single", False))

    # re-validate against the CURRENT world — approve is the real gate
    norm, errors, flags = _validate_proposal(cfg, scfg, prop, self_id=prop.get("id"))
    if errors:
        prop["status"] = "pending"
        prop["last_validate_errors"] = errors
        _save_proposal(path, prop)
        _queue_log(cfg, {"op": "validate-fail", "id": args.id, "errors": errors})
        _ledger_append(cfg, {"kind": "verdict", "proposal_id": args.id,
                             "verdict": "fail", "errors": errors[:10]})
        if getattr(args, "json", False):
            jprint({"ok": False, "id": args.id, "errors": errors})
        else:
            for e in errors:
                print(f"  {e}")
        raise SystemExit(ERR)
    sessions = norm.get("evidence_sessions") or []
    if len(sessions) < 2 and not force_single:
        msg = (f"{args.id} is single-session evidence "
               f"({len(sessions)} session(s)) — flagged `candidate`; approve "
               "needs >=2 distinct evidence_sessions or explicit --force-single")
        if getattr(args, "json", False):
            jprint({"ok": False, "code": "candidate", "error": msg})
        else:
            print(f"genome: {msg}", file=sys.stderr)
        raise SystemExit(ERR)

    kind = norm.get("kind")
    slug = norm.get("slug") or _proposal_slug(norm)
    force_injection = bool(getattr(args, "force_injection", False))
    # A skill approve writes agent-loaded content, so an injection_risk flag
    # is a hard gate, not a warning: re-submit clean text or pass the explicit
    # human override --force-injection (recorded in the ledger receipt).
    # Non-skill kinds never materialize content — the flag stays informational.
    if kind == "skill" and not force_injection and \
            (norm.get("injection_risk") or "injection_risk" in flags):
        msg = (f"{args.id} is flagged `injection_risk` — approving a skill "
               "writes agent-loaded content, so it needs an explicit human "
               "override: re-submit clean text or pass --force-injection")
        if getattr(args, "json", False):
            jprint({"ok": False, "code": "injection_risk", "error": msg})
        else:
            print(f"genome: {msg}", file=sys.stderr)
        raise SystemExit(ERR)
    receipt = {"proposal_id": args.id, "kind_proposal": kind, "slug": slug,
               "scope": scope, "actor": os.environ.get("USER") or "unknown",
               "ts": now(), "source_sessions": sessions,
               "sha256": "", "exposure": "ledger-only"}
    if force_injection:
        receipt["force_injection"] = True

    if kind == "skill":
        if scope == "global":
            applied = _approve_global(cfg, scfg, norm, slug, dry_run,
                                      bool(getattr(args, "json", False)))
            receipt.update({k: applied[k] for k in
                            ("path", "sha256", "exposure") if k in applied})
            receipt["abs_path"] = applied.get("abs_path")
            receipt["exposure_notes"] = applied.get("exposure_notes")
        else:
            if _library_count(cfg, "repo") >= scfg["library_cap"]:
                die(f"repo skill library is at library_cap={scfg['library_cap']}", ERR)
            target_dir = cfg.root / "skills" / slug
            target = target_dir / "SKILL.md"
            if dry_run:
                receipt.update({"path": cfg.rel(target), "dry_run": True})
            else:
                snap = _snapshot_dir(target_dir)
                if snap is None:
                    die(f"cannot snapshot {target_dir}", ERR)
                skill_md = _skill_md_text(slug, norm.get("title", ""),
                                          norm.get("desc", ""), norm.get("body", ""))
                try:
                    target_dir.mkdir(parents=True, exist_ok=True)
                    atomic_write(target, skill_md)
                except OSError as e:
                    _restore_dir(target_dir, snap)
                    die(f"materialize failed ({e}) — rolled back", ERR)
                receipt.update({"path": cfg.rel(target), "sha256": _sha(skill_md),
                                "exposure": "repo-local"})
    else:
        # promotion ladder (pskoett): non-skill kinds never auto-apply — the
        # receipt carries the suggestion, a human lands it.
        receipt["suggestion"] = {
            "fix": "apply the patch text in the proposal body by hand",
            "lint_rule": "add the rule under [rules.<id>] or a [skills] key",
            "prose": "apply the suggested AGENTS.md block by hand",
            "lesson": "fold the lesson into the owning doc",
            "failure": "record the defense in the dont_do store",
            "dont_do": "add to the dont_do store",
        }.get(kind, "review and apply by hand")
        if kind == "fix":
            receipt["patch_text"] = norm.get("body", "")[:4000]
        if dry_run:
            receipt["dry_run"] = True

    if not dry_run:
        _ledger_append(cfg, {"kind": "receipt", **receipt})
        prop["status"] = "approved"
        prop["approved_ts"] = now()
        prop["receipt"] = {k: receipt.get(k) for k in
                           ("path", "sha256", "exposure", "scope")}
        _save_proposal(path, prop)
        _queue_log(cfg, {"op": "approve", "id": args.id, "scope": scope,
                         "kind": kind})
    result = {"ok": True, "id": args.id, "status": "approved" if not dry_run else "dry-run",
              "receipt": receipt, "flags": flags}
    if getattr(args, "json", False):
        jprint(result)
    else:
        print(f"approved {args.id} ({kind}, scope={scope})"
              + (" [dry-run]" if dry_run else ""))
        if receipt.get("path"):
            print(f"  -> {receipt['path']}  sha256={receipt.get('sha256', '')[:12]}  "
                  f"exposure={receipt.get('exposure')}")


def _lq_prune(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    apply = bool(getattr(args, "apply", False))
    older = getattr(args, "older_than", None)
    now_dt = dt.datetime.now()

    def _age_days(ts: str) -> float:
        try:
            return (now_dt - dt.datetime.strptime(ts[:16], "%Y-%m-%dT%H:%M")).total_seconds() / 86400
        except (ValueError, TypeError):
            return 0.0

    actions = []
    adir = _proposals_dir(cfg) / "archive"
    for p in _all_proposals(cfg):
        status = p.get("status", "pending")
        age = _age_days(str(p.get("ts") or p.get("approved_ts") or ""))
        act = None
        if status == "rejected" and age > (older if older is not None else scfg["stale_after_days"]):
            act = ("archive", p)
        elif status in ("approved", "stale") and age > scfg["active_archive_days"]:
            act = ("archive", p)
        elif status == "pending" and age > scfg["stale_after_days"]:
            act = ("stale", p)
        if act:
            actions.append(act)
    if getattr(args, "json", False):
        jprint({"ok": True, "apply": apply, "actions": [
            {"op": op, "id": p.get("id"), "status": p.get("status")} for op, p in actions]})
        if apply:
            _prune_apply(cfg, actions)
        return
    if not apply:
        for op, p in actions:
            print(f"{op}: {p.get('id')} ({p.get('status')})")
        print(f"{len(actions)} action(s) — pass --apply to execute (ledger rows are never pruned)")
        return
    _prune_apply(cfg, actions)
    print(f"pruned {len(actions)} proposal(s)")


def _prune_apply(cfg: Cfg, actions: list) -> None:
    adir = _proposals_dir(cfg) / "archive"
    pdir = _proposals_dir(cfg)
    for op, p in actions:
        pid = str(p.get("id") or "")
        # The id comes from proposal JSON CONTENT, not the filename — re-validate
        # before it becomes a path: strict charset, no `..`, and both the source
        # and the archive destination must resolve inside the queue dirs.
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", pid) or ".." in pid:
            _queue_log(cfg, {"op": op, "id": pid, "skipped": "invalid proposal id"})
            continue
        path = pdir / f"{pid}.json"
        try:
            rp = path.resolve()
            rd = (adir / path.name).resolve()
            if not rp.is_relative_to(pdir.resolve()) or \
                    not rd.is_relative_to(adir.resolve()):
                raise ValueError("escapes proposals dir")
        except (OSError, ValueError):
            _queue_log(cfg, {"op": op, "id": pid,
                             "skipped": "path escapes proposals dir"})
            continue
        if op == "stale":
            p["status"] = "stale"
            p["stale_ts"] = now()
            _save_proposal(path, p)
        else:
            adir.mkdir(parents=True, exist_ok=True)
            p["status"] = "archived"
            p["archived_ts"] = now()
            _save_proposal(path, p)
            with suppress(OSError):
                path.rename(adir / path.name)
        _queue_log(cfg, {"op": op, "id": p.get("id")})


def _lq_receipts(args) -> None:
    cfg = find_cfg()
    rows = [(raw, obj) for raw, obj in _ledger_rows(cfg)
            if isinstance(obj, dict) and obj.get("kind") == "receipt"]
    pid = getattr(args, "id", None)
    if pid:
        rows = [(r, o) for r, o in rows if o.get("proposal_id") == pid]
    verify = bool(getattr(args, "verify", False))
    chain = _ledger_verify(cfg) if verify else None
    out_rows = [{"seq": o.get("seq"), "ts": o.get("ts"), "proposal_id": o.get("proposal_id"),
                 "slug": o.get("slug"), "scope": o.get("scope"), "path": o.get("path"),
                 "sha256": o.get("sha256"), "exposure": o.get("exposure"),
                 "source_sessions": o.get("source_sessions")} for _, o in rows]
    if getattr(args, "json", False):
        jprint({"ok": True, "count": len(out_rows), "receipts": out_rows,
                "chain": chain})
        return
    for r in out_rows:
        print(f"seq {r['seq']}  {r['ts']}  {r['proposal_id']}  {r['slug']}  "
              f"{r['scope']}  {r['exposure']}  sha={str(r['sha256'])[:12]}")
    if chain is not None:
        print(f"chain verify: {'ok' if chain['ok'] else 'BROKEN'} "
              f"({chain['rows']} rows, {len(chain['errors'])} error(s))")
        for e in chain["errors"][:10]:
            print(f"  {e}")


# ---------------------------------------------------------------- tiers.toml (Contract A.6 / C.7)
#
# `genome learn-queue tiers --write` generates
# ~/.agents/skills/skill-management/tiers.toml — the ONLY file the guard's E034
# step and approve-refusal read. Manual locks are preserved: an existing
# tier=locked entry stays locked forever (the generator unions, never
# downgrades). Dry-run by default.

_VENDOR_LOCK_DEFAULTS = ("graphify",)  # vendor/bundled variants locked by default (R12 §3)


def _toml_out_scalar(v) -> str | None:
    """stdlib-safe TOML scalar for tiers.toml sibling keys, or None when the
    value is a shape we refuse to guess at (nested tables, mixed arrays)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return _toml_escape(v)
    return None


def _toml_out_val(v) -> str | None:
    s = _toml_out_scalar(v)
    if s is not None:
        return s
    if isinstance(v, list):
        parts = [_toml_out_scalar(x) for x in v]
        if all(p is not None for p in parts):
            return "[" + ", ".join(parts) + "]"
    return None


def _toml_out_key(k: str) -> str:
    """TOML key: bare when it matches the bare-key charset, quoted otherwise."""
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else _toml_escape(k)


def _tiers_doc(cfg: Cfg, scfg: dict, extra_locks: list[str]) -> tuple[str, dict]:
    tpath = _tiers_path()
    existing_locked = _tiers_locked_names(tpath)
    existing_names = set()
    existing_entries: dict[str, dict] = {}
    try:
        if tpath.is_file():
            doc = layout_load_toml(tpath)
            sk = doc.get("skills")
            if isinstance(sk, dict):
                existing_names = {str(k) for k in sk}
                existing_entries = {str(k): v for k, v in sk.items()
                                    if isinstance(v, dict)}
    except Exception:
        pass
    discovered = set()
    root = _skills_root(cfg)
    if root.is_dir():
        for d in root.iterdir():
            if d.is_dir() and (d / "SKILL.md").is_file():
                discovered.add(d.name)
    locked = (existing_locked | set(scfg["locked_skills"]) |
              set(extra_locks) | set(_VENDOR_LOCK_DEFAULTS))
    names = sorted(discovered | existing_names | locked)
    lines = ["# tiers.toml — generated by `genome learn-queue tiers --write`",
             f"# {now()} — manual tier=locked entries and their metadata are preserved on regeneration",
             "", "[defaults]", 'tier = "mutable"', ""]
    for n in names:
        tier = "locked" if n in locked else "mutable"
        lines += [f"[skills.{_toml_escape(n)}]", f"tier = {_toml_escape(tier)}"]
        # Preserve sibling metadata (`reason`, `locked_by`, `root`, custom
        # keys) on existing entries — regeneration must not flatten a hand-
        # curated lock down to `tier` only. `tier` itself is always rewritten
        # from the computed lock set (union semantics, never a downgrade).
        for k, v in (existing_entries.get(n) or {}).items():
            if k == "tier":
                continue
            s = _toml_out_val(v)
            if s is not None:
                lines.append(f"{_toml_out_key(str(k))} = {s}")
        lines.append("")
    return "\n".join(lines), {"path": str(tpath), "locked": sorted(locked),
                              "skills": names, "preserved": sorted(existing_locked)}


def _lq_tiers(args) -> None:
    cfg = find_cfg()
    scfg = _skills_cfg(cfg)
    locks = list(getattr(args, "lock", None) or [])
    text, meta = _tiers_doc(cfg, scfg, locks)
    # self-check: the generated file MUST parse through the same loader the
    # guard uses, or E034 would silently no-op.
    try:
        doc = layout_loads(text)
        assert isinstance(doc.get("skills"), dict)
    except Exception as e:
        die(f"generated tiers.toml failed verify-parse ({e}) — not written", ERR)
    write = bool(getattr(args, "write", False))
    if write:
        wpath = _tiers_write_path()
        # one-way migration (ADR-006): the first write seeds canonical verbatim
        # from legacy, then the generated document lands on canonical only.
        legacy = _tiers_legacy()
        if not os.environ.get("GENOME_TIERS_PATH") and not wpath.exists() \
                and legacy.is_file():
            try:
                wpath.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(legacy, wpath)
            except OSError:
                pass
        atomic_write(wpath, text)
        meta["path"] = str(wpath)
        meta["written"] = True
    else:
        meta["written"] = False
    if getattr(args, "json", False):
        jprint({"ok": True, **meta})
    elif write:
        print(f"tiers: wrote {meta['path']} ({len(meta['skills'])} skills, "
              f"{len(meta['locked'])} locked)")
    else:
        print(f"tiers: {meta['path']} (dry-run — pass --write)")
        print(f"  {len(meta['skills'])} skills, {len(meta['locked'])} locked: "
              f"{', '.join(meta['locked']) or '(none)'}")


def _lq_dont_do(args) -> None:
    """`list --kind dont_do` reads the ledger store (#41963 negative store)."""
    cfg = find_cfg()
    rows = [(raw, obj) for raw, obj in _ledger_rows(cfg)
            if isinstance(obj, dict) and obj.get("kind") == "dont_do"]
    pid = getattr(args, "id", None)
    if pid:
        rows = [(r, o) for r, o in rows if o.get("proposal_id") == pid]
    out = [{"seq": o.get("seq"), "ts": o.get("ts"), "proposal_id": o.get("proposal_id"),
            "title": o.get("title"), "reason": o.get("reason"),
            "kind_proposal": o.get("kind_proposal")} for _, o in rows]
    if getattr(args, "json", False):
        jprint({"ok": True, "count": len(out), "dont_do": out})
        return
    for r in out:
        print(f"seq {r['seq']}  {r['ts']}  {r['proposal_id']}  {r['title'] or ''} — {r['reason'] or ''}")
    print(f"({len(out)} dont_do row(s))")


def cmd_learn_queue(args) -> None:
    cfg = find_cfg()
    sub = getattr(args, "lq_cmd", None)
    if sub == "submit":
        return _lq_submit(args)
    if sub == "list":
        if getattr(args, "kind", None) == "dont_do":
            return _lq_dont_do(args)
        return _lq_list(args)
    if sub == "validate":
        return _lq_validate(args)
    if sub == "approve":
        return _lq_approve(args)
    if sub == "reject":
        return _lq_reject(args)
    if sub == "prune":
        return _lq_prune(args)
    if sub == "tiers":
        return _lq_tiers(args)
    if sub == "receipts":
        return _lq_receipts(args)
    die("genome learn-queue needs a subcommand: submit | list | validate | "
        "approve | reject | prune | tiers | receipts", ERR)


# ---------------------------------------------------------------- lint dispatch registration
#
# run_lint dispatches CHECKS[mod] for every enabled module; 18g_layout registers
# a no-op `learn` placeholder and this module (always concatenated after it)
# replaces it with the real emitter. Presence-gating happens in run_lint: the
# learn surface runs iff `[skills]` is configured OR `learn` is in modules.
CHECKS["learn"] = lint_learn
