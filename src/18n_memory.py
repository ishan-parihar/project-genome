# ---------------------------------------------------------------- memory: [memory] adapter (SA4 §3.8, ADR-007, WP-4)
#
# Option C+B-lite: the bank-identity contract plus a bounded, fail-open
# `memory-wire grounding` probe plus a pointer-only close block. Genome never
# imports the wire's stack, never reads its DB, and memory output is ALWAYS
# labeled unverified and printed AFTER repo truth — memory can never outrank
# or masquerade as repo state.
#
# `memory_wake_block`/`memory_close_block` are the frozen cross-module hooks
# (SA4 §9): 11_wake.py and 12_close.py consume them via globals().get, so an
# absent [memory] section (or this module missing from a build) degrades to
# silence, never an error.

_MEMORY_DEFAULTS = {"enabled": False, "bank": "", "wake_budget_bytes": 4096,
                    "timeout_seconds": 5, "close_emit": True, "binary": ""}
_BANK_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def _memory_values(cfg: Cfg) -> tuple[dict, list[str]]:
    """([memory] normalized, problems) — never dies.

    `genome memory *` commands want the strict form (`_memory_cfg`, which dies
    on a malformed table like every other _cfg() in the kernel); `wake`, `close`
    and `lint` must never hard-fail on a bad opt-in section, so they share this
    soft parse: declared values are sanitized to their defaults and each defect
    comes back as a prose problem the caller decides how to surface.
    """
    raw = cfg.sec.get("memory", {})
    out = dict(_MEMORY_DEFAULTS)
    problems: list[str] = []
    if not isinstance(raw, dict):
        return out, ["[memory] must be a TOML table"]
    for k in _MEMORY_DEFAULTS:
        if k in raw:
            out[k] = raw[k]
    # unknown keys are E017's finding (02_config), not ours — do not double-report
    en = out["enabled"]
    if not isinstance(en, bool):
        problems.append("[memory] enabled must be true or false")
        out["enabled"] = False
    bank = out["bank"]
    if not isinstance(bank, str):
        problems.append("[memory] bank must be a string")
        out["bank"] = ""
    else:
        bank = bank.strip()
        out["bank"] = bank
        if bank and not _BANK_RE.fullmatch(bank):
            problems.append(f"[memory] bank {bank!r} must match [a-z0-9][a-z0-9-]{{0,63}}")
    for k, lo, hi in (("wake_budget_bytes", 512, 16384), ("timeout_seconds", 1, 30)):
        v = out[k]
        if not isinstance(v, int) or isinstance(v, bool):
            problems.append(f"[memory] {k} must be an integer")
            out[k] = _MEMORY_DEFAULTS[k]
        else:
            out[k] = max(lo, min(hi, v))
    if not isinstance(out["close_emit"], bool):
        problems.append("[memory] close_emit must be true or false")
        out["close_emit"] = True
    if not isinstance(out["binary"], str):
        problems.append("[memory] binary must be a string")
        out["binary"] = ""
    return out, problems


def _memory_cfg(cfg: Cfg) -> dict:
    """The strict form for `genome memory *` — a malformed table dies like
    `_skills_cfg` does, because a command asked for the section on purpose."""
    m, problems = _memory_values(cfg)
    if problems:
        die("; ".join(problems), ERR)
    return m


def _memory_bank(cfg: Cfg, m: dict) -> str:
    """Option C contract: `[memory] bank` wins; empty means `repo_id(cfg)` —
    the same deterministic ladder memory-wire's BANK_IDENTITY uses, so the ids
    converge by construction."""
    return m["bank"] or repo_id(cfg)


def _memory_binary(cfg: Cfg, m: dict) -> tuple[str | None, str | None]:
    """(binary, breadcrumb). Ladder: explicit `[memory] binary` (must exist) →
    `MEMORY_WIRE_BIN` env (must exist) → `memory-wire` on PATH. An explicit path
    that does not exist is a config defect worth a stderr breadcrumb, never a
    crash."""
    explicit = m["binary"].strip()
    if explicit:
        p = Path(explicit).expanduser()
        if p.exists():
            return str(p), None
        return None, f"[memory] binary {explicit!r} does not exist — probe disabled"
    env = os.environ.get("MEMORY_WIRE_BIN")
    if env:
        p = Path(env).expanduser()
        if p.exists():
            return str(p), None
        return None, f"MEMORY_WIRE_BIN={env!r} does not exist — probe disabled"
    w = shutil.which("memory-wire")
    return (w, None) if w else (None, None)


def _memory_probe(cfg: Cfg, m: dict) -> str | None:
    """Bounded `memory-wire grounding` stdout, or None on ANY failure.

    The frozen subprocess contract (SA4 §3.8): argv array, shell=False,
    cwd=repo root, capture, timeout — never shell=True. rc!=0, timeout, OSError
    and empty stdout all degrade to None: the section is omitted, not faked.
    Output is cut to `wake_budget_bytes` and printed verbatim — genome does not
    parse or rank it.
    """
    binary, _crumb = _memory_binary(cfg, m)
    if binary is None:
        return None
    bank = _memory_bank(cfg, m)
    budget = int(m["wake_budget_bytes"])
    try:
        r = subprocess.run([binary, "grounding", "--bank", bank,
                            "--max-bytes", str(budget)],
                           cwd=str(cfg.root), capture_output=True, text=True,
                           timeout=int(m["timeout_seconds"]))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    out = (r.stdout or "").strip()
    if not out:
        return None
    raw = out.encode("utf-8", errors="replace")
    if len(raw) > budget:
        out = raw[:budget].decode("utf-8", errors="ignore")
    return out


def memory_wake_block(cfg: Cfg) -> str | None:
    """The bounded grounding text for wake — BODY ONLY; the caller prints the
    frozen `UNVERIFIED EPISODIC MEMORY` header (card and legacy forms differ).
    None when [memory] is absent/disabled, the config is malformed, the binary
    is missing, or the probe fails — every path fail-open."""
    if "memory" not in cfg.modules:
        return None
    m, problems = _memory_values(cfg)
    if problems or not m["enabled"]:
        return None
    binary, crumb = _memory_binary(cfg, m)
    if crumb:
        print(f"memory: {crumb}", file=sys.stderr)
    if binary is None:
        return None
    return _memory_probe(cfg, m)


def _memory_pointers(cfg: Cfg) -> list[str]:
    """Pointer-ID-only close block sources (SA4 §3.8): `changed_paths` ∩ the
    decisions/regressions record dirs, plus this session's skill-link ledger
    tail. Pointers to git truth, never duplicated content."""
    out: list[str] = []
    try:
        changed = changed_paths(cfg)
    except Exception:
        changed = []
    rec_dirs = []
    for role in ("decisions", "regressions"):
        try:
            rec_dirs += [(role, d) for d in cfg.record_dirs(role)]
        except Exception:
            continue
    seen: set[str] = set()
    for _st, rel in changed:
        p = cfg.root / rel
        try:
            rp = p.resolve()
        except OSError:
            continue
        if p.suffix != ".md":
            continue
        for role, d in rec_dirs:
            try:
                if not rp.is_relative_to(d.resolve()):
                    continue
            except (OSError, ValueError):
                continue
            rec = parse_record(cfg, p)
            rid = (rec or {}).get("id") or p.stem
            label = "regression" if role == "regressions" else "record"
            key = f"{label}:{rid}"
            if key not in seen:
                seen.add(key)
                out.append(f"- {label} {rid}: {cfg.rel(p)}")
            break
    # skill-link ledger tail "this session": rows stamped today (the ledger is
    # append-only and session-less, so the honest bound is the current date).
    skills = getattr(cfg, "skills", None)
    if isinstance(skills, dict):
        try:
            led_rel = _skills_cfg(cfg)["ledger"]
        except SystemExit:
            led_rel = None
        if led_rel:
            day = today()
            tail = []
            for _raw, obj in reversed(_ledger_rows(cfg)):
                if not isinstance(obj, dict):
                    continue
                if str(obj.get("ts") or "").startswith(day) and \
                        obj.get("kind") in ("anchor", "chore"):
                    tail.append(obj)
                if len(tail) >= 3:
                    break
            for obj in reversed(tail):
                out.append(f"- skill-link seq {obj.get('seq')}: {led_rel}")
    return out[:10]


def memory_close_block(cfg: Cfg) -> str | None:
    """The `## MEMORY POINTERS` block 12_close prints verbatim — pointers only,
    omitted entirely when [memory] is absent/disabled or close_emit=false."""
    if "memory" not in cfg.modules:
        return None
    m, problems = _memory_values(cfg)
    if problems or not m["enabled"] or not m["close_emit"]:
        return None
    pointers = _memory_pointers(cfg)
    if not pointers:
        return None
    return "\n".join(["## MEMORY POINTERS (optional — retain pointers, never content)",
                      *pointers])


# ---------------------------------------------------------------- `genome memory`

def cmd_memory(args) -> None:
    cfg = find_cfg()
    cfg.need("memory")
    sub = getattr(args, "memory_cmd", None)
    m = _memory_cfg(cfg)
    bank = _memory_bank(cfg, m)
    if sub == "bank":
        doc = {"ok": True, "bank": bank,
               "source": "memory.bank" if m["bank"] else "repo_id"}
        if getattr(args, "json", False):
            jprint(doc)
        else:
            print(bank)
        return
    if sub == "status":
        binary, crumb = _memory_binary(cfg, m)
        doc = {"ok": True, "enabled": m["enabled"], "bank": bank,
               "bank_source": "memory.bank" if m["bank"] else "repo_id",
               "wake_budget_bytes": m["wake_budget_bytes"],
               "timeout_seconds": m["timeout_seconds"],
               "close_emit": m["close_emit"],
               "binary": binary, "binary_configured": bool(m["binary"].strip()
                   or os.environ.get("MEMORY_WIRE_BIN")),
               "probe": "available" if (m["enabled"] and binary) else "unavailable"}
        if crumb:
            doc["breadcrumb"] = crumb
        if getattr(args, "json", False):
            jprint(doc)
        else:
            print(f"memory: enabled={str(m['enabled']).lower()} bank={bank} "
                  f"(via {doc['bank_source']})")
            print(f"  wake_budget_bytes={m['wake_budget_bytes']} "
                  f"timeout_seconds={m['timeout_seconds']} close_emit={str(m['close_emit']).lower()}")
            print(f"  binary: {binary or '(none — MEMORY_WIRE_BIN unset, not on PATH)'}")
            print(f"  probe: {doc['probe']}")
            if crumb:
                print(f"  note: {crumb}", file=sys.stderr)
        return
    if sub == "grounding":
        if not m["enabled"]:
            die("[memory] enabled = false — the grounding probe is opt-in; "
                "set enabled = true or omit the section", ERR)
        txt = _memory_probe(cfg, m)
        if txt is None:
            if getattr(args, "json", False):
                jprint({"ok": False, "bank": bank,
                        "error": "memory-wire grounding unavailable — missing binary, "
                                 "timeout, or non-zero exit (fail-open by contract)"})
            else:
                die("memory-wire grounding unavailable — check [memory] binary / "
                    "MEMORY_WIRE_BIN and `memory-wire grounding --help`", ERR)
            return
        if getattr(args, "json", False):
            jprint({"ok": True, "bank": bank,
                    "bytes": len(txt.encode("utf-8", errors="replace")), "text": txt})
        else:
            print(txt)
        return
    die("genome memory needs a subcommand: status | bank | grounding", ERR)


# ---------------------------------------------------------------- lint dispatch registration
#
# run_lint dispatches CHECKS[mod] for every enabled module; 19_main seeds a
# no-op for `memory` and this module replaces it with the real check. SA4 §7
# allocates no [memory] codes, so malformed declared values ride the W channel
# as `W memory: ...` — warning severity, counted by lint and close, no code
# minted. A missing binary or an unreachable wire is NEVER a finding: offline
# machines must lint clean (ADR-007 fail-open).
def lint_memory(cfg: Cfg) -> list[str]:
    if "memory" not in cfg.modules:
        return []
    _m, problems = _memory_values(cfg)
    return [f"W memory: {p}" for p in problems]


CHECKS["memory"] = lint_memory
V2_HANDLERS["memory"] = cmd_memory
