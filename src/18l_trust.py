# ---------------------------------------------------------------- trust: RECEIPTS ledger + derived T0-T3 tiers (SA4 §3.5/§5, WP-3)
#
# `docs/kb/RECEIPTS.jsonl` is the second hash-chained ledger under `[admit]`:
# one row per gate run, `prev_hash` = sha256 of the previous raw line, `hash` =
# sha256 of the canonical row minus `hash` — the same discipline as
# ADMITTED.jsonl (18k) and the learn ledger (18h). `genome receipts record`
# NEVER executes the command it receipts: the agent runs the gate, genome hashes
# `--stdout-file` (or `-` for stdin) and fingerprints the tree, so a receipt is
# evidence ABOUT a run, not a run itself — there is no shell=True path at all.
#
# `derived_tier` is computed here by the domain rules in §5, never taken from a
# flag (there is deliberately no --tier argument; a caller-supplied tier would
# be self-labeling, the exact thing the ledger exists to prevent).
#
# `genome trust <target>` derives the tier top-down: T3 (open/scaffolded) →
# T2 (default) → T1 (verified manual coverage or an ADMITTED row at T1) → T0
# (fresh receipt + domain proof). The ADMITTED overlay only annotates — an
# admission can explain a tier, never raise one. Domain caps that matter:
#   * Lean 4: zero `sorry`/`admit`/`native_decide` tokens + a fresh build receipt.
#   * Empirical: prereg sha256 locked in an experiment manifest + a fresh
#     replication receipt.
#   * Corpus: canonical texts verified against declared edition/passage hashes;
#     commentary can NEVER reach T0 (a T0 receipt on commentary is E335).
#   * Non-git trees have no input fingerprint → receipts cap at T1.

_RCP_REQUIRED = ("receipt_id", "seq", "ts", "contract_id", "cmd", "exit_code",
                 "stdout_sha256", "input_sha256", "derived_tier", "domain",
                 "timestamp", "meta", "prev_hash", "hash")
_TIER_RANK = {"T0": 3, "T1": 2, "T2": 1, "T3": 0}
_MAX_FINDINGS = 20

# Domain detectors — repo-level, cheap (one tracked() scan each).
_LEAN_FILES = ("*.lean", "**/*.lean", "lakefile.*", "lean-toolchain")
_CORPUS_GLOBS = ("corpus/**", "corpora/**", "texts/**", "sources/**", "canonical/**")
_PREREG_NAMES = ("prereg.md", "preregistration.md", "pre_registration.md")
_COMMENTARY_GLOBS = ("**/commentary/**", "**/commentaries/**", "**/exegesis/**",
                    "**/gloss*/**", "commentary/**", "commentaries/**")
_SCAFFOLD_SEGMENTS = ("scaffold", "scaffolding", "template", "templates",
                      "example", "examples", "demo")
# A receipt whose cmd looks like a build/audit for the domain.
_LEAN_BUILD_RE = re.compile(r"\b(lake\s+(build|env)|lean\b|lakefile)", re.I)
_REPLICATE_RE = re.compile(r"replicat|holdout|confirm", re.I)


# ---------------------------------------------------------------- domain packs (F4)
#
# Active `[domains]` packs may suggest [trust]/[receipts] keys (SA4 §6,
# merged by domains_effective in 18p). A pack that declares a key REPLACES
# the built-in default for that key; a pack that stays silent leaves the
# default. Packs can only suggest — genome.toml never restates these keys,
# so the pack list IS the override channel. Broken/absent packs degrade to
# the defaults, never to a crash (E336 owns pack validation).

def _trust_pack_eff(cfg: Cfg) -> dict:
    """{"trust": {...}, "receipts": {...}} merged from active packs, or {}."""
    try:
        if "domains" not in getattr(cfg, "modules", set()):
            return {}
        fn = globals().get("domains_effective")
        if fn is None:
            return {}
        eff = fn(cfg)
        return {"trust": eff.get("trust") or {},
                "receipts": eff.get("receipts") or {}}
    except Exception:
        return {}


def _pack_flag(trust: dict, key: str, default: bool) -> bool:
    v = trust.get(key)
    return v if isinstance(v, bool) else default


def _commentary_globs(cfg: Cfg, peff: dict | None = None) -> tuple:
    """Pack-declared [trust] commentary_globs when non-empty, else the
    built-in defaults — the floor a pack can narrow or widen, never silently
    drop (an empty list means 'pack has no opinion', not 'no commentary')."""
    gl = ((peff or {}).get("trust") or {}).get("commentary_globs")
    if isinstance(gl, list) and gl:
        return tuple(str(x) for x in gl if str(x).strip())
    return _COMMENTARY_GLOBS


def _pack_cmd_hit(rcpts: dict, role: str, row: dict) -> bool:
    """Does a receipt's cmd satisfy a pack-declared [receipts] <role>_cmd?
    Whitespace-normalized substring — `lake build --wfail` satisfies a
    declared `lake build` gate."""
    want = str(rcpts.get(f"{role}_cmd") or "").strip()
    if not want:
        return False
    w = " ".join(want.split()).lower()
    rc = " ".join(str(row.get("cmd") or "").split()).lower()
    return bool(rc) and w in rc


def _rcp_on(cfg: Cfg) -> bool:
    try:
        return "admit" in cfg.modules and _adm_cfg(cfg)["enabled"]
    except _AdmitConfigError:
        return False


def _rcp_path(cfg: Cfg) -> Path:
    return cfg.root / _adm_cfg(cfg)["receipts"]


def _rcp_rows(cfg: Cfg) -> list[tuple[str, object]]:
    p = _rcp_path(cfg)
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


def _rcp_chain_errors(rows: list[tuple[str, object]]) -> list[str]:
    errs = []
    for i, (raw, obj) in enumerate(rows):
        if not isinstance(obj, dict):
            errs.append(f"line {i + 1}: not a JSON object")
            continue
        expect = "0" * 64 if i == 0 else _adm_sha(rows[i - 1][0])
        if obj.get("prev_hash") != expect:
            errs.append(f"line {i + 1}: prev_hash mismatch (chain break)")
        body = {k: v for k, v in obj.items() if k != "hash"}
        if obj.get("hash") != _adm_sha(_adm_canon(body)):
            errs.append(f"line {i + 1}: hash mismatch (row edited)")
    return errs


def _rcp_verify(cfg: Cfg) -> dict:
    rows = _rcp_rows(cfg)
    errors = _rcp_chain_errors(rows)
    for i, (raw, obj) in enumerate(rows):
        if isinstance(obj, dict):
            missing = [k for k in _RCP_REQUIRED if k not in obj]
            for k in missing:
                errors.append(f"line {i + 1}: missing required key `{k}`")
    return {"ok": not errors, "rows": len(rows), "errors": errors}


def _rcp_append(cfg: Cfg, fields: dict) -> dict:
    p = _rcp_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = _rcp_rows(cfg)
    seq = 1
    prev = "0" * 64
    for raw, obj in rows:
        if isinstance(obj, dict) and isinstance(obj.get("seq"), int):
            seq = max(seq, obj["seq"] + 1)
        prev = _adm_sha(raw)
    clean = {k: v for k, v in fields.items()
             if k not in ("seq", "ts", "receipt_id", "prev_hash", "hash")}
    ts = now()
    row = {"receipt_id": f"RCP-{today().replace('-', '')}-{seq:04d}",
           "seq": seq, "ts": ts, "timestamp": ts, **clean, "prev_hash": prev}
    row["hash"] = _adm_sha(_adm_canon(row))
    with open(p, "a", encoding="utf-8") as f:
        f.write(_adm_canon(row) + "\n")
    return row


# ---------------------------------------------------------------- evidence primitives

def _git_fingerprint(cfg: Cfg) -> str | None:
    """sha256(head:tree:sorted_dirty_paths); None outside git or on any git failure.

    The [admit] ledgers themselves are excluded from dirty_paths: they are the
    evidence store, not the evidenced tree — otherwise appending a receipt would
    change the fingerprint the receipt just recorded and T0 would be unreachable."""
    if not is_git(cfg):
        return None
    try:
        head = sh(cfg.root, "git", "rev-parse", "HEAD").strip()
        tree = sh(cfg.root, "git", "rev-parse", "HEAD^{tree}").strip()
        if not head or not tree:
            return None
        excl: set[str] = set()
        try:
            ac = _adm_cfg(cfg)
            excl = {ac["ledger"], ac["receipts"]}
        except _AdmitConfigError:
            pass
        dirty = []
        for line in sorted(sh(cfg.root, "git", "status", "--porcelain").splitlines()):
            path = line[3:].split(" -> ")[-1].strip().strip('"')
            # porcelain collapses fully-untracked dirs to `?? dir/` — exclude a
            # line when it IS a ledger path or an ancestor dir of one
            if any(path == e or e.startswith(path) or path.startswith(e) for e in excl):
                continue
            dirty.append(line)
        return _adm_sha(f"{head}:{tree}:{';'.join(dirty)}")
    except Exception:
        return None


def _receipt_fresh(row: dict, ttl_days: int) -> bool:
    try:
        ts = dt.datetime.fromisoformat(str(row.get("ts", "")).replace(" ", "T"))
    except ValueError:
        return False
    return (dt.datetime.now() - ts).days <= ttl_days


def _detect_domains(cfg: Cfg, target: str = "") -> list[str]:
    """Applicable trust profiles. `software` is always the generic baseline;
    lean/corpus/empirical join when the tree (or the target itself) shows them."""
    files = tracked(cfg)
    t = (target or "").strip().lstrip("/")
    specials = set()
    if (t and (t.endswith(".lean") or any(gmatch(t, g, cfg) for g in _LEAN_FILES))) \
            or any(f.endswith(".lean") or "/lakefile" in f or f.endswith("lean-toolchain")
                   or any(gmatch(f, g, cfg) for g in _LEAN_FILES) for f in files):
        specials.add("lean")
    if (t and any(gmatch(t, g, cfg) for g in _CORPUS_GLOBS)) \
            or any(any(gmatch(f, g, cfg) for g in _CORPUS_GLOBS) for f in files):
        specials.add("corpus")
    pre = [f for f in files if "prereg" in Path(f).name.lower()]
    exp = [f for f in files if "/experiment" in f.lower() or f.lower().startswith("experiments/")]
    if pre or exp:
        specials.add("empirical")
    # `software` is the baseline ONLY when no specialist profile claims the tree —
    # a lean/empirical/corpus repo must not get the generic receipt rule's T0.
    domains = specials or {"software"}
    if t and any(seg in _SCAFFOLD_SEGMENTS for seg in Path(t).parts):
        domains.add("scaffold")
    return sorted(domains)


def _is_commentary(cfg: Cfg, target: str, peff: dict | None = None) -> bool:
    t = target.strip().lstrip("/")
    cm = globals().get("cover_match")
    if cm is not None:
        # dir-level targets (`trust corpora/commentary`) match `…/**` globs
        # through the sentinel-child rule (F7)
        return bool(t) and cm(cfg, t, list(_commentary_globs(cfg, peff)))
    return bool(t) and any(gmatch(t, g, cfg) for g in _commentary_globs(cfg, peff))


def _corpus_manifest_hashes(cfg: Cfg) -> dict[str, set[str]]:
    """{relpath: {sha256,...}} declared by corpus manifests (toml under corpus globs)."""
    out: dict[str, set[str]] = {}
    files = [f for f in tracked(cfg) if f.endswith(".toml")
             and any(gmatch(f, g, cfg) for g in _CORPUS_GLOBS)]
    if not files:
        # also accept a top-level corpus.toml / manifest.toml naming corpus paths
        files = [f for f in tracked(cfg) if Path(f).name in ("corpus.toml", "manifest.toml")
                 and any(gmatch(f, g, cfg) for g in ("corpus*/**", "**/corpus*/**", "manifest.toml"))]
    for rel in files:
        try:
            data = tomllib.loads(read(cfg.root / rel))
        except Exception:
            continue
        for section in ("texts", "entries", "files", "hashes", "sources"):
            items = data.get(section)
            if isinstance(items, dict):
                items = [dict(v, path=k) if isinstance(v, dict) else {"path": k} for k, v in items.items()]
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                p = str(it.get("path") or it.get("file") or it.get("id") or "")
                hs = {str(it.get(k)) for k in ("sha256", "hash", "edition_hash", "passage_hash")
                      if it.get(k)}
                if p and hs:
                    out.setdefault(p, set()).update(hs)
    return out


def _file_sha256(cfg: Cfg, rel: str) -> str | None:
    p = cfg.root / rel
    if not p.is_file():
        return None
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def _lean_dirty_tokens(cfg: Cfg, target: str) -> list[str]:
    """Files under target (or all lean files) still carrying sorry/admit/native_decide."""
    tok = re.compile(r"\b(sorry|admit|native_decide)\b")
    files = [f for f in tracked(cfg) if f.endswith(".lean")]
    if target and target != "all":
        t = target.strip().lstrip("/")
        files = [f for f in files if f == t or f.startswith(t.rstrip("/") + "/")]
    dirty = []
    for f in files:
        try:
            hits = [m.group(1) for m in tok.finditer(read(cfg.root / f))]
        except OSError:
            continue
        if hits:
            dirty.append(f"{f}({','.join(sorted(set(hits)))})")
    return dirty


def _prereg_status(cfg: Cfg, target: str) -> tuple[str, str]:
    """(state, detail): locked | missing | mismatch | none. An experiment toml's
    `prereg_sha256` must equal sha256 of the prereg file it names."""
    exps = [f for f in tracked(cfg) if f.endswith(".toml")
            and ("/experiment" in f.lower() or f.lower().startswith("experiments/"))]
    preregs = {f: _file_sha256(cfg, f) for f in tracked(cfg)
               if Path(f).name.lower() in _PREREG_NAMES or "prereg" in Path(f).name.lower()}
    preregs = {k: v for k, v in preregs.items() if v}
    if target and target != "all":
        t = target.strip().lstrip("/")
        exps = [f for f in exps if f == t or f.startswith(t.rstrip("/") + "/") or t in f]
        preregs = {k: v for k, v in preregs.items() if k == t or t in k}
    if not exps and not preregs:
        return "none", "no preregistration artifacts"
    for ef in exps:
        try:
            data = tomllib.loads(read(cfg.root / ef))
        except Exception:
            continue
        want = str(data.get("prereg_sha256") or "")
        pre = str(data.get("prereg") or data.get("prereg_path") or "")
        if want and pre:
            got = _file_sha256(cfg, pre)
            if got is None:
                return "missing", f"{ef}: prereg `{pre}` not found"
            if got != want:
                return "mismatch", f"{ef}: prereg sha256 drifted ({pre})"
            return "locked", f"{ef}: prereg locked ({pre[:40]})"
        if want:
            # sha declared but no path: match against any known prereg hash
            if want in preregs.values():
                return "locked", f"{ef}: prereg sha256 locked"
            return "mismatch", f"{ef}: prereg_sha256 matches no prereg file"
    if preregs:
        return "unlocked", f"{len(preregs)} prereg file(s) but no experiment locks prereg_sha256"
    return "missing", "experiment manifest without prereg_sha256"


def _receipt_covers(row: dict, target: str) -> bool:
    """Does a receipt's declared coverage include `target`?"""
    t = (target or "").strip().lstrip("/") or "all"
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    paths = [str(x) for x in (meta.get("paths") or [])]
    paths += [str(x) for x in (meta.get("covers") or [])]
    cid = str(row.get("contract_id") or "")
    cmd = str(row.get("cmd") or "")
    if t == "all":
        return True
    for p in paths:
        if p == t or gmatch(t, p, None) or t.startswith(p.rstrip("/") + "/"):
            return True
    if cid and (cid == t or t in cid or cid in t):
        return True
    if t in cmd:
        return True
    return False


def _verified_receipts(cfg: Cfg, ac: dict) -> tuple[list[dict], bool]:
    """(fresh exit-0 receipts with a matching input fingerprint, chain_ok).
    A broken chain voids every receipt — tampered evidence is no evidence."""
    rows = _rcp_rows(cfg)
    chain_ok = not _rcp_chain_errors(rows)
    if not chain_ok:
        return [], False
    fp = _git_fingerprint(cfg)
    ttl = ac["receipts_ttl_days"]
    out = []
    for raw, obj in rows:
        if not isinstance(obj, dict):
            continue
        if obj.get("exit_code") != 0 or not _receipt_fresh(obj, ttl):
            continue
        # T0-grade needs the input fingerprint; a missing/mismatched one caps T1.
        obj = dict(obj)
        obj["_input_match"] = bool(fp) and obj.get("input_sha256") == fp
        out.append(obj)
    return out, True


def _open_items_covering(cfg: Cfg, target: str) -> list[str]:
    """Open hypothesis/register rows naming the target → T3 signal."""
    hits = []
    if "hypotheses" not in cfg.paths:
        return hits
    try:
        p = cfg.path("hypotheses")
    except Exception:
        return hits
    if not p.exists():
        return hits
    t = (target or "").strip().lstrip("/")
    for line in read(p).splitlines():
        if not line.lstrip().startswith("|") or "open" not in line.lower():
            continue
        if t == "all" or (t and (t in line or Path(t).name in line)):
            hits.append(line.strip()[:120])
    return hits[:5]


# ---------------------------------------------------------------- derivation

def _domain_tier(cfg: Cfg, domain: str, target: str, receipts: list[dict],
                 ac: dict, notes: list[str], peff: dict | None = None) -> str:
    """Candidate tier for one domain profile; the caller takes the minimum.
    `peff` is _trust_pack_eff(cfg) — active packs' [trust]/[receipts]
    suggestions, computed once per trust/receipts-record call (F4)."""
    t = (target or "").strip().lstrip("/")
    trust = (peff or {}).get("trust") or {}
    rcpts = (peff or {}).get("receipts") or {}
    if domain == "software":
        # generic rule: a fresh exit-0 receipt with a verified input fingerprint → T0
        if any(r.get("_input_match") and _receipt_covers(r, target) for r in receipts):
            return "T0"
        if any(r.get("exit_code") == 0 and _receipt_covers(r, target) for r in receipts):
            return "T1"
        return "T2"
    if domain == "lean":
        build = [r for r in receipts
                 if (_LEAN_BUILD_RE.search(str(r.get("cmd", "")))
                     or _pack_cmd_hit(rcpts, "gate", r)
                     or _pack_cmd_hit(rcpts, "audit", r))
                 and _receipt_covers(r, target)]
        if _pack_flag(trust, "zero_sorry", True):
            dirty = _lean_dirty_tokens(cfg, t)
            if dirty:
                notes.append(f"lean: sorry/admit/native_decide in {', '.join(dirty[:5])} → cap T2")
                # an audit receipt claiming T0 over dirty files is an E335 inconsistency
                for r in receipts:
                    if r.get("derived_tier") == "T0" and _receipt_covers(r, target):
                        notes.append("E335 receipt claims T0 but lean scan is dirty")
                return "T2"
        if build and any(r.get("_input_match") for r in build):
            return "T0"
        if build:
            return "T1"
        return "T2"
    if domain == "empirical":
        state, detail = _prereg_status(cfg, t)
        notes.append(f"empirical: prereg {state} ({detail})")
        rep = [r for r in receipts
               if (_REPLICATE_RE.search(str(r.get("cmd", "")))
                   or _REPLICATE_RE.search(str(r.get("contract_id", "")))
                   or _pack_cmd_hit(rcpts, "replicate", r))
               and _receipt_covers(r, target)]
        rep_ok = any(r.get("_input_match") for r in rep)
        if _pack_flag(trust, "prereg_required", True) and state != "locked":
            return "T2"  # missing/mismatch/unlocked prereg → missing_control territory
        if rep_ok:
            return "T0"
        return "T1" if rep else "T2"
    if domain == "corpus":
        if _is_commentary(cfg, t, peff):
            notes.append("corpus: commentary can never reach T0 → cap T2")
            for r in receipts:
                if r.get("derived_tier") == "T0" and _receipt_covers(r, target):
                    notes.append("E335 receipt claims T0 on commentary text")
            return "T2"
        if not _pack_flag(trust, "edition_hash_required", True):
            # the active pack does not require edition-hash verification:
            # receipt evidence alone carries the tier
            if any(r.get("_input_match") and _receipt_covers(r, target) for r in receipts):
                return "T0"
            if any(r.get("exit_code") == 0 and _receipt_covers(r, target) for r in receipts):
                return "T1"
            return "T2"
        hashes = _corpus_manifest_hashes(cfg)
        verified = False
        for rel, hs in hashes.items():
            if t == "all" or rel == t or t in rel or rel in t:
                actual = _file_sha256(cfg, rel)
                if actual and actual in hs:
                    verified = True
        if verified and any(r.get("_input_match") and _receipt_covers(r, target) for r in receipts):
            return "T0"
        if verified:
            return "T1"
        return "T2"
    return "T2"


def trust_tier(cfg: Cfg, target: str) -> dict:
    """WP-4 wake hook: the derived tier for `target` as a plain dict.

    Always returns a dict — on a repo with no [admit] section the honest answer
    is the T2 default, because no receipt evidence exists to derive anything else.
    """
    target = (target or "all").strip() or "all"
    try:
        ac = _adm_cfg(cfg)
    except _AdmitConfigError:
        return {"target": target, "tier": "T2", "domains": ["software"],
                "basis": ["[admit] config invalid — default T2"], "admitted": []}
    if ac["tiers"] == "off":
        return {"target": target, "tier": "off", "domains": [],
                "basis": ["[admit] tiers=\"off\" — derivation disabled"], "admitted": []}
    notes: list[str] = []
    peff = _trust_pack_eff(cfg)
    receipts, chain_ok = _verified_receipts(cfg, ac)
    if not chain_ok and _rcp_rows(cfg):
        notes.append("RECEIPTS chain broken — receipt evidence void")
    domains = _detect_domains(cfg, target)
    admitted = _adm_active_covering(cfg, target)
    admitted_note = [{"id": r.get("id"), "kind": r.get("kind"),
                      "evidence_tier": r.get("evidence_tier")} for r in admitted]
    # T3 first: open register items or scaffold-shaped targets outrank everything.
    open_items = _open_items_covering(cfg, target)
    t = target.strip().lstrip("/")
    scaffold = "scaffold" in domains or (t and any(s in Path(t).parts for s in _SCAFFOLD_SEGMENTS))
    if open_items or scaffold:
        tier = "T3"
        basis = [f"open item(s): {open_items[0]}" if open_items else "scaffold/template path"]
    else:
        # T1 floors: verified-fresh manual coverage, or an ADMITTED row at T1.
        t1 = False
        cm = globals().get("cover_match")
        for f, covers, verified in manual_docs(cfg):
            if verified and not stale_files(cfg, covers, verified) and \
                    (cm(cfg, t, covers) if cm is not None else
                     any(c == t or gmatch(t, c, cfg)
                         or t.startswith(c.rstrip("/") + "/") for c in covers)):
                t1 = True
                notes.append(f"manual coverage verified: {cfg.rel(f)}")
                break
        adm_t1 = any(str(r.get("evidence_tier")) == "T1" for r in admitted)
        if adm_t1:
            t1 = True
            notes.append("ADMITTED row at evidence_tier T1")
        candidates = {d: _domain_tier(cfg, d, target, receipts, ac, notes, peff)
                      for d in domains}
        # most conservative domain wins
        tier = min(candidates.values(), key=lambda x: _TIER_RANK.get(x, 1))
        if t1 and _TIER_RANK[tier] < _TIER_RANK["T1"]:
            tier = "T1"
        basis = [f"{d}→{c}" for d, c in sorted(candidates.items())]
        if not receipts:
            basis.append("no fresh verified receipts")
        elif not any(r.get("_input_match") for r in receipts):
            basis.append("receipts lack a matching input fingerprint (non-git or dirty tree)")
    return {"target": target, "tier": tier, "domains": domains, "basis": basis,
            "notes": notes, "admitted": admitted_note,
            "open_items": open_items}


def _trust_text(res: dict) -> str:
    line = f"{res['target']}  tier={res['tier']}"
    if res.get("admitted"):
        line += "  admitted=" + ",".join(f"{a['kind']}:{a['id']}" for a in res["admitted"])
    return line


def cmd_trust(args) -> None:
    cfg = find_cfg()
    if not _rcp_on(cfg):
        die("trust: no enabled [admit] section in genome.toml", ERR)
    try:
        res = trust_tier(cfg, args.target)
    except _AdmitConfigError as e:
        die(f"trust: {e}", ERR)
    print(_trust_text(res))
    for n in res.get("notes", []):
        print(f"  note: {n}")
    for b in res.get("basis", []):
        print(f"  basis: {b}")
    for it in res.get("open_items", []):
        print(f"  open: {it}")


# ---------------------------------------------------------------- receipts CLI

def _rcp_stdin_bytes() -> bytes:
    return sys.stdin.buffer.read() if not sys.stdin.isatty() else b""


def cmd_receipts(args) -> None:
    cfg = find_cfg()
    if not _rcp_on(cfg):
        die("receipts: no enabled [admit] section in genome.toml", ERR)
    try:
        ac = _adm_cfg(cfg)
    except _AdmitConfigError as e:
        die(f"receipts: {e}", ERR)
    sub = getattr(args, "receipts_cmd", "")
    if sub == "record":
        _cmd_receipts_record(cfg, args, ac)
    elif sub == "list":
        _cmd_receipts_list(cfg, args)
    elif sub == "verify":
        _cmd_receipts_verify(cfg, args)
    else:
        die(f"receipts: unknown subcommand `{sub}`", ERR)


def _cmd_receipts_record(cfg: Cfg, args, ac: dict) -> None:
    """Append one receipt. The cmd is NEVER executed — `shell=False` is not even
    reachable: we hash the captured stdout file and fingerprint the tree."""
    cmd = str(getattr(args, "cmd", "") or "").strip()
    if not cmd:
        die("receipts record: --cmd is required", ERR)
    exit_code = int(getattr(args, "exit_code", 0))
    # stdout hash: --stdout-file PATH, `-` for stdin, absent → null.
    stdout_sha = None
    sf = getattr(args, "stdout_file", None)
    if sf == "-":
        stdout_sha = _adm_sha(_rcp_stdin_bytes().decode("utf-8", "replace"))
    elif sf:
        p = Path(sf)
        if not p.is_file():
            die(f"receipts record: --stdout-file `{sf}` not found", ERR)
        stdout_sha = _adm_sha(p.read_bytes().decode("utf-8", "replace"))
    # input fingerprint: --input-sha AUTO|<sha>|absent → compute; non-git → null.
    ish = getattr(args, "input_sha", None)
    if ish and ish != "AUTO":
        input_sha = ish
    else:
        input_sha = _git_fingerprint(cfg)  # None outside git → caps at T1
    contract_id = str(getattr(args, "contract_id", "") or "") or cmd.split()[0]
    domain = ",".join(_detect_domains(cfg, contract_id if "/" in contract_id or "." in contract_id else ""))
    # derived_tier by domain rules only — there is no --tier flag to trust.
    notes: list[str] = []
    t = contract_id.strip().lstrip("/")
    eval_target = t if ("/" in t or "." in t) else "all"
    fake = {"exit_code": exit_code, "stdout_sha256": stdout_sha,
            "input_sha256": input_sha, "cmd": cmd, "contract_id": contract_id,
            "meta": {}, "derived_tier": None,
            # only an auto-computed fingerprint is known to match the tree;
            # a caller-supplied --input-sha is stored but never self-certifies T0
            "_input_match": input_sha is not None and (not ish or ish == "AUTO")}
    receipts = [fake] if exit_code == 0 else []
    doms = _detect_domains(cfg, eval_target)
    peff = _trust_pack_eff(cfg)
    candidates = {d: _domain_tier(cfg, d, eval_target, receipts, ac, notes, peff)
                  for d in doms}
    tier = min(candidates.values(), key=lambda x: _TIER_RANK.get(x, 1)) if candidates else "T2"
    if exit_code != 0:
        tier = "T2"
    if stdout_sha is None or input_sha is None:
        if _TIER_RANK.get(tier, 1) > _TIER_RANK["T1"]:
            tier = "T1"
    if _is_commentary(cfg, t, peff):
        if _TIER_RANK.get(tier, 1) > _TIER_RANK["T2"]:
            tier = "T2"
        notes.append("E335: commentary text can never be T0")
    meta = {"tier_note": "; ".join(notes)} if notes else {}
    row = _rcp_append(cfg, {
        "contract_id": contract_id, "cmd": cmd, "exit_code": exit_code,
        "stdout_sha256": stdout_sha, "input_sha256": input_sha,
        "derived_tier": tier, "domain": domain, "meta": meta,
    })
    if getattr(args, "json", False):
        jprint({"ok": True, "receipt": row})
    else:
        print(f"receipt {row['receipt_id']}  tier={tier}  exit={exit_code}  {cmd[:60]}")


def _cmd_receipts_list(cfg: Cfg, args) -> None:
    rows = [(r, o) for r, o in _rcp_rows(cfg) if isinstance(o, dict)]
    if getattr(args, "json", False):
        jprint({"rows": [o for _, o in rows], "count": len(rows)})
        return
    if not rows:
        print("no receipts")
        return
    for _, o in rows[-50:]:
        print(f"{o.get('receipt_id','?'):<22} {o.get('ts','?'):<20} exit={o.get('exit_code')} "
              f"tier={o.get('derived_tier','?'):<3} {str(o.get('cmd',''))[:60]}")


def _cmd_receipts_verify(cfg: Cfg, args) -> None:
    ver = _rcp_verify(cfg)
    e335 = []
    peff = _trust_pack_eff(cfg)
    for raw, obj in _rcp_rows(cfg):
        if isinstance(obj, dict) and obj.get("derived_tier") == "T0" \
                and _is_commentary(cfg, str(obj.get("contract_id", "")), peff):
            e335.append(obj.get("receipt_id"))
    if getattr(args, "json", False):
        jprint({"ok": ver["ok"], "rows": ver["rows"], "errors": ver["errors"],
                "e335_receipts": e335})
    else:
        print(f"receipts chain: {'ok' if ver['ok'] else 'BROKEN'} ({ver['rows']} rows)")
        for e in ver["errors"][:_MAX_FINDINGS]:
            print(f"  {e}")
        for rid in e335:
            print(f"  E335 {rid}: T0 receipt on commentary text")
    if not ver["ok"] or e335:
        sys.exit(1)


# self-registration (same namespace as 18k — _adm_* helpers are shared)
V2_HANDLERS["trust"] = cmd_trust
V2_HANDLERS["receipts"] = cmd_receipts
