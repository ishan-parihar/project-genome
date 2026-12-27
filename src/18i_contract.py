# ---------------------------------------------------------------- contract: [contract] protected surface (kernel v2 WP-2, SA4 §3.2/ADR-001)
#
# `[contract]` is presence-gated exactly like `[layout]`: the section IS the
# enablement, `enabled = false` declares it silently, and a repo with no
# `[contract]` table gets zero contract findings, zero guard step, zero close
# hooks — G1 byte-identity is preserved by construction.
#
# What it owns:
#   * a protected path set (<= `protected_max`, default 15) declared as
#     "path" | "glob:pat" | "role:<name>" | "fm:covers" entries;
#   * `contract_hash(cfg)` — sha256 over the canonical resolved set + the
#     ack-trailer prefix + mode (the `_canon` discipline of the learn ledger);
#   * the state machine clean -> dirty-unacked -> dirty-acked -> clean, read
#     from git status + commit trailers + ADMITTED.jsonl approval rows;
#   * `contract_verdict(cfg, rel)` — the pure predicate guard step 8 and lint
#     share (the `layout_verdict` pattern: guard and lint can never disagree);
#   * `contract_close_findings(cfg)` — the E038 channel `12_close.py` consumes
#     through `globals().get`, which applies the mode/--allow-unacked policy;
#   * `genome contract status|propose|paths|amend|install-hook`.
#
# Honest enforcement split (SA4 §3.2, verbatim-frozen): L0 guard stops ordinary
# Write/Edit tool calls; L1 lint/close stops genome's own gates; L2
# pre-commit/CI stops any commit touching protected paths where the hook is
# installed and branch protection requires it; `git commit --no-verify`,
# `python -c`, env spoofing and hosts without hooks are documented bypasses —
# the spec claims no more than that (D25).
#
# E038 is emitted ONLY by `contract_close_findings`, never by `lint_contract`:
# `12_close.py` must be able to downgrade it to an advisory (warn/ci) or honour
# `--allow-unacked`, and a lint-sourced copy would already sit in `errs` before
# that policy runs. `genome lint --code E038` therefore matches nothing by
# design; the pre-commit/CI templates do their own staged-diff + trailer check
# (they are the real gate anyway).

_CONTRACT_DEFAULT_ENTRIES = (
    "genome.toml",
    "role:agents",
    "fm:covers",
    "docs/INTENT.md",
    "docs/ARCHITECTURE.md",
    "docs/RUNBOOK.md",
    "role:prereg",
    "docs/kb/ADMITTED.jsonl",
    "docs/kb/RECEIPTS.jsonl",
    "docs/skills/LEDGER.jsonl",   # enforced only when [skills] is present
)

# Native manifests join the default set when they exist on disk (SA4 WP-2
# prompt): a package manifest is contract-defining surface. Conditional
# presence keeps W035 silent for ecosystems the repo does not use.
_CONTRACT_MANIFEST_CANDIDATES = (
    "Cargo.toml", "pyproject.toml", "package.json", "setup.py", "setup.cfg",
    "lakefile.toml", "lakefile.lean", "lake-manifest.json",
)

_CONTRACT_DEFAULTS = {
    "enabled": True,
    "mode": "warn",
    "protected": None,             # None -> _CONTRACT_DEFAULT_ENTRIES; [] -> explicit empty
    "protected_max": 15,
    "ack_trailer": "Contract-Ack:",
    "ack_ttl_hours": 72,
    "amend_token_ttl_minutes": 30,
    "reviewers": [],
}
_CONTRACT_MODES = ("warn", "enforce", "ci")
_CONTRACT_INT_KEYS = ("protected_max", "ack_ttl_hours", "amend_token_ttl_minutes")
_CONTRACT_LIST_KEYS = ("reviewers",)

# The approval ledger `contract amend --approve` appends to. [admit] owns the
# ledger surface (WP-3); the contract reads its path key when the section is
# declared and falls back to the frozen default otherwise.
_CONTRACT_ADMIT_LEDGER_DEFAULT = "docs/kb/ADMITTED.jsonl"

# Approval rows are audit records, not debt: `expires` must parse and postdate
# `created` (E332), so contract-approval rows carry a ten-year horizon. They
# are kind-discriminated; admit's expiry sweep (E330) is expected to scope to
# exception/debt/structure kinds — flagged for WP-3 integration.
_CONTRACT_APPROVAL_TTL_DAYS = 3650


# ---------------------------------------------------------------- [contract] config

def _contract_table(cfg: Cfg) -> dict | None:
    """The active `[contract]` table, or None when absent / `enabled = false`."""
    sec = cfg.sec.get("contract")
    if not isinstance(sec, dict) or not sec:
        return None
    en = sec.get("enabled", True)
    if en is False or (isinstance(en, str)
                       and en.strip().lower() in ("false", "no", "0", "off")):
        return None
    return sec


def _contract_raw_table(cfg: Cfg) -> dict:
    sec = cfg.sec.get("contract")
    return sec if isinstance(sec, dict) else {}


def _contract_cfg(cfg: Cfg) -> tuple[dict, list[str]]:
    """(values, problems). `problems` are E040 config findings — validation is
    reported, never silently clamped, so a typo'd mode is visible in lint."""
    sec = _contract_raw_table(cfg)
    out = dict(_CONTRACT_DEFAULTS)
    out.update({k: v for k, v in sec.items() if k in _CONTRACT_DEFAULTS})
    problems: list[str] = []
    en = out["enabled"]
    if not isinstance(en, bool):
        problems.append("E040 [contract] enabled must be true or false")
    mode = str(out["mode"] or "").strip().lower()
    if mode not in _CONTRACT_MODES:
        problems.append(f"E040 [contract] mode {out['mode']!r} is not one of "
                        f"{', '.join(_CONTRACT_MODES)}")
        out["mode"] = "warn"          # behaviour falls back to the weakest gate
    else:
        out["mode"] = mode
    for k in _CONTRACT_INT_KEYS:
        v = out[k]
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
            problems.append(f"E040 [contract] {k} must be a positive integer")
            out[k] = _CONTRACT_DEFAULTS[k]
    if not isinstance(out["ack_trailer"], str) or not out["ack_trailer"].strip():
        problems.append("E040 [contract] ack_trailer must be a non-empty string")
        out["ack_trailer"] = _CONTRACT_DEFAULTS["ack_trailer"]
    rev = out["reviewers"]
    if not isinstance(rev, list) or not all(isinstance(x, str) and x.strip() for x in rev):
        problems.append("E040 [contract] reviewers must be a list of non-empty strings")
        out["reviewers"] = []
    else:
        out["reviewers"] = [x.strip() for x in rev]
    prot = out["protected"]
    if prot is not None and (not isinstance(prot, list)
                             or not all(isinstance(x, str) and x.strip() for x in prot)):
        problems.append("E040 [contract] protected must be a list of entry strings")
        out["protected"] = None
    return out, problems


def _contract_entries(cfg: Cfg, ccfg: dict) -> tuple[list[str], list[str]]:
    """(entries, entry-problems). The declared entry specs in order; the default
    set applies when `protected` is absent, `[]` is an explicit empty set."""
    raw = ccfg["protected"]
    if raw is None:
        entries = list(_CONTRACT_DEFAULT_ENTRIES)
        # native manifests join only when present — a missing manifest is not a
        # declaration, so it earns no W035
        entries += [m for m in _CONTRACT_MANIFEST_CANDIDATES if (cfg.root / m).is_file()]
        # the learn ledger is protected only when [skills] is declared
        if "docs/skills/LEDGER.jsonl" in entries and not getattr(cfg, "skills", None):
            entries.remove("docs/skills/LEDGER.jsonl")
        return entries, []
    problems = []
    entries = []
    for e in raw:
        e = e.strip()
        if not e or e.startswith("/") or ".." in e.split("/"):
            problems.append(f"E040 [contract] protected entry {e!r} is not a "
                            "repo-relative path/glob/role/fm spec")
            continue
        if e.startswith(("glob:", "role:", "fm:")):
            if e.startswith("fm:") and e != "fm:covers":
                problems.append(f"E040 [contract] protected entry {e!r}: only "
                                "`fm:covers` is a known front-matter spec")
                continue
            entries.append(e)
            continue
        entries.append(e)
    return entries, problems


# ---------------------------------------------------------------- protected resolution

def _norm_contract_path(p: str) -> str:
    p = str(p).strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def _contract_role_path(cfg: Cfg, name: str) -> str | None:
    """`role:<name>` -> the repo-relative file the role points at, or None when
    the role is undeclared. Role values may carry overlay:/native: prefixes and
    `#anchor`/`?query` suffixes — only the file part is protected."""
    v = cfg.paths.get(name)
    if not isinstance(v, str) or not v.strip():
        return None
    v = v.strip()
    for pre in ("overlay:", "native:"):
        if v.startswith(pre):
            v = v[len(pre):]
            break
    v = v.split("#", 1)[0].split("?", 1)[0].strip().strip("/")
    return _norm_contract_path(v) if v else None


def _covers_manuals(cfg: Cfg) -> list[str]:
    """Tracked .md files whose front-matter declares `covers:` — the fm:covers
    expansion, resolved at check time exactly as §3.1.1 specifies."""
    out = []
    for rel in tracked(cfg):
        if not rel.endswith(".md"):
            continue
        f = cfg.root / rel
        try:
            if not f.is_file() or f.stat().st_size > 2_000_000:
                continue
        except OSError:
            continue
        fm = frontmatter(read(f)[:8000])
        if str(fm.get("covers") or "").strip():
            out.append(rel)
    return out


def _contract_resolve(cfg: Cfg, entries: list[str]) -> tuple[list[dict], list[str]]:
    """entries -> [{"entry","path","exists","kind"}] sorted by path, plus
    resolution problems. globs and fm:covers expand to concrete tracked files
    (the resolved set is what the hash covers); a glob matching nothing
    contributes no row — a NEW match changes the hash, which is the point."""
    rows: dict[str, dict] = {}
    problems: list[str] = []
    files = None
    for e in entries:
        if e.startswith("glob:"):
            pat = e[5:].strip()
            if files is None:
                files = tracked(cfg)
            hits = [f for f in files if gmatch(f, pat, cfg)]
            for f in hits:
                rows.setdefault(f, {"entry": e, "path": f, "kind": "glob"})
            continue
        if e == "fm:covers":
            if files is None:
                files = tracked(cfg)
            for f in _covers_manuals(cfg):
                rows.setdefault(f, {"entry": e, "path": f, "kind": "fm"})
            continue
        if e.startswith("role:"):
            name = e[5:].strip()
            rp = _contract_role_path(cfg, name)
            if rp is None:
                problems.append(f"E040 [contract] protected entry {e!r}: "
                                f"`{name}` is not a declared path role")
                continue
            rows.setdefault(rp, {"entry": e, "path": rp, "kind": "role"})
            continue
        p = _norm_contract_path(e)
        if not p:
            problems.append(f"E040 [contract] protected entry {e!r} resolves to nothing")
            continue
        rows.setdefault(p, {"entry": e, "path": p, "kind": "path"})
    out = []
    for p in sorted(rows):
        r = rows[p]
        try:
            r["exists"] = (cfg.root / p).exists() or (cfg.root / p).is_symlink()
        except OSError:
            r["exists"] = False
        out.append(r)
    return out, problems


def _contract_resolved_paths(cfg: Cfg, entries: list[str]) -> list[str]:
    rows, _probs = _contract_resolve(cfg, entries)
    return sorted(r["path"] for r in rows)


# ---------------------------------------------------------------- contract_hash + ack evidence

def contract_hash(cfg: Cfg) -> str:
    """sha256 over {"protected": <resolved sorted paths>, "ack_trailer", "mode"}
    — the frozen §3.2 definition. "" when [contract] is absent/disabled."""
    sec = _contract_table(cfg)
    if sec is None:
        return ""
    ccfg, _ = _contract_cfg(cfg)
    entries, _ = _contract_entries(cfg, ccfg)
    payload = {"protected": _contract_resolved_paths(cfg, entries),
               "ack_trailer": ccfg["ack_trailer"], "mode": ccfg["mode"]}
    return _sha(_canon(payload))


def _contract_admit_ledger(cfg: Cfg) -> Path:
    v = cfg.get("admit", "ledger")
    if isinstance(v, str) and v.strip() and not v.startswith("/") \
            and ".." not in v.split("/"):
        return cfg.root / v.strip()
    return cfg.root / _CONTRACT_ADMIT_LEDGER_DEFAULT


def _contract_admit_rows(cfg: Cfg) -> list[tuple[str, object]]:
    """[(raw_line, parsed)] for the ADMITTED ledger — same tolerant shape as
    the learn ledger reader so a corrupt line never crashes the contract."""
    p = _contract_admit_ledger(cfg)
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


def _contract_rows_chain_ok(rows: list[tuple[str, object]]) -> bool:
    """True only when the ADMITTED ledger's hash chain verifies end-to-end —
    the same discipline `_adm_chain_errors` (18k) applies: prev_hash = sha256
    of the previous RAW line (genesis 64 zeros), hash = sha256 of the
    canonical row minus `hash`. Implemented inline (not via `_adm_verify`)
    because the contract resolves its ledger path without requiring a valid
    `[admit]` section, and a broken/unparsable chain must read as untrusted
    evidence, never as an exception."""
    prev = "0" * 64
    for raw, obj in rows:
        if not isinstance(obj, dict):
            return False
        if obj.get("prev_hash") != prev:
            return False
        body = {k: v for k, v in obj.items() if k != "hash"}
        if obj.get("hash") != _sha(_canon(body)):
            return False
        prev = _sha(raw)
    return True


def _contract_approval_hashes(cfg: Cfg) -> set[str]:
    """Contract hashes with a `kind:"contract-approval"` row in ADMITTED.jsonl.
    The row records the hash in `path_or_claim` as `contract:<sha256>`.

    FAIL-CLOSED (kernel v2 F1): the chain must verify end-to-end first — a
    forged or tampered ledger yields an EMPTY approved set, so neither close
    nor the pre-commit hook accepts an approval row planted in a broken
    chain. Trailer evidence (`Contract-Ack:` in git history) is unaffected:
    it is a separate, git-anchored channel."""
    rows = _contract_admit_rows(cfg)
    if not _contract_rows_chain_ok(rows):
        return set()
    out = set()
    for _raw, obj in rows:
        if not isinstance(obj, dict):
            continue
        if obj.get("kind") != "contract-approval":
            continue
        poc = str(obj.get("path_or_claim") or "")
        h = poc.split(":", 1)[1].strip() if poc.startswith("contract:") else ""
        if h:
            out.add(h)
    return out


_ACK_RE = re.compile(r"(?im)^Contract-Ack:[ \t]*([0-9a-fA-F]{16,64})\b")


def _contract_trailers(cfg: Cfg, limit: int = 300) -> dict[str, tuple[str, str]]:
    """{ack_hash: (commit_sha, iso_ts)} from `git log` commit messages, newest
    wins per hash. Bounded scan — the ack trail is recent-history evidence."""
    if not is_git(cfg):
        return {}
    rc, out, _ = sh_checked(cfg.root, "git", "log", f"-{limit}",
                           "--format=%H%x1f%aI%x1f%B%x1e")
    if rc != 0:
        return {}
    found: dict[str, tuple[str, str]] = {}
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        parts = rec.split("\x1f", 2)
        if len(parts) < 3:
            continue
        sha, ts, body = parts[0].strip(), parts[1].strip(), parts[2]
        for m in _ACK_RE.finditer(body):
            found[m.group(1).lower()] = (sha, ts)
    return found


def _contract_ack_evidence(cfg: Cfg) -> tuple[set[str], dict[str, tuple[str, str]]]:
    """(approved_hashes, trailer_map). approved = ADMITTED contract-approval
    rows; trailer_map = Contract-Ack trailers seen in recent git history."""
    return _contract_approval_hashes(cfg), _contract_trailers(cfg)


# ---------------------------------------------------------------- protected matching

def _contract_entry_specs(cfg: Cfg, ccfg: dict) -> tuple[list[str], list[str]]:
    return _contract_entries(cfg, ccfg)


def _contract_protected_match(cfg: Cfg, entries: list[str], rel: str,
                              rows: list[dict] | None = None) -> bool:
    """Does repo-relative `rel` hit the protected set? Matches resolved rows
    exactly, declared globs via gmatch, role paths as file-or-dir prefixes,
    and fm:covers through the on-disk front-matter of the target itself (a
    covers-manual is protected because of what it declares, not its path)."""
    rel = _norm_contract_path(rel)
    if not rel:
        return False
    if rows is None:
        rows, _ = _contract_resolve(cfg, entries)
    for r in rows:
        p = r["path"].rstrip("/")
        if rel == p or rel.startswith(p + "/"):
            return True
    for e in entries:
        if e.startswith("glob:") and gmatch(rel, e[5:].strip(), cfg):
            return True
        if e.startswith("role:"):
            rp = _contract_role_path(cfg, e[5:].strip())
            if rp and (rel == rp or rel.startswith(rp.rstrip("/") + "/")):
                return True
        if e == "fm:covers" and rel.endswith(".md"):
            f = cfg.root / rel
            try:
                if f.is_file() and frontmatter(read(f)[:8000]).get("covers"):
                    return True
            except OSError:
                pass
    return False


def _contract_entry_match(cfg: Cfg, entries: list[str], rel: str) -> bool:
    """Entry-level protected match for ONE target — the same answer
    `_contract_protected_match` gives, without resolving the set.

    `_contract_resolve` costs a `git ls-files` plus a front-matter scan of
    every tracked .md (the fm:covers expansion); guard step 8 runs this on
    EVERY PreToolUse call, so the verdict path resolves nothing: declared
    `glob:` entries match via gmatch directly (which also catches protected
    targets that are not yet tracked — strictly better), `role:` entries
    resolve through cfg.paths, plain paths prefix-match, and `fm:covers`
    reads only the TARGET's own front-matter."""
    rel = _norm_contract_path(rel)
    if not rel:
        return False
    for e in entries:
        if e.startswith("glob:"):
            if gmatch(rel, e[5:].strip(), cfg):
                return True
        elif e.startswith("role:"):
            rp = _contract_role_path(cfg, e[5:].strip())
            if rp and (rel == rp or rel.startswith(rp.rstrip("/") + "/")):
                return True
        elif e == "fm:covers":
            if rel.endswith(".md"):
                f = cfg.root / rel
                try:
                    if f.is_file() and frontmatter(read(f)[:8000]).get("covers"):
                        return True
                except OSError:
                    pass
        else:
            p = _norm_contract_path(e)
            if p and (rel == p or rel.startswith(p + "/")):
                return True
    return False


def contract_verdict(cfg: Cfg, rel_path) -> tuple:
    """(code, suggestion) for one repo-relative write target — the pure
    predicate guard step 8 shares with lint. ("E037", None) when the target is
    protected; (None, None) when [contract] is absent/disabled or the path is
    not protected. Mode is the CALLER's job (guard maps warn->WARN,
    enforce->DENY, ci->silent), exactly like layout_verdict.

    Latency contract (kernel v2 F3): this runs on every guarded write, so it
    must not spawn git or scan the tree — entry-level matching only. The
    `[contract] in cfg.modules` check keeps a stray section in a non-module
    repo from paying even the config parse."""
    if _contract_table(cfg) is None:
        return (None, None)
    if "contract" not in getattr(cfg, "modules", set()):
        return (None, None)
    rel = _norm_contract_path(str(rel_path))
    if not rel or rel.startswith("../") or rel.startswith("/"):
        return (None, None)
    ccfg, _probs = _contract_cfg(cfg)
    entries, _eprobs = _contract_entries(cfg, ccfg)
    if _contract_entry_match(cfg, entries, rel):
        return ("E037", None)
    return (None, None)


# ---------------------------------------------------------------- dirty + ack state

def _contract_dirty(cfg: Cfg, entries: list[str]) -> list[str]:
    """Protected paths with uncommitted changes (staged, unstaged, untracked,
    deleted — every changed_paths status counts as a protected diff)."""
    if not is_git(cfg):
        return []
    rows, _ = _contract_resolve(cfg, entries)
    out = []
    for _st, p in changed_paths(cfg):
        p = _norm_contract_path(p)
        if p and _contract_protected_match(cfg, entries, p, rows):
            out.append(p)
    return sorted(set(out))


def _contract_acked(cfg: Cfg, chash: str) -> tuple[bool, str]:
    """(acked, evidence). Current hash is acked when an ADMITTED
    contract-approval row names it (the amend flow's durable record) or a
    `Contract-Ack: <hash>` trailer appears in recent history."""
    approved, trailers = _contract_ack_evidence(cfg)
    if chash in approved:
        return True, "admitted"
    if chash in trailers:
        return True, "trailer"
    return False, ""


def _contract_path_state(cfg: Cfg, chash: str, acked: bool, dirty: set[str],
                         path: str) -> tuple[str, str]:
    if path not in dirty:
        return "clean", ""
    if acked:
        return "dirty-acked", chash[:12]
    return "dirty-unacked", ""


def _contract_e038_findings(cfg: Cfg, chash: str, entries: list[str],
                            dirty: list[str]) -> list[str]:
    """The close-channel findings: one E038 per dirty-unacked protected path.
    Mode-independent by design — `12_close.py` applies warn/enforce/ci and
    --allow-unacked policy to these lines itself."""
    if not dirty:
        return []
    acked, _ev = _contract_acked(cfg, chash)
    if acked:
        return []
    short = chash[:12] or "?"
    return [f"E038 {p}: protected path dirty with no current Contract-Ack "
            f"({short}) — `genome contract amend --approve` then commit with "
            "the `Contract-Ack:` trailer, or close --allow-unacked"
            for p in dirty]


def contract_close_findings(cfg: Cfg) -> list[str]:
    """Frozen WP-1 hook: the unacked protected-diff class as `E038 ...` lines.
    Empty when [contract] is absent/disabled — a v1 repo is untouched."""
    if _contract_table(cfg) is None or not is_git(cfg):
        return []
    ccfg, _ = _contract_cfg(cfg)
    entries, _ = _contract_entries(cfg, ccfg)
    chash = contract_hash(cfg)
    return _contract_e038_findings(cfg, chash, entries, _contract_dirty(cfg, entries))


# ---------------------------------------------------------------- committed-range findings (E041/E042/E043/W036)

def _contract_activation_commit(cfg: Cfg) -> str:
    """Newest commit that changed the `[contract]` section's text in the config
    file — the point the contract's authority begins. `-S` counts occurrences,
    so the newest hit is the last edit that added or removed the literal."""
    if not is_git(cfg):
        return ""
    for name in ("genome.toml", "kb.toml"):
        rc, out, _ = sh_checked(cfg.root, "git", "log", "-n", "1", "-S",
                               "[contract]", "--format=%H", "--", name)
        if rc == 0 and out.strip():
            return out.strip().splitlines()[0]
    return ""


def _contract_range_commits(cfg: Cfg, entries: list[str],
                            base: str) -> list[tuple[str, str, list[str]]]:
    """[(sha, body, touched_protected_paths)] for commits in base..HEAD that
    touch the protected set, newest first. Bounded at 200 commits."""
    if not base or not is_git(cfg):
        return []
    rows, _ = _contract_resolve(cfg, entries)
    specs = [r["path"] for r in rows]
    specs += [f":(glob){e[5:].strip()}" for e in entries if e.startswith("glob:")]
    if not specs:
        return []
    # rev-list newest-first, pathspec-limited; each commit's protected touches
    # are re-derived with a second bounded walk (200 commits is the cap)
    rc2, revs, _ = sh_checked(cfg.root, "git", "rev-list", "-n", "200",
                             f"{base}..HEAD", "--", *specs)
    if rc2 != 0:
        return []
    commits = []
    for sha in [s for s in revs.split() if s]:
        body = sh(cfg.root, "git", "log", "--format=%B", "-1", sha)
        names = sh(cfg.root, "git", "diff-tree", "--root", "--no-commit-id",
                   "--name-only", "-r", "-z", sha).split("\x00")
        touched = []
        for n in names:
            n = _norm_contract_path(n)
            if n and _contract_protected_match(cfg, entries, n, rows):
                touched.append(n)
        if touched:
            commits.append((sha, body, touched))
    return commits


def _contract_newest_ack(cfg: Cfg) -> tuple[str, str, str]:
    """(hash, commit_sha, iso_ts) of the NEWEST commit carrying any
    `Contract-Ack:` trailer — the ack boundary. ("","","") when none."""
    if not is_git(cfg):
        return "", "", ""
    rc, out, _ = sh_checked(cfg.root, "git", "log", "-n", "100",
                           "--format=%H%x1f%aI%x1f%B%x1e")
    if rc != 0:
        return "", "", ""
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        parts = rec.split("\x1f", 2)
        if len(parts) < 3:
            continue
        sha, ts, body = parts[0].strip(), parts[1].strip(), parts[2]
        m = _ACK_RE.search(body)
        if m:
            return m.group(1).lower(), sha, ts
    return "", "", ""


def _contract_range_findings(cfg: Cfg, ccfg: dict, entries: list[str],
                             chash: str) -> list[str]:
    """E041/E042/E043/W036 over the committed range since the contract's
    activation commit. Skipped entirely while a contract-approval row for the
    CURRENT hash exists — the amend flow's ack commit is imminent and the
    pre-commit/CI layer owns the trailer check for it."""
    approved, _trailers = _contract_ack_evidence(cfg)
    if chash in approved:
        return []
    base = _contract_activation_commit(cfg)
    commits = _contract_range_commits(cfg, entries, base)
    newest_hash, newest_sha, newest_ts = _contract_newest_ack(cfg)
    if not commits and not newest_sha:
        return []
    out: list[str] = []
    # E041: protected-touching commits NEWER than the newest ack-carrying
    # commit that carry no trailer themselves. Position is judged against the
    # FULL range index — the ack commit itself may not touch protected paths
    # and so is absent from `commits`.
    order: dict[str, int] = {}
    if base and newest_sha:
        rc3, all_revs, _ = sh_checked(cfg.root, "git", "rev-list", "-n", "500",
                                     f"{base}..HEAD")
        if rc3 == 0:
            order = {s: i for i, s in enumerate(all_revs.split())}
    bound = order.get(newest_sha, -1) if newest_sha else -1
    unchecked = []
    for sha, body, touched in commits:
        if bound >= 0 and order.get(sha, 10**9) > bound:
            continue                     # at/below the ack boundary: covered
        if _ACK_RE.search(body):
            continue
        unchecked.append((sha, touched))
    for sha, touched in unchecked[:5]:
        out.append(f"E041 {sha[:12]}: commit touches protected path(s) "
                   f"({', '.join(touched[:3])}) with no `Contract-Ack:` trailer")
    if len(unchecked) > 5:
        out.append(f"E041 ... {len(unchecked) - 5} more protected-touching "
                   "commit(s) lack a `Contract-Ack:` trailer")
    # E042/E043 on the newest trailer evidence vs the current hash
    if newest_hash and newest_hash != chash:
        out.append(f"E042 Contract-Ack {newest_hash[:12]} != current contract "
                   f"hash {chash[:12]} — the contract drifted since the last "
                   "ack; `genome contract amend --approve` again")
    elif newest_hash == chash:
        # trailer matches current hash but no approval row -> hand-minted ack
        out.append("E043 `Contract-Ack:` trailer matches the current hash but "
                   "no `contract-approval` row exists in the ADMITTED ledger — "
                   "the ack was minted without `contract amend --approve`")
    # W036: newest ack older than ack_ttl_hours with an empty protected diff
    # since -> stale-ack hygiene, not a defect
    if newest_sha and newest_ts:
        try:
            age_h = (dt.datetime.now(dt.timezone.utc)
                     - dt.datetime.fromisoformat(newest_ts)).total_seconds() / 3600
            if age_h > float(ccfg["ack_ttl_hours"]):
                specs = [r["path"] for r in _contract_resolve(cfg, entries)[0]]
                specs += [f":(glob){e[5:].strip()}" for e in entries
                          if e.startswith("glob:")]
                diff = sh(cfg.root, "git", "diff", "--name-only",
                          f"{newest_sha}..HEAD", "--", *specs) if specs else "x"
                if not diff.strip():
                    out.append(f"W036 Contract-Ack {newest_hash[:12]} is "
                               f"{int(age_h)}h old (> ack_ttl_hours="
                               f"{ccfg['ack_ttl_hours']}) but the protected "
                               "diff since is empty — stale-ack hygiene")
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- lint surface

def lint_contract(cfg: Cfg) -> list[str]:
    """CHECKS["contract"]: config/topology findings always; committed-range
    findings under enforce/ci; E037 dirty-path findings under ci only (see the
    module header for why warn/enforce lint stays silent on dirty diffs —
    close's E038 channel owns them so --allow-unacked can work)."""
    if _contract_table(cfg) is None:
        return []
    ccfg, problems = _contract_cfg(cfg)
    entries, eprobs = _contract_entries(cfg, ccfg)
    out = list(problems) + eprobs
    mode = ccfg["mode"]
    rows, _ = _contract_resolve(cfg, entries)
    # W033: protected set at >=80% of protected_max — review-the-list advisory
    cap = int(ccfg["protected_max"])
    n = len(rows)
    if n and n >= max(1, int(cap * 0.8)):
        out.append(f"W033 [contract] protected set has {n} resolved path(s), "
                   f">= 80% of protected_max={cap} — review whether the list "
                   "still earns its size")
    # E040: resolved size over the hard cap (a set you can't review is theater)
    if n > cap:
        out.append(f"E040 [contract] resolved protected set has {n} path(s) "
                   f"> protected_max={cap} — trim `protected` or raise the cap "
                   "deliberately")
    # W035/W034 fire only for an explicitly declared `protected` list: the
    # default set's absent members (unseeded manuals, unused ledgers) are
    # skipped silently per SA4 §3.2, so an adopted repo lints clean.
    explicit = ccfg["protected"] is not None
    # W035: declared-but-absent protected paths (info-grade)
    if explicit:
        for r in rows:
            if not r["exists"] and r["kind"] in ("path", "role"):
                out.append(f"W035 {r['path']}: declared protected path absent on "
                           "disk (info — the declaration stands)")
        # W034: warn-mode summary — how many protected paths would DENY under enforce
        if mode == "warn" and n:
            out.append(f"W034 [contract] mode=\"warn\": {n} protected path(s) "
                       "would DENY under mode=\"enforce\"")
    if not is_git(cfg):
        return out
    # committed-range findings under the strict modes
    if mode in ("enforce", "ci"):
        chash = contract_hash(cfg)
        out += _contract_range_findings(cfg, ccfg, entries, chash)
    # E037: a dirty protected path IS the lint-side violation finding — emitted
    # only under ci (lint/CI fire, guard silent) so the enforce-mode
    # --allow-unacked escape on close's E038 channel keeps working.
    if mode == "ci":
        dirty = _contract_dirty(cfg, entries)
        for p in dirty[:10]:
            out.append(f"E037 {p}: protected path modified — [contract] "
                       "mode=\"ci\" fires in lint/CI only")
        if len(dirty) > 10:
            out.append(f"E037 ... {len(dirty) - 10} more protected path(s) "
                       "modified")
    return out


# ---------------------------------------------------------------- pending proposals (XDG state)

def _contract_state_dir(cfg: Cfg) -> Path:
    env = os.environ.get("GENOME_CONTRACT_DIR")
    if env:
        return Path(env)
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return base / "genome" / "contract" / repo_id(cfg)


def _contract_pending_path(cfg: Cfg) -> Path:
    return _contract_state_dir(cfg) / "pending.json"


def _contract_pending_read(cfg: Cfg) -> dict | None:
    p = _contract_pending_path(cfg)
    if not p.is_file():
        return None
    try:
        obj = json.loads(read(p))
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _contract_pending_write(cfg: Cfg, chash: str) -> None:
    p = _contract_pending_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(p, json.dumps({"hash": chash, "ts": now(),
                                "hour_bucket": _contract_hour_bucket()},
                               sort_keys=True) + "\n")


def _contract_pending_clear(cfg: Cfg) -> None:
    try:
        _contract_pending_path(cfg).unlink()
    except OSError:
        pass


def _contract_hour_bucket() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H")


def _contract_propose_token(chash: str, hour_bucket: str) -> str:
    """The token `contract propose` prints: sha256("<hash>:<hour_bucket>").
    Hash+hour bound — proves the caller saw THIS pending hash within the
    hour. `amend --approve --token` additionally accepts the reviewer/reason-
    bound form sha256("<hash>:<reviewer>:<reason>:<hour_bucket>") from SA4
    §3.2, which a CI job can compute itself."""
    return _sha(f"{chash}:{hour_bucket}")


def _contract_bound_token(chash: str, reviewer: str, reason: str,
                          hour_bucket: str) -> str:
    return _sha(f"{chash}:{reviewer}:{reason}:{hour_bucket}")


# ---------------------------------------------------------------- approval row (ADMITTED.jsonl, §3.4 shape)

def _contract_admit_append(cfg: Cfg, fields: dict) -> dict:
    """Append one hash-chained row to the ADMITTED ledger, using the §3.4 field
    names (`prev_hash`, not the learn ledger's `prev`). Chain discipline is
    identical: prev_hash = sha256 of the previous RAW line (genesis = 64
    zeros), hash = sha256 of the canonical row minus `hash`."""
    p = _contract_admit_ledger(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = _contract_admit_rows(cfg)
    seq = 1
    prev_hash = "0" * 64
    adm_seq = 0
    for raw, obj in rows:
        prev_hash = _sha(raw)
        if isinstance(obj, dict) and isinstance(obj.get("seq"), int):
            seq = max(seq, obj["seq"] + 1)
        if isinstance(obj, dict) and str(obj.get("id", "")).startswith("ADM-"):
            adm_seq += 1
    clean = {k: v for k, v in fields.items()
             if k not in ("seq", "ts", "prev_hash", "hash", "id")}
    row = {"id": f"ADM-{dt.datetime.now().strftime('%Y%m%d')}-{adm_seq + 1:04d}",
           "seq": seq, "ts": now(), **clean, "prev_hash": prev_hash}
    row["hash"] = _sha(_canon(row))
    line = json.dumps(row, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    with open(p, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return row


# ---------------------------------------------------------------- pre-commit / CI emitters

_CONTRACT_PRE_COMMIT = r'''#!/bin/sh
# genome-contract-pre-commit — [contract] protected-surface gate (SA4 §3.2, L2).
# Installed by `genome contract install-hook --target pre-commit --apply`.
#
# Blocks a commit that stages protected paths unless the ack state is current:
# either HEAD's message carries `Contract-Ack: <contract_hash>` (the ack
# commit's trailer covers the range it opens) or the ADMITTED ledger already
# holds a `contract-approval` row for the current hash (the amend flow's ack
# commit is imminent — the hook lets it land so the trailer can ride on it).
#
# Honest limits (D25): `git commit --no-verify` bypasses this entirely, and a
# host without hooks never runs it — the CI template is the layer that cannot
# be skipped locally. The `Contract-Ack:` trailer and the ADMITTED.jsonl
# approval chain are unkeyed, tamper-EVIDENT guardrails, not a cryptographic
# boundary: a writer who can edit the repo can forge either (the chain
# detects post-hoc breakage; it cannot prove who wrote a row). Non-spoofable
# enforcement is protected-branch PR review plus the enforcing CI workflow —
# see templates/ci/genome-contract.yml. The inline `python3 -c` matcher below
# is a heuristic port of the gmatch dialect (F6): it is the fast path, and
# `genome contract status`/`paths` remain the source of truth.
set -u
GENOME="${GENOME_BIN:-genome}"
command -v "$GENOME" >/dev/null 2>&1 || {
    echo "genome-contract: $GENOME not on PATH — skipping contract gate" >&2
    exit 0
}

staged=$(git diff --cached --name-only --diff-filter=ACMR 2>/dev/null) || exit 0
[ -z "$staged" ] && exit 0

status_json=$("$GENOME" contract status --json 2>/dev/null) || exit 0
[ -z "$status_json" ] && exit 0
paths_json=$("$GENOME" contract paths --json 2>/dev/null) || exit 0
[ -z "$paths_json" ] && exit 0

# staged ∩ protected, matched against resolved paths AND declared glob:
# entries (gmatch dialect: `*` in-segment, `**` across, `?` one char)
unacked=$(printf '%s\n' "$staged" | STATUS_JSON="$status_json" PATHS_JSON="$paths_json" python3 -c '
import json, os, re, sys
try:
    status = json.loads(os.environ.get("STATUS_JSON") or "{}")
    doc = json.loads(os.environ.get("PATHS_JSON") or "{}")
except Exception:
    sys.exit(0)
hash = str(status.get("hash") or "")
if not hash:
    sys.exit(0)
paths = [r.get("path", "") for r in doc.get("protected", []) if r.get("path")]
pats = []
for r in doc.get("protected", []):
    e = str(r.get("entry") or "")
    if e.startswith("glob:"):
        pats.append(e[5:].lstrip("/"))
def rx(p):
    out = []
    for t in re.findall(r"\*\*/?|\*|\?|[^*?]+", p):
        if t == "**/":
            out.append("(?:.*/)?")
        elif t == "**":
            out.append(".*")
        elif t == "*":
            out.append("[^/]*")
        elif t == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(t))
    return re.compile("".join(out))
res = [rx(p) for p in pats]
for line in sys.stdin:
    f = line.strip()
    if not f:
        continue
    if f in paths or any(r.fullmatch(f) for r in res):
        # dirty-unacked rows in status are the ones that must not commit;
        # clean rows are already committed state and pass through
        print(f)
' 2>/dev/null) || unacked=""
[ -z "$unacked" ] && exit 0

hash=$(printf '%s' "$status_json" | sed -n 's/.*"hash":"\([0-9a-f]*\)".*/\1/p')
[ -z "$hash" ] && exit 0

# 1) HEAD carries the current ack trailer -> the range is covered.
if git log -1 --format=%B 2>/dev/null | grep -q "Contract-Ack: $hash"; then
    exit 0
fi

# 2) The approval-row bypass counts only when the ADMITTED chain verifies —
#    `contract status` reports approval_chain_ok, and a broken/tampered chain
#    yields no trusted approval evidence (fail-closed, kernel v2 F1). A
#    genome too old to report the key is NOT a pass: refuse loudly instead of
#    failing open on missing evidence.
chain_ok=$(printf '%s' "$status_json" | python3 -c 'import json,sys
try:
    v = json.load(sys.stdin).get("approval_chain_ok")
except Exception:
    v = None
print("1" if v is True else ("0" if v is False else "missing"))' 2>/dev/null) || chain_ok="missing"
if [ "$chain_ok" = "missing" ]; then
    gver=$("$GENOME" --version 2>/dev/null | sed -n 's/^genome //p')
    echo "genome-contract: GENOME_BIN (${gver:-unknown}) lacks approval_chain_ok — upgrade genome or set GENOME_BIN" >&2
    exit 1
fi
if [ "$chain_ok" != "1" ]; then
    echo "genome-contract: ADMITTED approval chain is broken — refusing commit" >&2
    exit 1
fi

# 3) A contract-approval row for the current hash exists -> the amend flow's
#    ack commit is imminent; let it land (it must carry the trailer).
ledger="docs/kb/ADMITTED.jsonl"
if [ -f "$ledger" ] && grep -F '"contract-approval"' "$ledger" 2>/dev/null \
        | grep -qF "contract:$hash"; then
    exit 0
fi

echo "genome-contract: refusing commit — staged protected path(s):" >&2
printf '%s\n' "$unacked" | sed 's/^/  /' >&2
echo "  approve the contract change, then commit with the trailer:" >&2
echo "    genome contract amend --approve --reviewer <id> --reason <why>" >&2
echo "    git commit -m \"...\" -m \"Contract-Ack: $hash\"" >&2
echo "  (bypass: git commit --no-verify — CI still enforces; see SA4 §3.2)" >&2
exit 1
'''

_CONTRACT_CI_YML = r'''# genome-contract — [contract] protected-surface CI gate (SA4 §3.2, L2).
# Copy to .github/workflows/genome-contract.yml via
# `genome contract install-hook --target ci --apply`.
#
# This is the layer `git commit --no-verify` cannot skip: it inspects the PR
# head commit's message and the protected-path diff on the runner, and the
# lint step below is ENFORCING (no --advisory, no || true) — a contract-code
# finding fails the check.
#
# Threat boundary (honest): the `Contract-Ack:` trailer and the unkeyed
# docs/kb/ADMITTED.jsonl approval chain are tamper-EVIDENT honesty
# guardrails, not a cryptographic boundary — anyone who can push to the repo
# can forge a trailer or append a well-formed approval row (the chain
# detects breakage after the fact; it cannot prove who wrote a row). The
# non-spoofable enforcement lives in two places a forger cannot reach:
#   1. THIS workflow as a required status check on protected-path PRs;
#   2. protected-branch review — add a CODEOWNERS entry for the protected
#      paths so a human approves every contract-touching diff.
name: genome-contract
on:
  pull_request:

jobs:
  contract:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install genome CLI
        run: |
          if [ -f scripts/genome ]; then
            sudo install -m 755 scripts/genome /usr/local/bin/genome
          else
            python3 -m pip install genome-cli || true
          fi
      - name: Contract lint codes
        run: |
          genome lint --code E037 E041 E043 E044
      - name: Contract-Ack trailer on protected diff
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
          HEAD_SHA: ${{ github.event.pull_request.head.sha }}
        run: |
          set -eu
          changed=$(git diff --name-only "$BASE_SHA...$HEAD_SHA")
          [ -z "$changed" ] && exit 0
          status_json=$(genome contract status --json 2>/dev/null || true)
          paths_json=$(genome contract paths --json 2>/dev/null || true)
          [ -z "$status_json" ] && exit 0
          [ -z "$paths_json" ] && exit 0
          unacked=$(printf '%s\n' "$changed" | STATUS_JSON="$status_json" PATHS_JSON="$paths_json" python3 -c '
          import json, os, re, sys
          try:
              status = json.loads(os.environ.get("STATUS_JSON") or "{}")
              doc = json.loads(os.environ.get("PATHS_JSON") or "{}")
          except Exception:
              sys.exit(0)
          if not str(status.get("hash") or ""):
              sys.exit(0)
          paths = [r.get("path", "") for r in doc.get("protected", []) if r.get("path")]
          pats = []
          for r in doc.get("protected", []):
              e = str(r.get("entry") or "")
              if e.startswith("glob:"):
                  pats.append(e[5:].lstrip("/"))
          def rx(p):
              out = []
              for t in re.findall(r"\*\*/?|\*|\?|[^*?]+", p):
                  if t == "**/":
                      out.append("(?:.*/)?")
                  elif t == "**":
                      out.append(".*")
                  elif t == "*":
                      out.append("[^/]*")
                  elif t == "?":
                      out.append("[^/]")
                  else:
                      out.append(re.escape(t))
              return re.compile("".join(out))
          res = [rx(p) for p in pats]
          for line in sys.stdin:
              f = line.strip()
              if f and (f in paths or any(r.fullmatch(f) for r in res)):
                  print(f)
          ' 2>/dev/null || true)
          [ -z "$unacked" ] && exit 0
          hash=$(printf '%s' "$status_json" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("hash",""))')
          [ -z "$hash" ] && exit 0
          msg=$(git log -1 --format=%B "$HEAD_SHA")
          if ! printf '%s' "$msg" | grep -q "Contract-Ack: $hash"; then
            echo "::error::PR touches [contract] protected paths without a current Contract-Ack trailer"
            echo "protected paths touched:"
            printf '%s\n' "$unacked"
            echo "expected trailer: Contract-Ack: $hash"
            echo "approve via: genome contract amend --approve --reviewer <id> --reason <why>"
            exit 1
          fi
'''


# ---------------------------------------------------------------- `genome contract`

def cmd_contract(args) -> None:
    cfg = find_cfg()
    sub = getattr(args, "contract_cmd", None)
    if _contract_table(cfg) is None:
        die("`genome contract` is registered by the kernel-v2 spine but this "
            "repo has no active [contract] section — the surface is "
            "presence-gated (V2_HANDLERS['contract'] is gated off); add "
            "`[contract]` (or `genome init --v2`) first", ERR)
    if sub == "status":
        return _contract_status(cfg, args)
    if sub == "propose":
        return _contract_propose(cfg, args)
    if sub == "paths":
        return _contract_paths(cfg, args)
    if sub == "amend":
        return _contract_amend(cfg, args)
    if sub == "install-hook":
        return _contract_install_hook(cfg, args)
    die("genome contract needs a subcommand: status | propose | paths | amend | install-hook", ERR)


def _contract_view(cfg: Cfg) -> tuple[dict, list[str], list[dict], str]:
    ccfg, problems = _contract_cfg(cfg)
    entries, eprobs = _contract_entries(cfg, ccfg)
    rows, _ = _contract_resolve(cfg, entries)
    return ccfg, problems + eprobs, rows, contract_hash(cfg)


def _contract_status(cfg: Cfg, args) -> None:
    ccfg, problems, rows, chash = _contract_view(cfg)
    mode = ccfg["mode"]
    dirty = set(_contract_dirty(cfg, _contract_entries(cfg, ccfg)[0])) \
        if is_git(cfg) else set()
    acked, ev = _contract_acked(cfg, chash)
    pending = _contract_pending_read(cfg)
    proposals = 1 if pending else 0
    protected = []
    for r in rows:
        state, ack = _contract_path_state(cfg, chash, acked, dirty, r["path"])
        protected.append({"entry": r["entry"], "path": r["path"], "state": state,
                          "ack": ack})
    doc = {"hash": chash, "mode": mode, "protected": protected,
           "proposals": proposals,
           "approval_chain_ok": _contract_rows_chain_ok(_contract_admit_rows(cfg))}
    if problems:
        doc["config_errors"] = problems
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(f"contract hash {chash[:12] or '(unresolvable)'}  mode={mode}  "
          f"protected={len(protected)}  proposals={proposals}")
    if ev:
        print(f"  ack evidence: {ev}")
    for p in protected:
        mark = {"clean": " ", "dirty-unacked": "!", "dirty-acked": "~"}[p["state"]]
        print(f"  {mark} {p['state']:14} {p['path']}")
    if problems:
        for pr in problems:
            print(f"  {pr}")


def _contract_propose(cfg: Cfg, args) -> None:
    _ccfg, problems, _rows, chash = _contract_view(cfg)
    if problems:
        die("contract config invalid — fix the E040 findings first: "
            + "; ".join(problems), ERR)
    hb = _contract_hour_bucket()
    token = _contract_propose_token(chash, hb)
    ttl = int(_contract_view(cfg)[0]["amend_token_ttl_minutes"])
    _contract_pending_write(cfg, chash)
    doc = {"pending_hash": chash, "hour_bucket": hb,
           "approve_token": token, "token_ttl_minutes": ttl,
           "note": "token = sha256(<hash>:<hour_bucket>); amend --approve also "
                   "accepts sha256(<hash>:<reviewer>:<reason>:<hour_bucket>)"}
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(f"contract propose: pending hash {chash}")
    print(f"  approve_token: {token}")
    print(f"  token bound to hour bucket {hb} (ttl {ttl} min)")
    print("  next: `genome contract amend --approve --reviewer <id> "
          "--reason <why> [--token <tok>]`, then commit with "
          f"`Contract-Ack: {chash}`")


def _contract_paths(cfg: Cfg, args) -> None:
    _ccfg, problems, rows, _chash = _contract_view(cfg)
    doc = {"protected": [{"entry": r["entry"], "path": r["path"],
                          "exists": r["exists"]} for r in rows],
           "count": len(rows),
           "max": int(_contract_view(cfg)[0]["protected_max"])}
    if problems:
        doc["config_errors"] = problems
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(f"contract protected set: {len(rows)} path(s)")
    for r in rows:
        print(f"  {' ' if r['exists'] else '!'} {r['path']}  ({r['entry']})")
    for pr in problems:
        print(f"  {pr}")


def _contract_amend(cfg: Cfg, args) -> None:
    if not getattr(args, "approve", False):
        die("contract amend needs --approve (the TTY-or-token gate is the "
            "whole point of the command)", ERR)
    ccfg, problems, _rows, chash = _contract_view(cfg)
    if problems:
        die("contract config invalid — fix the E040 findings first: "
            + "; ".join(problems), ERR)
    reviewer = str(getattr(args, "reviewer", "") or "").strip()
    reason = str(getattr(args, "reason", "") or "").strip()
    if not reviewer or not reason:
        die("contract amend --approve needs --reviewer <id> and "
            "--reason <text> — the approval row records both", ERR)
    # E044: reviewers allowlist, when declared, is mandatory membership
    reviewers = [str(x) for x in ccfg["reviewers"]]
    if reviewers and reviewer not in reviewers:
        die(f"E044 reviewer `{reviewer}` is not in [contract] reviewers "
            f"({', '.join(reviewers)})", ERR)
    # dedup (kernel v2 F1): the exact `contract:<hash>` is already approved in
    # a VALID chain — appending again would only grow the ledger, and a stale
    # pending proposal must not block the idempotent answer. `--force`
    # re-approves deliberately (e.g. after a reviewer change). A broken chain
    # yields an empty approved set, so this can never dedup against forged
    # evidence.
    if chash in _contract_approval_hashes(cfg) \
            and not getattr(args, "force", False):
        doc = {"ok": True, "hash": chash, "deduplicated": True,
               "note": "contract:<hash> already approved in ADMITTED.jsonl — "
                       "no new row appended (pass --force to re-approve)"}
        if getattr(args, "json", False):
            jprint(doc)
        else:
            print(f"contract amend: {chash[:12]}… already approved — "
                  "no new ledger row (use --force to re-approve)")
        return
    # E039: a stored proposal that expired or was superseded must be re-made
    pending = _contract_pending_read(cfg)
    if pending:
        ph = str(pending.get("hash") or "")
        pts = str(pending.get("ts") or "")
        ttl_min = int(ccfg["amend_token_ttl_minutes"])
        expired = False
        if pts:
            try:
                age = (dt.datetime.now() - dt.datetime.strptime(pts[:16], "%Y-%m-%dT%H:%M")).total_seconds() / 60
                expired = age > ttl_min
            except ValueError:
                expired = True
        if ph != chash:
            die(f"E039 pending proposal {ph[:12] or '?'}… was superseded by the "
                f"current hash {chash[:12]}… — re-run `genome contract propose`", ERR)
        if expired:
            die(f"E039 pending proposal for {chash[:12]}… expired "
                f"(>{ttl_min} min) — re-run `genome contract propose`", ERR)
    # the frozen gate: interactive TTY with reviewer+reason, OR a valid token.
    # `GENOME_CONTRACT_APPROVE=1` is deliberately NOT consulted — an env var is
    # exactly the spoof the TTY/token boundary exists to refuse (D25).
    token = str(getattr(args, "token", "") or "").strip()
    # hour buckets to try: now, plus the pending proposal's own bucket — the
    # token propose printed stays valid across an hour boundary inside the TTL
    buckets = {_contract_hour_bucket()}
    if pending and str(pending.get("hour_bucket") or ""):
        buckets.add(str(pending["hour_bucket"]))
    valid_token = bool(token) and any(
        token in (_contract_propose_token(chash, hb),
                  _contract_bound_token(chash, reviewer, reason, hb))
        for hb in buckets)
    tty_ok = bool(sys.stdin.isatty())
    if not (tty_ok or valid_token):
        die("E045 contract amend --approve refused: no interactive TTY and no "
            "valid --token — run `genome contract propose` for a token, or "
            "approve from a terminal", ERR)
    # approval row -> ADMITTED.jsonl (kind:"contract-approval", §3.4 shape)
    today = dt.date.today()
    expires = (today + dt.timedelta(days=_CONTRACT_APPROVAL_TTL_DAYS)).isoformat()
    row = _contract_admit_append(cfg, {
        "kind": "contract-approval",
        "path_or_claim": f"contract:{chash}",
        "reason": reason,
        "owner": reviewer,
        "created": today.isoformat(),
        "expires": expires,
        "evidence_tier": "T1",
        "status": "active",
    })
    _contract_pending_clear(cfg)
    trailer = f"Contract-Ack: {chash}"
    doc = {"ok": True, "hash": chash, "reviewer": reviewer, "reason": reason,
           "approval_id": row.get("id"), "ledger": cfg.rel(_contract_admit_ledger(cfg)),
           "trailer": trailer}
    if getattr(args, "json", False):
        jprint(doc)
    else:
        print(f"contract amend: approved {chash[:12]}… by {reviewer}")
        print(f"  reason: {reason}")
        print(f"  approval: {row.get('id')} -> {doc['ledger']}")
        print("  commit with the trailer:")
    # the trailer line is ALWAYS last — it is the thing the commit needs (§4.4)
    print(trailer)


def _contract_install_hook(cfg: Cfg, args) -> None:
    target = str(getattr(args, "target", "") or "")
    apply_it = bool(getattr(args, "apply", False))
    if target == "pre-commit":
        content, dest_rel = _CONTRACT_PRE_COMMIT, ".git/hooks/pre-commit"
    elif target == "ci":
        content, dest_rel = _CONTRACT_CI_YML, ".github/workflows/genome-contract.yml"
    else:
        die("contract install-hook --target must be pre-commit or ci", ERR)
    dest = cfg.root / dest_rel
    doc = {"target": target, "apply": apply_it, "path": dest_rel,
           "content": content}
    if getattr(args, "json", False):
        jprint(doc)
        return
    if not apply_it:
        print(f"genome contract install-hook — target: {target} (dry-run)")
        print(f"  would write: {dest_rel}")
        print("  --- emitted file ---")
        print(content, end="")
        return
    if target == "pre-commit":
        if dest.exists():
            existing = read(dest)
            if "genome-contract-pre-commit" in existing:
                print(f"install-hook: {dest_rel} already carries the genome "
                      "contract gate — unchanged")
                return
            # never overwrite a non-genome hook: append a sourced fragment
            frag = dest.with_name("genome-contract-pre-commit.sh")
            atomic_write(frag, content)
            os.chmod(frag, 0o755)
            marker = "\n# >>> genome-contract-pre-commit >>>\n"
            tail = marker + f'. "$(git rev-parse --show-toplevel)/{frag.relative_to(cfg.root).as_posix()}"\n'
            atomic_write(dest, existing.rstrip("\n") + "\n" + tail)
            print(f"install-hook: appended genome contract gate to {dest_rel} "
                  f"(fragment at {frag.relative_to(cfg.root).as_posix()})")
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(dest, content)
            os.chmod(dest, 0o755)
            print(f"install-hook: wrote {dest_rel}")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and "genome-contract" in read(dest):
            print(f"install-hook: {dest_rel} already exists — unchanged")
        else:
            atomic_write(dest, content)
            print(f"install-hook: wrote {dest_rel}")


# ---------------------------------------------------------------- lint dispatch + verb registration
CHECKS["contract"] = lint_contract
V2_HANDLERS["contract"] = cmd_contract
