# ---------------------------------------------------------------- admit: [admit] ADMITTED ledger (SA4 §3.4, WP-3)
#
# `docs/kb/ADMITTED.jsonl` is the append-only, hash-chained ledger of every
# admitted exception the repo carries. It replaces the v1 escape hatches
# (`ops.bulk_allow`, `core.pointer_ignore`, `ops.agent_residue_exempt`,
# `core.transients_mode`) with expiring, owned, evidenced rows — and it is the
# overlay `genome trust` reads (ADMITTED annotates a tier, never raises it).
#
# Chain discipline is the learn-ledger's (`18h_learn.py` LEDGER.jsonl): `hash`
# covers the canonical row without the hash field; `prev_hash` is sha256 of the
# previous RAW line (genesis 64 zeros), so deleting, reordering or editing a
# line breaks the chain. Rows are NEVER rewritten: `admit resolve` appends a
# `kind="resolution"` row naming the admission it closes, and expiry is a
# finding (E330), not a mutation.
#
# Vocabulary note (WP-3 brief vs SA4 §3.4 reconciled): `kind` accepts the spec
# set {exception, trust, debt, structure, contract-approval} plus the brief's
# admission kinds {bulk, pointer, residue, transient, unproved, axiom,
# missing_control, unattributed} and the internal `resolution` marker;
# `status` accepts {active, open, resolved} with `open` an input alias of
# `active`. Anything outside those sets is E332.

_ADM_KINDS = frozenset((
    "exception", "trust", "debt", "structure", "contract-approval",
    "bulk", "pointer", "residue", "transient", "unproved", "axiom",
    "missing_control", "unattributed", "resolution",
))
_ADM_ADD_DENY_KINDS = frozenset(("contract-approval", "resolution"))
_ADM_STATUSES = frozenset(("active", "open", "resolved"))
_ADM_TIERS = frozenset(("T0", "T1", "T2", "T3"))
_ADM_DEFAULTS = {
    "enabled": True, "ledger": "docs/kb/ADMITTED.jsonl",
    "receipts": "docs/kb/RECEIPTS.jsonl", "default_ttl_days": 90,
    "active_warn": 10, "expiry_warn_days": 14, "receipts_ttl_days": 7,
    "tiers": "receipt",
}
_ADM_INT_KEYS = ("default_ttl_days", "active_warn", "expiry_warn_days", "receipts_ttl_days")
_ADM_MAX_FINDINGS = 20


class _AdmitConfigError(Exception):
    pass


def _adm_cfg(cfg: Cfg) -> dict:
    """Validated `[admit]` table; raises _AdmitConfigError on a bad value."""
    raw = cfg.sec.get("admit") or {}
    if not isinstance(raw, dict):
        raise _AdmitConfigError("[admit] must be a TOML table")
    unknown = sorted(set(raw) - set(_ADM_DEFAULTS))
    if unknown:
        raise _AdmitConfigError(f"[admit] unknown key(s): {', '.join(unknown)}")
    out = dict(_ADM_DEFAULTS)
    out.update(raw)
    if not isinstance(out["enabled"], bool):
        raise _AdmitConfigError("[admit] enabled must be true or false")
    for k in ("ledger", "receipts"):
        v = out[k]
        if not isinstance(v, str) or not v.strip() or v.startswith("/") or ".." in v.split("/"):
            raise _AdmitConfigError(f"[admit] {k} must be a repo-relative path (no absolute, no ..)")
        out[k] = v.strip()
    for k in _ADM_INT_KEYS:
        v = out[k]
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise _AdmitConfigError(f"[admit] {k} must be a non-negative integer")
    if out["tiers"] not in ("receipt", "off"):
        raise _AdmitConfigError('[admit] tiers must be "receipt" or "off"')
    return out


def _adm_on(cfg: Cfg) -> bool:
    return "admit" in cfg.modules and _adm_cfg(cfg)["enabled"]


def _adm_path(cfg: Cfg, key: str = "ledger") -> Path:
    return cfg.root / _adm_cfg(cfg)[key]


def _adm_canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _adm_sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _adm_rows(cfg: Cfg) -> list[tuple[str, object]]:
    """[(raw_line, parsed_or_None)] — corrupt lines keep raw text for the verifier."""
    p = _adm_path(cfg)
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


def _adm_append(cfg: Cfg, fields: dict) -> dict:
    p = _adm_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = _adm_rows(cfg)
    seq = 1
    prev = "0" * 64
    for raw, obj in rows:
        if isinstance(obj, dict) and isinstance(obj.get("seq"), int):
            seq = max(seq, obj["seq"] + 1)
        prev = _adm_sha(raw)
    clean = {k: v for k, v in fields.items() if k not in ("seq", "ts", "id", "prev_hash", "hash")}
    row = {"id": f"ADM-{today().replace('-', '')}-{seq:04d}", "seq": seq,
           "ts": now(), **clean, "prev_hash": prev}
    row["hash"] = _adm_sha(_adm_canon(row))
    line = _adm_canon(row)
    with open(p, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return row


_ADM_REQUIRED = ("kind", "path_or_claim", "reason", "owner", "created",
                 "expires", "evidence_tier", "status")


def _adm_row_errors(obj, idx: int) -> list[str]:
    """Schema/vocab findings for one parsed row (E332-class), no chain context."""
    if not isinstance(obj, dict):
        return [f"line {idx}: not a JSON object"]
    errs = []
    for k in _ADM_REQUIRED + ("seq", "ts", "prev_hash", "hash"):
        if k not in obj:
            errs.append(f"line {idx}: missing required key `{k}`")
    if errs:
        return errs
    if obj["kind"] not in _ADM_KINDS:
        errs.append(f"line {idx}: kind `{obj['kind']}` not in vocab")
    if obj["status"] not in _ADM_STATUSES:
        errs.append(f"line {idx}: status `{obj['status']}` not in vocab")
    if obj["evidence_tier"] not in _ADM_TIERS:
        errs.append(f"line {idx}: evidence_tier `{obj['evidence_tier']}` not in vocab")
    for k in ("created", "expires"):
        try:
            dt.date.fromisoformat(str(obj[k]))
        except ValueError:
            errs.append(f"line {idx}: {k} `{obj[k]}` is not YYYY-MM-DD")
    # `expires` must be strictly after `created` — except `resolution` rows,
    # which are terminal records that may outlive the admission they close.
    if obj["kind"] != "resolution":
        try:
            if dt.date.fromisoformat(str(obj["expires"])) <= dt.date.fromisoformat(str(obj["created"])):
                errs.append(f"line {idx}: expires `{obj['expires']}` is not after created `{obj['created']}`")
        except ValueError:
            pass
    return errs


def _adm_chain_errors(rows: list[tuple[str, object]]) -> list[str]:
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


def _adm_verify(cfg: Cfg) -> dict:
    rows = _adm_rows(cfg)
    errors = _adm_chain_errors(rows)
    for i, (raw, obj) in enumerate(rows):
        for e in _adm_row_errors(obj, i + 1):
            errors.append(e)
    return {"ok": not errors, "rows": len(rows), "errors": errors}


def _adm_effective(rows: list[tuple[str, object]]) -> tuple[list[dict], set[str], set[str]]:
    """(admissions, resolved_ids, expired_ids) — resolution is a row, never a rewrite.

    A `kind="resolution"` row carries `resolves: <id>`; the admission it names is
    closed. `open` status reads as `active`. Expired = active and expires < today.
    """
    admissions, resolved = [], set()
    for raw, obj in rows:
        if not isinstance(obj, dict):
            continue
        if obj.get("kind") == "resolution" and obj.get("resolves"):
            resolved.add(str(obj["resolves"]))
            continue
        admissions.append(obj)
    t = dt.date.today()
    expired = set()
    for obj in admissions:
        if str(obj.get("status")) not in ("active", "open") or str(obj.get("id")) in resolved:
            continue
        try:
            if dt.date.fromisoformat(str(obj.get("expires"))) < t:
                expired.add(str(obj.get("id")))
        except (ValueError, TypeError):
            pass
    return admissions, resolved, expired


def _adm_covers(row: dict, target: str) -> bool:
    """Does an admission's path_or_claim cover `target`? Exact, glob, or :: claim."""
    poc = str(row.get("path_or_claim", ""))
    if not poc or not target or target == "all":
        return target == "all" or poc == target
    t = target.strip().lstrip("/")
    p = poc.strip().lstrip("/")
    if p == t or p == "*" or p.endswith("/**") and t.startswith(p[:-3]):
        return True
    if "::" in p and t == p.split("::", 1)[0]:
        return True
    if any(c in p for c in "*?["):
        return gmatch(t, p, None)
    return False


def _adm_active_covering(cfg: Cfg, target: str) -> list[dict]:
    admissions, resolved, _ = _adm_effective(_adm_rows(cfg))
    return [r for r in admissions
            if str(r.get("status")) in ("active", "open")
            and r.get("id") not in resolved and _adm_covers(r, target)]


def _adm_suffix_note(cfg: Cfg) -> None:
    """One-line stderr note when the ledger lands under an [ops] dir_suffixes
    dir that does not allow `.jsonl` — the E306 the write is about to cause
    (the pioneer-qf pilot surprise). Stderr keeps `--json` stdout pure."""
    try:
        suf = cfg.get("ops", "dir_suffixes", {})
        if not isinstance(suf, dict):
            return
        ledger = _adm_cfg(cfg)["ledger"]
        key = max((d for d in suf
                   if ledger.startswith(str(d).rstrip("/") + "/")),
                  key=len, default=None)
        if key is None:
            return
        allowed = suf[key]
        if allowed == "*" or (isinstance(allowed, list)
                              and ".jsonl" in [str(x) for x in allowed]):
            return
        print(f"genome: note: {ledger} is .jsonl but [ops] dir_suffixes "
              f"`{key}` does not allow it — add \".jsonl\" to that list or "
              "the next lint fires E306", file=sys.stderr)
    except Exception:
        pass


# ---------------------------------------------------------------- CLI

def _adm_load_input(args) -> dict:
    if getattr(args, "file", None):
        src = sys.stdin.read() if args.file == "-" else read(Path(args.file))
        if not src.strip():
            die("E333 admit add: empty input", ERR)
        try:
            obj = json.loads(src)
        except json.JSONDecodeError as e:
            die(f"E333 admit add: input is not JSON ({e})", ERR)
    else:
        obj = {k: getattr(args, k, None) for k in
               ("kind", "path_or_claim", "reason", "owner", "expires", "evidence_tier")}
    if not isinstance(obj, dict):
        die("E333 admit add: input must be a JSON object", ERR)
    return obj


def _adm_validate_add(obj: dict, cfg: Cfg) -> dict:
    kind = str(obj.get("kind") or "").strip()
    poc = str(obj.get("path_or_claim") or "").strip()
    reason = str(obj.get("reason") or "").strip()
    owner = str(obj.get("owner") or "").strip()
    tier = str(obj.get("evidence_tier") or "T2").strip()
    if not kind or kind not in _ADM_KINDS or kind in _ADM_ADD_DENY_KINDS:
        die(f"E333 admit add: --kind must be one of {sorted(_ADM_KINDS - _ADM_ADD_DENY_KINDS)}", ERR)
    if not poc:
        die("E333 admit add: --path-or-claim is required", ERR)
    if not reason:
        die("E333 admit add: --reason is required", ERR)
    if not owner:
        die("E333 admit add: --owner is required", ERR)
    if tier not in _ADM_TIERS:
        die(f"E333 admit add: --evidence-tier must be one of {sorted(_ADM_TIERS)}", ERR)
    ac = _adm_cfg(cfg)
    ttl = ac["default_ttl_days"]
    if ttl <= 0:
        die("E333 admit add: [admit] default_ttl_days must be > 0 to derive an expiry", ERR)
    created = today()
    exp = str(obj.get("expires") or "").strip()
    if not exp:
        exp = (dt.date.today() + dt.timedelta(days=ttl)).isoformat()
    try:
        expd = dt.date.fromisoformat(exp)
    except ValueError:
        die(f"E333 admit add: --expires `{exp}` is not YYYY-MM-DD", ERR)
    if expd <= dt.date.fromisoformat(created):
        die(f"E333 admit add: --expires `{exp}` must be after created `{created}`", ERR)
    return {"kind": kind, "path_or_claim": poc, "reason": reason, "owner": owner,
            "created": created, "expires": exp, "evidence_tier": tier, "status": "active"}


def cmd_admit(args) -> None:
    cfg = find_cfg()
    if not _adm_on(cfg):
        die("admit: no enabled [admit] section in genome.toml", ERR)
    sub = getattr(args, "admit_cmd", "")
    try:
        ac = _adm_cfg(cfg)
    except _AdmitConfigError as e:
        die(f"admit: {e}", ERR)
    if sub == "add":
        row = _adm_validate_add(_adm_load_input(args), cfg)
        written = _adm_append(cfg, row)
        _adm_suffix_note(cfg)
        if getattr(args, "json", False):
            jprint({"ok": True, "row": written})
        else:
            print(f"admitted {written['id']}  {written['kind']}  {written['path_or_claim']}  "
                  f"expires {written['expires']}  owner {written['owner']}")
    elif sub == "list":
        _cmd_admit_list(cfg, args)
    elif sub == "resolve":
        _cmd_admit_resolve(cfg, args)
    elif sub == "migrate-v1":
        _cmd_admit_migrate(cfg, args, ac)
    else:
        die(f"admit: unknown subcommand `{sub}`", ERR)


def _cmd_admit_list(cfg: Cfg, args) -> None:
    admissions, resolved, expired = _adm_effective(_adm_rows(cfg))
    want = getattr(args, "status", "active") or "active"
    kind = getattr(args, "kind", None)
    rows = []
    for r in admissions:
        rid = str(r.get("id", ""))
        is_res = rid in resolved
        is_exp = rid in expired
        status = "resolved" if is_res else ("expired" if is_exp else "active")
        if want != "all" and status != want:
            continue
        if kind and str(r.get("kind")) != kind:
            continue
        rows.append({**r, "effective_status": status})
    ver = _adm_verify(cfg) if getattr(args, "verify", False) else None
    if getattr(args, "json", False):
        jprint({"rows": rows, "count": len(rows),
                **({"verify": ver} if ver else {})})
        return
    if ver is not None:
        print(f"chain: {'ok' if ver['ok'] else 'BROKEN'} ({ver['rows']} rows)")
        for e in ver["errors"][:_ADM_MAX_FINDINGS]:
            print(f"  {e}")
    if not rows:
        print("no admissions")
        return
    for r in rows:
        print(f"{r.get('id','?'):<24} {r.get('effective_status','?'):<9} {r.get('kind','?'):<22} "
              f"{r.get('path_or_claim','')}  exp {r.get('expires','')}  owner {r.get('owner','')}")


def _cmd_admit_resolve(cfg: Cfg, args) -> None:
    rid = str(getattr(args, "id", "") or "").strip()
    reason = str(getattr(args, "reason", "") or "").strip()
    if not rid or not reason:
        die("admit resolve: <id> and --reason are required", ERR)
    admissions, resolved, _ = _adm_effective(_adm_rows(cfg))
    target = next((r for r in admissions if str(r.get("id")) == rid), None)
    if target is None:
        die(f"admit resolve: no admission `{rid}`", ERR)
    if str(target.get("id")) in resolved:
        die(f"admit resolve: `{rid}` is already resolved", ERR)
    row = _adm_append(cfg, {
        "kind": "resolution", "resolves": rid,
        "path_or_claim": target.get("path_or_claim", ""),
        "reason": f"resolve: {reason}", "owner": target.get("owner", ""),
        "created": today(), "expires": target.get("expires", today()),
        "evidence_tier": target.get("evidence_tier", "T2"), "status": "resolved",
    })
    _adm_suffix_note(cfg)
    if getattr(args, "json", False):
        jprint({"ok": True, "resolved": rid, "row": row})
    else:
        print(f"resolved {rid} via {row['id']}")


# ---------------------------------------------------------------- migrate-v1
#
# Non-destructive import of the v1 escape hatches into draft ADMITTED rows.
# The v1 keys are NEVER deleted or rewritten — `--apply` only appends rows, and
# the default is a dry-run print. Each source key maps to one admission kind:
#   ops.bulk_allow            -> bulk
#   core.pointer_ignore       -> pointer
#   ops.agent_residue_exempt  -> residue
#   core.transients_mode      -> transient (one row for the mode itself)
# A `# genome: admit <path>` comment in a tracked file becomes an `exception`
# draft. Entries may be TOML lists or whitespace-separated strings.

_ADM_V1_MAP = (
    ("ops", "bulk_allow", "bulk"),
    ("core", "pointer_ignore", "pointer"),
    ("ops", "agent_residue_exempt", "residue"),
)
_ADM_V1_COMMENT = re.compile(r"genome\s*:\s*admit\s+(.+)$")


def _adm_v1_entries(cfg: Cfg) -> list[dict]:
    drafts = []
    for sec, key, kind in _ADM_V1_MAP:
        raw = cfg.get(sec, key, [])
        vals = raw if isinstance(raw, list) else str(raw).split()
        for v in vals:
            v = str(v).strip().strip('"').strip("'")
            if v:
                drafts.append({"kind": kind, "path_or_claim": v,
                               "reason": f"migrated from [{sec}] {key}",
                               "source": f"[{sec}] {key}"})
    mode = cfg.get("core", "transients_mode", "")
    if mode:
        drafts.append({"kind": "transient", "path_or_claim": "[core] transients_mode",
                       "reason": f"migrated from [core] transients_mode = {mode}",
                       "source": "[core] transients_mode"})
    for rel in tracked(cfg):
        if not rel.endswith((".md", ".py", ".toml", ".txt", ".sh")):
            continue
        for line in read(cfg.root / rel).splitlines():
            m = _ADM_V1_COMMENT.search(line)
            if m:
                drafts.append({"kind": "exception", "path_or_claim": m.group(1).strip(),
                               "reason": f"migrated from `# genome: admit` comment in {rel}",
                               "source": f"{rel} comment"})
    # de-duplicate identical (kind, path_or_claim) drafts
    seen, out = set(), []
    for d in drafts:
        k = (d["kind"], d["path_or_claim"])
        if k not in seen:
            seen.add(k)
            out.append(d)
    return out


def _cmd_admit_migrate(cfg: Cfg, args, ac: dict) -> None:
    drafts = _adm_v1_entries(cfg)
    ttl = ac["default_ttl_days"]
    if ttl <= 0:
        die("admit migrate-v1: [admit] default_ttl_days must be > 0 to set expires", ERR)
    exp = (dt.date.today() + dt.timedelta(days=ttl)).isoformat()
    rows = [{**d, "owner": "v1-migrate", "created": today(), "expires": exp,
             "evidence_tier": "T2", "status": "active"} for d in drafts]
    if getattr(args, "apply", False):
        written = [_adm_append(cfg, r) for r in rows]
        if written:
            _adm_suffix_note(cfg)
        if getattr(args, "json", False):
            jprint({"ok": True, "appended": len(written), "rows": written})
        else:
            print(f"migrated {len(written)} v1 escape-hatch entr{'y' if len(written) == 1 else 'ies'} "
                  f"into {cfg.rel(_adm_path(cfg))} (v1 keys untouched)")
        return
    if getattr(args, "json", False):
        jprint({"dry_run": True, "count": len(rows), "rows": rows})
    else:
        if not rows:
            print("no v1 escape hatches found — nothing to migrate")
            return
        print(f"{len(rows)} draft admission(s) (dry run — pass --apply to append):")
        for r in rows:
            print(f"  {r['kind']:<10} {r['path_or_claim']:<50} {r['reason']}  exp {r['expires']}")


# ---------------------------------------------------------------- lint + close hook

def _lint_admit(cfg: Cfg) -> list[str]:
    if not _adm_on(cfg):
        return []
    try:
        ac = _adm_cfg(cfg)
    except _AdmitConfigError as e:
        return [f"E332 [admit] config invalid: {e}"]
    out = []
    ver = _adm_verify(cfg)
    for e in ver["errors"][:_ADM_MAX_FINDINGS]:
        code = "E331" if "chain break" in e or "edited" in e or "not a JSON" in e else "E332"
        out.append(f"{code} {cfg.rel(_adm_path(cfg))}: {e}")
    admissions, resolved, expired = _adm_effective(_adm_rows(cfg))
    # contract-approval rows are contract audit records (a ten-year horizon,
    # WP-2 §3.4), not debt awaiting expiry; resolution rows are closers, never
    # admissions. Neither may raise E330/W331 (or count toward W330).
    live = [r for r in admissions
            if str(r.get("status")) in ("active", "open") and r.get("id") not in resolved
            and str(r.get("kind")) not in ("contract-approval", "resolution")]
    t = dt.date.today()
    n_expired = 0
    for r in live:
        rid = str(r.get("id", ""))
        try:
            expd = dt.date.fromisoformat(str(r.get("expires")))
        except (ValueError, TypeError):
            continue
        if rid in expired:
            n_expired += 1
            if n_expired <= _ADM_MAX_FINDINGS:
                out.append(f"E330 {cfg.rel(_adm_path(cfg))}: {rid} expired {r.get('expires')} "
                           f"({r.get('path_or_claim')}) — resolve it or re-admit")
        elif (expd - t).days <= ac["expiry_warn_days"]:
            out.append(f"W331 {cfg.rel(_adm_path(cfg))}: {rid} expires {r.get('expires')} "
                       f"({(expd - t).days}d) — {r.get('path_or_claim')}")
    if ac["active_warn"] > 0 and len(live) > ac["active_warn"]:
        out.append(f"W330 {cfg.rel(_adm_path(cfg))}: {len(live)} active admissions > "
                   f"[admit] active_warn={ac['active_warn']}")
    out += _lint_receipts(cfg, ac)
    return out


def _lint_receipts(cfg: Cfg, ac: dict) -> list[str]:
    """RECEIPTS.jsonl chain (E334) + staleness advisory (W332). Lives under the
    [admit] check because the section owns the receipts path."""
    p = cfg.root / ac["receipts"]
    if not p.is_file():
        return []
    rows = []
    for line in read(p).splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            rows.append((s, json.loads(s)))
        except json.JSONDecodeError:
            rows.append((s, None))
    out = []
    errs = 0
    for i, (raw, obj) in enumerate(rows):
        if not isinstance(obj, dict):
            out.append(f"E334 {cfg.rel(p)}: line {i + 1}: not a JSON object")
            errs += 1
            continue
        expect = "0" * 64 if i == 0 else _adm_sha(rows[i - 1][0])
        bad = obj.get("prev_hash") != expect
        body = {k: v for k, v in obj.items() if k != "hash"}
        bad = bad or obj.get("hash") != _adm_sha(_adm_canon(body))
        if bad:
            out.append(f"E334 {cfg.rel(p)}: line {i + 1}: hash-chain break")
            errs += 1
    if errs > _ADM_MAX_FINDINGS:
        out = out[:_ADM_MAX_FINDINGS] + [f"E334 {cfg.rel(p)}: … and {errs - _ADM_MAX_FINDINGS} more"]
    # W332: no fresh receipt at all while the ledger is in use.
    ttl = ac["receipts_ttl_days"]
    fresh = False
    for raw, obj in rows:
        if not isinstance(obj, dict):
            continue
        try:
            ts = dt.datetime.fromisoformat(str(obj.get("ts", "")).replace(" ", "T"))
            if (dt.datetime.now() - ts).days <= ttl:
                fresh = True
                break
        except ValueError:
            continue
    if rows and not fresh:
        out.append(f"W332 {cfg.rel(p)}: no receipt within receipts_ttl_days={ttl} — "
                   f"the enabled gate has no fresh evidence")
    return out


def admit_close_summary(cfg: Cfg):
    """One-line close summary for `genome close`: open/expired counts + chain state.

    Returns None when `[admit]` is absent or disabled — close stays byte-identical
    on v1 repos. Never raises: a broken chain is reported, not fatal here (lint
    owns the E331).
    """
    if "admit" not in cfg.modules:
        return None
    try:
        ac = _adm_cfg(cfg)
    except _AdmitConfigError:
        return "ADMITTED config invalid"
    if not ac["enabled"]:
        return None
    try:
        rows = _adm_rows(cfg)
        admissions, resolved, expired = _adm_effective(rows)
        live = [r for r in admissions
                if str(r.get("status")) in ("active", "open") and r.get("id") not in resolved]
        chain = "ok" if _adm_verify(cfg)["ok"] else "BROKEN"
        return (f"ADMITTED: {len(live)} open, {len(expired)} expired, "
                f"chain {chain} ({len(rows)} rows)")
    except Exception as e:  # close must never die on the ledger
        return f"ADMITTED: unreadable ({e})"


# self-registration (build concatenates src/ in name order; dicts live in 01_constants)
CHECKS["admit"] = _lint_admit
V2_HANDLERS["admit"] = cmd_admit
