# ---------------------------------------------------------------- guard: PreToolUse decisions + host adapters
#
# `genome guard` is the stateless PreToolUse pipeline (Wave-3 P2-1/P2-2). A host
# hook pipes one tool-call JSON document on stdin and reads ONE decision document
# on stdout. The contract is never-fail: every path — bad JSON, no repo, broken
# config, internal error — exits 0 with a decision, because a guard that crashes
# a tool call is worse than a guard that waves it through. SEAL/DENY are the only
# decisions that say "no"; WARN/REDIRECT advise; ALLOW is the default.
#
# The pipeline is ordered and first-match-wins per write target:
#   1. find_cfg() upward walk (honors [workspace] boundary_only) — non-genome -> ALLOW
#   2. secret seal (SENSITIVE_* parity with E310/E315) -> SEAL {{vault:<ref>}}
#   3. runtime-state target (.genome/**, index.db, *.genome-lock/-tmp, *.pyc) -> DENY
#   4. agent-tool residue (_agent_residue, the E316 list — one source of truth)
#      -> REDIRECT to [guard] residue_dir, else DENY(enforce)/WARN(warn)
#   5. managed-skill tier check (tiers.toml, Wave 5 A.6) -> DENY E034,
#      unconditional, on the ABSOLUTE path before repo binding
#   6. typology zone vs [typology] allowed_dirs -> REDIRECT when the destination
#      is unambiguous, else DENY(enforce)/WARN(warn)
#   7. [layout] topology verdict (layout_verdict, Wave 5) -> DENY under
#      mode="deny", WARN/REDIRECT under mode="warn"; skipped with no [layout]
#   8. code-budget pre-check -> WARN
#   9. default -> ALLOW
#
# `[guard] mode = "warn"` (DEFAULT) downgrades the blocking decisions that are
# repo-policy (residue, zone) to warnings; SEAL and runtime-state DENY are
# unconditional — a raw secret write and a write into the tool's own state dir
# are never legitimate agent actions in any mode.

GUARD_MODES = ("warn", "enforce")
GUARD_QUEUE_TTL = 24 * 3600          # seconds; queue entries older than this are stale
GUARD_QUEUE_MAX = 512                # lines kept per repo queue file
GUARD_SEVERITY = {"ALLOW": 0, "WARN": 1, "REDIRECT": 2, "DENY": 3, "SEAL": 4}

# Keys a tool-call payload may carry a write target under, across the harnesses
# genome knows (Claude Code `file_path`, Cursor/Codex `path`, notebook edits).
_GUARD_PATH_KEYS = ("file_path", "path", "filename", "notebook_path", "target_file",
                    "file", "notebook")
# Keys that may carry the bytes being written (for the secret scan and the
# budget pre-check). `command` is included so a shell heredoc that embeds a key
# still trips the seal; it is never used for path checks.
_GUARD_CONTENT_KEYS = ("content", "contents", "new_string", "new_source", "text",
                       "command", "edits")

# High-confidence secret material, independent of the target path: a write that
# embeds one of these is sealed wherever it lands. Parity with the SENSITIVE_*
# dictionary is handled by sensitive_match() on the PATH; this is the content
# half — the case E310 cannot see because the file itself is not sensitive.
_GUARD_SECRET_RES = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                      # AWS access key id
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),   # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),                 # OpenAI-style keys
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),          # Slack tokens
    re.compile(r"\b[0-9]{8,10}:[A-Za-z0-9_-]{35}\b"),         # Telegram bot token
)


def _guard_cfg_get(cfg: Cfg, key: str, default=None):
    return cfg.get("guard", key, default)


def _guard_mode(cfg: Cfg) -> str:
    m = str(_guard_cfg_get(cfg, "mode", "warn") or "warn").lower()
    return m if m in GUARD_MODES else "warn"


# ---------------------------------------------------------------- shell write targets
#
# A Bash-style tool call carries its write target inside `command`, not under a
# path key, so `_guard_extract` also pulls the OBVIOUS cases out of the command
# string: `>`, `>>`, `>|`, `&>`, `&>>` redirections and `tee [-a] FILE`
# operands — quoted or bare, `~/` expanded later by Path.expanduser, `/dev/*`
# skipped, and anything the shell would expand at run time (variables, globs,
# command/process substitution, fd duplication `>&2`, here-doc bodies,
# `[[ ]]`/`(( ))` comparisons) skipped rather than guessed. Everything else a
# shell can do — `cp`/`mv` destinations, writes inside a script, `eval`,
# indirect redirects — is OUT OF SCOPE of this static pre-tool inspection; the
# lint codes and human review remain the backstop (see references/runtime.md).

_GUARD_CMD_PREFIXES = ("sudo", "doas", "env", "nice", "ionice", "time",
                       "command", "builtin", "nohup", "stdbuf")


def _guard_scrub_shell(cmd: str) -> str:
    """Blank the spans where a `>` is NOT a redirect: `[[ ... ]]` and `(( ... ))`
    comparisons/arithmetic, and here-document bodies (whose lines are data, not
    commands). Length-preserving so positions stay meaningful."""
    cmd = re.sub(r"\[\[.*?\]\]", lambda m: " " * len(m.group(0)), cmd, flags=re.S)
    cmd = re.sub(r"\(\(.*?\)\)", lambda m: " " * len(m.group(0)), cmd, flags=re.S)
    lines = cmd.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        delims = re.findall(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1", line)
        i += 1
        for _q, d in delims:
            while i < len(lines):
                cur = lines[i]
                i += 1
                if cur.strip() == d:
                    break
                out.append("")
    return "\n".join(out)


def _guard_shell_target_ok(t: str) -> bool:
    t = t.strip()
    if not t or t == "-" or t.startswith(("&", "(", "<")):
        return False
    if t == "/dev/null" or t.startswith("/dev/"):
        return False
    # anything the shell expands at run time is not a static path
    if any(c in t for c in "$`*?[]{}"):
        return False
    return True


def _guard_redir_target(cmd: str, i: int) -> tuple[str, int] | None:
    """(target, next_index) when cmd[i] == '>' opens a file redirect, else None.
    `>&`-style fd duplication, `>=` comparisons and targets that cannot be
    resolved statically are skipped, never guessed."""
    n = len(cmd)
    j = i + 1
    if j < n and cmd[j] == "=":
        return None                       # `>=` — a comparison, not a redirect
    while j < n and cmd[j] in ">|":
        j += 1
    k = j
    while k < n and cmd[k] in " \t":
        k += 1
    if k >= n or cmd[k] in "\n;|&":
        return None
    if cmd[k] in "'\"":
        q = cmd[k]
        e = cmd.find(q, k + 1)
        if e < 0:
            return None
        tgt, k = cmd[k + 1:e], e + 1
    else:
        e = k
        while e < n and cmd[e] not in " \t\n;|&<>()'\"`":
            e += 1
        tgt, k = cmd[k:e], e
    if not _guard_shell_target_ok(tgt):
        return None
    return tgt, k


def _guard_cmd_pos(cmd: str, i: int) -> bool:
    """True when position i begins a command word: start of string, just after
    a command separator, or just after a sudo/env-style prefix. `echo tee f`
    is NOT a tee invocation; `| tee f` is."""
    j = i - 1
    while j >= 0 and cmd[j] in " \t":
        j -= 1
    if j < 0 or cmd[j] in ";\n|&()":
        return True
    e = j + 1
    while j >= 0 and cmd[j] not in " \t\n;|&()":
        j -= 1
    return cmd[j + 1:e] in _GUARD_CMD_PREFIXES


def _guard_tee_args(cmd: str, i: int, out: list[str]) -> int:
    """Collect `tee [-a] FILE...` operands starting after the `tee` word.
    Stops at the next command separator or redirect; returns the new index."""
    n = len(cmd)
    k = i
    while k < n:
        while k < n and cmd[k] in " \t":
            k += 1
        if k >= n or cmd[k] in "\n;|&<>":
            break
        if cmd[k] in "'\"":
            q = cmd[k]
            e = cmd.find(q, k + 1)
            if e < 0:
                break
            tok, k = cmd[k + 1:e], e + 1
        else:
            e = k
            while e < n and cmd[e] not in " \t\n;|&'\"<>":
                e += 1
            tok, k = cmd[k:e], e
        if not tok:
            break
        if tok.startswith("-") or tok.isdigit():
            continue                       # flags; a bare fd number is not a file
        if _guard_shell_target_ok(tok):
            out.append(tok)
    return k


def _guard_shell_writes(cmd: str) -> list[str]:
    """Write targets a shell command string obviously performs: `>`/`>>`/`>|`/
    `&>`/`&>>` redirections and `tee [-a] FILE` operands. Conservative — see
    the block comment above; anything not statically resolvable is skipped."""
    try:
        cmd = _guard_scrub_shell(cmd)
    except Exception:
        return []
    out: list[str] = []
    i, n = 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if ch in "'\"":
            j = cmd.find(ch, i + 1)
            i = n if j < 0 else j + 1
            continue
        if ch == "\\":
            i += 2
            continue
        if ch == ">":
            hit = _guard_redir_target(cmd, i)
            if hit is not None:
                out.append(hit[0])
                i = hit[1]
                continue
            i += 1
            continue
        if ch == "t" and cmd.startswith("tee", i) and _guard_cmd_pos(cmd, i) \
                and (i + 3 >= n or cmd[i + 3] in " \t\n;|&()"):
            i = _guard_tee_args(cmd, i + 3, out)
            continue
        i += 1
    return out


def _guard_extract(payload: dict) -> tuple[list[str], list[str], str]:
    """(candidate repo-relative-or-absolute paths, content blobs, cwd hint) from a
    tool-call payload. Harnesses disagree on the envelope; the union of known key
    names covers them without a per-host schema."""
    ti = payload.get("tool_input") or payload.get("input") or payload.get("parameters") or {}
    if not isinstance(ti, dict):
        ti = {}
    paths: list[str] = []
    contents: list[str] = []
    shell_raw: list[str] = []

    def _walk(obj, depth=0):
        if depth > 4:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if isinstance(v, str):
                    if kl in _GUARD_PATH_KEYS and ("/" in v or "." in v.rsplit("/", 1)[-1]):
                        paths.append(v)
                    elif kl in _GUARD_CONTENT_KEYS:
                        contents.append(v)
                        if kl == "command" or kl.endswith("_command"):
                            shell_raw.extend(_guard_shell_writes(v))
                    elif kl == "command" or kl.endswith("_command"):
                        contents.append(v)
                        shell_raw.extend(_guard_shell_writes(v))
                else:
                    _walk(v, depth + 1)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v, depth + 1)

    _walk(ti)
    # top-level fallbacks some harnesses use
    for k in _GUARD_PATH_KEYS:
        v = payload.get(k)
        if isinstance(v, str):
            paths.append(v)
    v = payload.get("command")
    if isinstance(v, str):
        contents.append(v)
        shell_raw.extend(_guard_shell_writes(v))
    cwd = payload.get("cwd") or payload.get("workdir") or ""
    cwd = str(cwd)
    # Shell write targets resolve against the harness's cwd hint when it is
    # absolute — `cd sub && echo x > f` writes under sub, not the repo root.
    base = None
    if cwd:
        try:
            cp = Path(cwd).expanduser()
            if cp.is_absolute():
                base = cp
        except Exception:
            base = None
    for t in shell_raw:
        try:
            p = Path(t).expanduser()
            if base is not None and not p.is_absolute():
                p = base / p
            paths.append(str(p))
        except Exception:
            continue
    return paths, contents, cwd


def _guard_rel(cfg: Cfg, raw: str) -> str | None:
    """Repo-relative posix path for a guard target, or None when the target is
    outside the repo (guard only governs writes inside its own tree)."""
    p = Path(raw).expanduser()
    try:
        rp = p.resolve() if p.is_absolute() else (cfg.root / p).resolve()
    except OSError:
        return None
    try:
        rel = rp.relative_to(cfg.root.resolve()).as_posix()
    except ValueError:
        return None
    return _norm_rel(rel)


def _guard_is_write(payload: dict) -> bool:
    """Read-only tools never reach the write pipeline. The name check is the
    primary signal; a payload carrying content keys is treated as a write even
    when the harness names the tool generically."""
    name = str(payload.get("tool_name") or payload.get("name") or "").lower()
    if any(t in name for t in ("read", "list", "search", "find", "grep", "glob",
                               "view", "cat", "status", "diff", "log", "show")):
        # `notebook_read`-style names contain 'read'; a `MultiEdit` does not.
        if "edit" not in name and "write" not in name and "notebook" not in name:
            return False
    ti = payload.get("tool_input") or payload.get("input") or {}
    if isinstance(ti, dict):
        for k in _GUARD_CONTENT_KEYS:
            if k in ti and ti[k] not in (None, ""):
                return True
    return any(t in name for t in ("write", "edit", "create", "patch", "notebook",
                                   "bash", "shell", "exec", "run", "command"))


def _guard_seal(rel: str | None, contents: list[str], cfg: Cfg) -> dict | None:
    """Step 2: the fail-closed secret seal. A sensitive PATH is sealed
    unconditionally (E310 parity — the vault ref replaces the raw write), and so
    is any content carrying high-confidence secret material."""
    reason = None
    if rel is not None:
        reason = sensitive_match(rel, cfg)
    if reason is None:
        for blob in contents:
            for rx in _GUARD_SECRET_RES:
                if rx.search(blob or ""):
                    reason = "content matches a secret pattern"
                    break
            if reason:
                break
    if reason is None:
        return None
    ref = slugify(Path(rel).stem if rel else "secret", 40) or "secret"
    return {"decision": "SEAL", "reason": f"secret seal: {reason} — write `{{{{vault:{ref}}}}}` instead",
            "redirect_to": f"{{{{vault:{ref}}}}}", "code": "E310"}


def _guard_runtime_state(rel: str) -> str | None:
    """Step 3: the tool's own state is never a write target (E318 parity plus
    index.db, which E318 reaches only via its .genome/ parent)."""
    base = rel.rsplit("/", 1)[-1]
    if rel.startswith(".genome/") or base == "index.db" or \
            base.endswith((".genome-lock", ".genome-tmp", ".pyc")):
        return ("runtime state is tool-owned — genome writes it, agents never do "
                "(E318)")
    return None


def _guard_residue(cfg: Cfg, rel: str) -> dict | None:
    """Step 4: agent-tool residue. `_agent_residue` is the E316 list itself —
    one source of truth, so the guard and the lint can never disagree about
    what counts as residue."""
    if not _agent_residue(rel):
        return None
    residue_dir = str(_guard_cfg_get(cfg, "residue_dir", "") or "").strip().strip("/")
    if residue_dir:
        return {"decision": "REDIRECT",
                "reason": f"agent-tool residue target — keep scratch under `{residue_dir}/` (E316)",
                "redirect_to": f"{residue_dir}/{rel}", "code": "E316"}
    if _guard_mode(cfg) == "enforce":
        return {"decision": "DENY",
                "reason": f"agent-tool residue target — no [guard] residue_dir declared (E316)",
                "redirect_to": "", "code": "E316"}
    return {"decision": "WARN",
            "reason": f"agent-tool residue target — declare [guard] residue_dir or move it (E316)",
            "redirect_to": residue_dir, "code": "E316"}


def _guard_zone(cfg: Cfg, rel: str, contents: list[str]) -> dict | None:
    """Step 5: a classified doc outside its typology class's allowed_dirs.
    Only .md docs classify, and only when [typology] enabled — the same gate
    lint_typology uses, so guard and lint agree on what a 'zone' is. The
    class is read from the INCOMING content first (a PreToolUse verdict is
    about what is about to land, and the file may not exist yet), falling
    back to the on-disk text for partial edits."""
    if not rel.lower().endswith(".md"):
        return None
    tcfg = resolve_typology(cfg)
    if not tcfg.get("enabled"):
        return None
    body = "\n".join(c for c in contents if c)
    if not body:
        p = cfg.root / rel
        body = read(p) if p.is_file() else ""
    fm = frontmatter(body) if body else {}
    cls = _doc_class(cfg, rel, fm, tcfg)
    if cls is None or cls == "archive":
        return None
    spec = tcfg["classes"].get(cls, {})
    adirs = [str(x) for x in spec.get("allowed_dirs", [])]
    if not adirs or _in_allowed_dirs(rel, adirs):
        return None
    name = rel.rsplit("/", 1)[-1]
    dest_dir = adirs[0].rstrip("/")
    dest = f"{dest_dir}/{name}" if dest_dir != "." else name
    if len(adirs) == 1:
        # one allowed dir: the destination is unambiguous — redirect is
        # constructive in either mode (same remedy E601 prints)
        return {"decision": "REDIRECT",
                "reason": f"`{cls}` doc outside allowed_dirs {adirs} — canonical home is `{dest}` (E601)",
                "redirect_to": dest, "code": "E601"}
    if _guard_mode(cfg) == "enforce":
        return {"decision": "DENY",
                "reason": f"`{cls}` doc outside allowed_dirs {adirs} — several candidates, pick one (E601)",
                "redirect_to": "", "code": "E601"}
    return {"decision": "WARN",
            "reason": f"`{cls}` doc outside allowed_dirs {adirs} — e.g. `{dest}` (E601)",
            "redirect_to": dest, "code": "E601"}


def _guard_budget(cfg: Cfg, rel: str, contents: list[str]) -> dict | None:
    """Step 6: a write that would push a code file over its budget is a WARN —
    advisory only, the lint still owns the verdict. Runs only when the repo
    declared [code_budgets] enabled."""
    if not cfg.get("code_budgets", "enabled", False):
        return None
    bcfg = _code_budget_cfg(cfg)
    ext = Path(rel).suffix.lower()
    if ext not in set(bcfg["extensions"]):
        return None
    if any(gmatch(rel, g, cfg) for g in bcfg["exclude"]):
        return None
    body = "\n".join(c for c in contents if c)
    if not body:
        return None
    ov = bcfg["by_ext"].get(ext) if isinstance(bcfg.get("by_ext"), dict) else {}
    max_lines = int((ov or {}).get("max_lines", bcfg["max_lines"]))
    max_chars = int((ov or {}).get("max_chars", bcfg["max_chars"]))
    lines = len(body.splitlines())
    chars = len(body)
    if lines <= max_lines and chars <= max_chars:
        return None
    bits = []
    if lines > max_lines:
        bits.append(f"{lines} lines > {max_lines}")
    if chars > max_chars:
        bits.append(f"{chars} chars > {max_chars}")
    return {"decision": "WARN",
            "reason": f"write would exceed code budget ({', '.join(bits)}) — split before it lands (W030)",
            "redirect_to": "", "code": "W030"}


def _guard_layout(cfg: Cfg, rel: str) -> dict | None:
    """Step 7 (Wave 5 Contract A): the [layout] topology verdict for one
    repo-relative target. `layout_verdict` is the same pure predicate lint
    uses, so guard and lint can never disagree about what is undeclared.
    mode="deny" -> DENY; mode="warn" -> REDIRECT when a canonical home is
    known, else WARN. No [layout] section -> the step does not exist."""
    code, suggestion = layout_verdict(cfg, rel)
    if code is None:
        return None
    mode = str(cfg.get("layout", "mode", "warn") or "warn").strip().lower()
    if mode == "deny":
        return {"decision": "DENY",
                "reason": f"[layout] mode=deny: {code} on `{rel}`"
                          + (f" — canonical home is `{suggestion}`" if suggestion else ""),
                "redirect_to": suggestion or "", "code": code}
    if suggestion:
        return {"decision": "REDIRECT",
                "reason": f"[layout] {code} on `{rel}` — canonical home is `{suggestion}`",
                "redirect_to": suggestion, "code": code}
    return {"decision": "WARN",
            "reason": f"[layout] {code} on `{rel}` — see `genome layout check`",
            "redirect_to": "", "code": code}


def _guard_contract(cfg: Cfg, rel: str) -> dict | None:
    """Step 8 (kernel v2 WP-2, SA4 §3.2/ADR-001): the [contract] protected-
    surface verdict for one repo-relative target. `contract_verdict` is the
    same pure predicate lint shares, so guard and lint can never disagree.
    mode="enforce" -> DENY E037; mode="warn" -> WARN; mode="ci" -> silent
    (lint/CI own the gate). No [contract] section -> the step does not
    exist, and E034 (step 5, above) still runs first."""
    cv = globals().get("contract_verdict")
    if cv is None:
        return None
    try:
        code, _sugg = cv(cfg, rel)
    except Exception:
        return None
    if code is None:
        return None
    mode = str(cfg.get("contract", "mode", "warn") or "warn").strip().lower()
    if mode == "ci":
        return None
    trailer = str(cfg.get("contract", "ack_trailer", "Contract-Ack:")
                  or "Contract-Ack:").strip() or "Contract-Ack:"
    if mode == "enforce":
        return {"decision": "DENY",
                "reason": f"[contract] mode=enforce: {rel} is a protected "
                          "path — approve via `genome contract amend "
                          "--approve` and commit with the "
                          f"`{trailer} <hash>` trailer",
                "redirect_to": "", "code": "E037"}
    return {"decision": "WARN",
            "reason": f"[contract] {rel} is a protected path — changes need "
                      "`genome contract amend --approve` + a "
                      f"`{trailer} <hash>` commit trailer",
            "redirect_to": "", "code": "E037"}


def _guard_decide_path(cfg: Cfg, rel: str, contents: list[str], raw_path: str = "") -> dict:
    """Steps 2-8 for one repo-relative target; first match wins. `raw_path` is
    the caller's original (possibly absolute) target — step 5's tier check
    runs on it BEFORE repo binding, so it also fires for paths outside the
    repo that `_guard_rel` returned None for (handled by the caller)."""
    hit = _guard_seal(rel, contents, cfg)
    if hit:
        return hit
    why = _guard_runtime_state(rel)
    if why:
        return {"decision": "DENY", "reason": why, "redirect_to": "", "code": "E318"}
    hit = _guard_residue(cfg, rel)
    if hit:
        return hit
    hit = skill_tier_verdict(raw_path or rel, base=cfg.root)
    if hit:
        return hit
    hit = _guard_zone(cfg, rel, contents)
    if hit:
        return hit
    hit = _guard_layout(cfg, rel)
    if hit:
        return hit
    hit = _guard_contract(cfg, rel)
    if hit:
        return hit
    hit = _guard_budget(cfg, rel, contents)
    if hit:
        return hit
    return {"decision": "ALLOW", "reason": "", "redirect_to": "", "code": None}


def _guard_queue(cfg: Cfg, rec: dict) -> None:
    """Append the decision to the offline JSONL queue under
    $XDG_CACHE_HOME/genome/guard-queue/<repo-id>/ — 24h TTL, dedup on
    (decision, reason, path). The queue is a review surface, NEVER an apply
    channel: nothing reads it back into the repo, and X-class findings (the
    ones an agent may not act on) are recorded, not acted on."""
    try:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
        qdir = base / "genome" / "guard-queue" / repo_id(cfg)
        qdir.mkdir(parents=True, exist_ok=True)
        qf = qdir / "decisions.jsonl"
        now_ts = time.time()
        row = {"ts": now_ts, "decision": rec["decision"], "code": rec.get("code"),
               "reason": rec.get("reason", ""), "path": rec.get("path", ""),
               "redirect_to": rec.get("redirect_to", ""), "tool": rec.get("tool", "")}
        # Wave 5 telemetry: the never-fail path surfaces internal errors as
        # ALLOW decisions — tag them so `genome doctor` can count how often the
        # pipeline is silently permissive instead of staying quiet about it.
        if str(rec.get("reason", "")).startswith("guard internal error"):
            row["silent_allow"] = True
        keep: list[str] = []
        if qf.is_file():
            try:
                for ln in qf.read_text(errors="replace").splitlines()[-GUARD_QUEUE_MAX:]:
                    try:
                        old = json.loads(ln)
                    except json.JSONDecodeError:
                        continue
                    if now_ts - float(old.get("ts", 0)) <= GUARD_QUEUE_TTL:
                        keep.append(ln)
            except OSError:
                keep = []
        for ln in keep:
            try:
                old = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if (old.get("decision"), old.get("reason"), old.get("path")) == \
                    (row["decision"], row["reason"], row["path"]):
                return  # dedup: same finding inside the TTL window
        with open(qf, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass  # the queue is best-effort; a guard that cannot log still decides


def _guard_find_cfg(start: Path) -> Cfg | None:
    """find_cfg() for the guard, minus its voice. `die()` prints an error
    document BEFORE raising SystemExit — under `--json` that document lands on
    stdout, which for a guard means phantom errors ahead of the real decision.
    JSON mode is muted and stderr sent to devnull for the duration of the
    probe; the SystemExit is the signal, the print was never the answer."""
    prev = JSON_ON
    json_mode(False)
    try:
        from contextlib import redirect_stderr
        with open(os.devnull, "w") as dn, redirect_stderr(dn):
            return find_cfg(start)
    except SystemExit:
        return None
    except Exception:
        return None
    finally:
        json_mode(prev)


def guard_decide(payload: dict) -> dict:
    """The whole pipeline for one tool-call payload -> the decision document.
    Shared by `genome guard` (stdin/stdout) and the `genome_guard_decide` MCP
    tool; never raises — the never-fail contract lives here so every caller
    inherits it."""
    out = {"decision": "ALLOW", "reason": "", "redirect_to": "", "code": None}
    cfg = None
    try:
        if not isinstance(payload, dict):
            payload = {}
        paths, contents, cwd_hint = _guard_extract(payload)
        if not _guard_is_write(payload):
            out["reason"] = "read-only tool call"
        else:
            # The repo is bound by the write target when it names one, else by
            # the harness's cwd hint, else the process cwd — the same upward
            # walk `find_cfg` runs everywhere else.
            starts = [Path(p).expanduser().parent if "/" in str(p) else Path.cwd()
                      for p in paths[:1]] or []
            if cwd_hint:
                starts.append(Path(cwd_hint).expanduser())
            starts.append(Path.cwd())
            for st in starts:
                cfg = _guard_find_cfg(st)
                if cfg is not None:
                    break
            if cfg is None:
                # Step 5 needs no repo: tiers.toml is host state, so a locked
                # managed skill denies even with no genome.toml upward. Relative
                # targets resolve against the harness cwd hint — the same base
                # `_guard_extract` used for shell write targets.
                tbase = Path(cwd_hint).expanduser() if cwd_hint else Path.cwd()
                for raw_p in paths:
                    hit = skill_tier_verdict(raw_p, base=tbase)
                    if hit:
                        out = dict(hit)
                        out["path"] = str(raw_p)
                        out["tool"] = str(payload.get("tool_name")
                                          or payload.get("name") or "")
                        break
                if out["decision"] == "ALLOW":
                    out["reason"] = "no genome.toml upward — not a genome repo"
            else:
                # Step 5 (E034) is host state, not repo policy: tiers.toml
                # applies unconditionally and runs BEFORE the "guard" module
                # gate — the bound genome.toml may be a managed skill's own
                # copy (which ships no "guard" module) and must not unlock
                # writes inside a locked skill (E29 §6 / 2026-12-25 incident).
                tier_hit = None
                for raw_p in paths:
                    hit = skill_tier_verdict(raw_p, base=cfg.root)
                    if hit:
                        tier_hit = dict(hit)
                        tier_hit["path"] = str(raw_p)
                        break
                if tier_hit is not None:
                    out = tier_hit
                    out["tool"] = str(payload.get("tool_name")
                                      or payload.get("name") or "")
                    _guard_queue(cfg, out)
                elif "guard" not in getattr(cfg, "modules", set()):
                    out["reason"] = "guard module not enabled in genome.toml"
                else:
                    best = dict(out)
                    best["path"] = ""
                    for raw_p in paths:
                        rel = _guard_rel(cfg, raw_p)
                        if rel is None:
                            # Step 5 runs on the ABSOLUTE path before repo binding:
                            # a locked managed skill denies even outside the repo.
                            hit = skill_tier_verdict(raw_p, base=cfg.root)
                            if hit and GUARD_SEVERITY.get(hit["decision"], 0) > \
                                    GUARD_SEVERITY.get(best["decision"], 0):
                                best = dict(hit)
                                best["path"] = str(raw_p)
                            continue
                        d = _guard_decide_path(cfg, rel, contents, raw_p)
                        if GUARD_SEVERITY.get(d["decision"], 0) > GUARD_SEVERITY.get(best["decision"], 0):
                            best = dict(d)
                            best["path"] = rel
                    if not paths or (best["decision"] == "ALLOW" and not best.get("reason")):
                        best["reason"] = best.get("reason") or \
                            ("no write target inside the repo" if not paths else "allowed")
                    out = best
                    out["tool"] = str(payload.get("tool_name") or payload.get("name") or "")
                    if out["decision"] != "ALLOW":
                        _guard_queue(cfg, out)
    except Exception as e:  # never-fail contract: any internal error is an ALLOW
        out = {"decision": "ALLOW", "reason": f"guard internal error (allowed): {e}",
               "redirect_to": "", "code": None}
        # ...but the failure is not invisible: queue it tagged silent_allow so
        # `genome doctor` can count a pipeline that is erroring permissive.
        if cfg is not None:
            _guard_queue(cfg, out)
    return out


def cmd_guard(args) -> None:
    """`genome guard` — decide one tool call. Never exits non-zero, EXCEPT under
    `--enforce`: the CI/hook gate for catastrophic writes only. The decision
    document on stdout is identical either way — --enforce changes only the
    exit code: 2 IFF SEAL, or DENY with code in {E318, E034, E037}, or DENY
    with a layout code in {E031, E032, E033} (those are emitted only under
    [layout] mode="deny", so their presence already implies the mode; E037
    likewise only DENYs under [contract] mode="enforce").
    E316 residue DENY, WARN, REDIRECT and silent-ALLOW internal errors exit 0
    by contract — hook installers must not assume --enforce parity with
    [guard] mode="enforce"."""
    if getattr(args, "guard_cmd", None) == "install":
        return cmd_guard_install(args)
    try:
        raw = sys.stdin.read()
    except Exception:
        raw = ""
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    doc = guard_decide(payload)
    print(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    if getattr(args, "enforce", False):
        if doc.get("decision") == "SEAL" or (
                doc.get("decision") == "DENY"
                and doc.get("code") in ("E318", "E034", "E037",
                                        "E031", "E032", "E033")):
            raise SystemExit(ERR)
    return 0


# ---------------------------------------------------------------- guard install (P2-2)

# The hook snippet each host runs on every tool call. It is deliberately
# minimal: delegate to the canonical `genome-hook` wrapper, which resolves the
# genome binary, parses the decision JSON itself, and NEVER exits non-zero on
# skew — the 2026-12-25 outage was a bare `genome guard --json` inheriting
# argparse's exit 2 when the installed CLI predated the subcommand. Hosts
# without a PreToolUse-equivalent get the same snippet plus manual wiring
# notes — genome never edits a host config schema it cannot verify.

_GUARD_SNIPPET = (
    "#!/bin/sh\n"
    "# genome guard adapter — canonical fail-open wrapper.\n"
    "# `genome-hook guard` resolves the genome binary, parses the decision\n"
    "# JSON itself, and fails OPEN on every skew (missing binary, argparse\n"
    "# error, crash, malformed JSON). Only GENOME_GUARD_ENFORCE=1 + a real\n"
    "# DENY/SEAL decision blocks the call. Skew breadcrumbs land in\n"
    "# ${XDG_STATE_HOME:-~/.local/state}/genome/hook.log.\n"
    "# Install: genome guard install --host <host> --apply\n"
    "HOOK=\"\"\n"
    "for c in \"$(command -v genome-hook 2>/dev/null)\" \"$HOME/.local/bin/genome-hook\" \"$HOME/.config/genome/genome-hook\"; do\n"
    "  [ -n \"$c\" ] && [ -x \"$c\" ] && { HOOK=\"$c\"; break; }\n"
    "done\n"
    "[ -z \"$HOOK\" ] && exit 0\n"
    "exec \"$HOOK\" guard\n"
)


def _guard_hook_script() -> str:
    """The canonical wrapper's bytes: GENOME_HOOK_SCRIPT is embedded at build
    time from scripts/genome-hook (see scripts/build.py); a src-tree run
    without the embedded part falls back to the file beside this one."""
    script = globals().get("GENOME_HOOK_SCRIPT")
    if script:
        return script
    here = Path(__file__).resolve().parent
    for cand in (here / "genome-hook", here.parent / "scripts" / "genome-hook"):
        try:
            if cand.is_file():
                return cand.read_text()
        except OSError:
            continue
    return ""


def _guard_install_hook() -> Path:
    """Install/refresh the canonical `genome-hook` wrapper and return the path
    hook commands should name. Prefers ~/.local/bin (next to `genome`, on
    every harness PATH); ~/.config/genome/ is the fallback. Returns the
    intended path even when the write fails — `genome-hook doctor` and the
    hook.log breadcrumbs are how a failed install stays visible."""
    cands = [Path.home() / ".local" / "bin" / "genome-hook",
             Path.home() / ".config" / "genome" / "genome-hook"]
    target = next((c for c in cands if c.parent.is_dir() and os.access(c.parent, os.W_OK)), cands[1])
    content = _guard_hook_script()
    if content:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file() or target.read_text() != content:
                tmp = target.with_name(f".{target.name}.genome-tmp.{os.getpid()}")
                tmp.write_text(content)
                os.chmod(tmp, 0o755)
                os.replace(tmp, target)
        except OSError:
            pass
    return target


def _is_genome_guard_cmd(cmd: str) -> bool:
    """True for any PreToolUse command that IS a genome guard invocation —
    raw `genome guard ...` (the skew-prone form) or the canonical wrapper.
    Used to find and replace legacy entries idempotently."""
    return "genome-hook" in cmd or "genome guard" in cmd


def _guard_enforce_cmd(hook: Path, enforce: bool) -> str:
    base = f"{hook} guard"
    return f"env GENOME_GUARD_ENFORCE=1 {base}" if enforce else base


def _guard_install_plan(host: str) -> dict:
    """What `guard install` would do for `host`, without touching anything."""
    home = Path.home()
    if host == "claude-code":
        target = home / ".claude" / "settings.json"
        return {"host": host, "mode": "merge-json",
                "target": str(target),
                "action": "install/refresh the canonical `genome-hook` wrapper and merge a PreToolUse hook running it into settings.json (never a raw `genome guard`). WARNING: if the claude-code plugin is ALSO enabled, its hooks.json fires the same guard — enable only one surface or every guarded call runs twice",
                "snippet": _GUARD_SNIPPET}
    if host == "cursor":
        return {"host": host, "mode": "snippet",
                "target": str(home / ".cursor" / "hooks.json"),
                "action": "add a preToolUse hook entry running the snippet; genome prints it, you place it",
                "snippet": _GUARD_SNIPPET}
    if host == "codex":
        return {"host": host, "mode": "snippet",
                "target": str(home / ".codex" / "config.toml"),
                "action": "codex has no PreToolUse hook surface; run the snippet from a wrapper or alias `genome-hook guard`",
                "snippet": _GUARD_SNIPPET}
    if host == "opencode":
        return {"host": host, "mode": "snippet",
                "target": str(home / ".config" / "opencode"),
                "action": "opencode plugin/tool wrapper: pipe tool calls through the snippet",
                "snippet": _GUARD_SNIPPET}
    if host == "pi":
        return {"host": host, "mode": "snippet",
                "target": str(home / ".pi"),
                "action": "pi hook/wrapper: pipe tool calls through the snippet",
                "snippet": _GUARD_SNIPPET}
    die(f"unknown host `{host}` (known: claude-code, codex, cursor, opencode, pi)", ERR)


def _guard_claude_merge(target: Path, enforce: bool = False) -> str:
    """Merge a PreToolUse hook into ~/.claude/settings.json. Returns a one-line
    description of what changed; preserves every existing key.

    The command written is ALWAYS the canonical `genome-hook` wrapper —
    installed/refreshed here from the bytes embedded at build time — never a
    raw `genome guard --json` (the 2026-12-25 skew outage). Any legacy raw or
    wrapper entry already present is replaced idempotently, so re-running
    converges to exactly one genome entry; `GENOME_GUARD_ENFORCE=1` is kept
    when --enforce is passed OR an existing entry already carries it."""
    data: dict = {}
    if target.is_file():
        try:
            data = json.loads(target.read_text() or "{}")
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        hooks = data["hooks"] = {}
    pre = hooks.setdefault("PreToolUse", [])
    if not isinstance(pre, list):
        pre = hooks["PreToolUse"] = []
    already_enforced = any(
        isinstance(g, dict) and isinstance(g.get("hooks"), list)
        and any(isinstance(h, dict) and h.get("type") == "command"
                and "GENOME_GUARD_ENFORCE=1" in str(h.get("command") or "")
                for h in g["hooks"])
        for g in pre)
    hook = _guard_install_hook()
    cmd = _guard_enforce_cmd(hook, enforce or already_enforced)
    kept = []
    for group in pre:
        if isinstance(group, dict) and isinstance(group.get("hooks"), list):
            group["hooks"] = [h for h in group["hooks"]
                              if not (isinstance(h, dict) and h.get("type") == "command"
                                      and _is_genome_guard_cmd(str(h.get("command") or "")))]
        kept.append(group)
    # Tight matcher: guard only fires on tool calls it can actually deny
    # (E034 writes, E310 sensitive ops, E318 protected paths). An empty matcher
    # ran the whole genome pipeline on every Read/Grep/Glob — measured ~620 ms
    # per call before the .pyc fast path, pure waste on calls that can only
    # ever ALLOW. Keep parity with plugins/claude-code/hooks/hooks.json.
    kept.append({"matcher": "Write|Edit|MultiEdit|NotebookEdit|Bash",
                 "hooks": [{"type": "command", "command": cmd}]})
    hooks["PreToolUse"] = kept
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.genome-tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, target)
    return f"merged PreToolUse hook into {target} (canonical: {cmd})"


def cmd_guard_install(args) -> None:
    """`genome guard install --host <h> [--apply]` — DRY-RUN BY DEFAULT.

    Without --apply this prints the plan and the snippet and writes NOTHING —
    not to the host's config dir, not anywhere. With --apply it writes only
    where genome knows the schema (claude-code settings.json); every other host
    gets its snippet staged under ~/.config/genome/guard/ plus the manual
    wiring step, so --apply never corrupts a config format it cannot verify.
    """
    host = str(getattr(args, "host", "") or "").strip().lower()
    if not host:
        die("guard install needs --host <claude-code|codex|cursor|opencode|pi>", ERR)
    plan = _guard_install_plan(host)
    apply_it = bool(getattr(args, "apply", False))
    if getattr(args, "json", False):
        jprint({"host": host, "apply": apply_it, "plan": plan})
        return
    print(f"genome guard install — host: {host} ({'APPLY' if apply_it else 'dry-run'})")
    print(f"  target : {plan['target']}")
    print(f"  action : {plan['action']}")
    if not apply_it:
        print("  (dry-run: nothing written — pass --apply to install)")
        print("  snippet:")
        print(plan["snippet"], end="")
        return
    if host == "claude-code":
        # _guard_claude_merge installs/refreshes the wrapper itself.
        print("  " + _guard_claude_merge(Path(plan["target"]),
                                        enforce=bool(getattr(args, "enforce", False))))
        return
    hook = _guard_install_hook()
    stage = Path.home() / ".config" / "genome" / "guard"
    stage.mkdir(parents=True, exist_ok=True)
    snippet_path = stage / f"{host}-guard.sh"
    atomic_write(snippet_path, plan["snippet"])
    os.chmod(snippet_path, 0o755)
    print(f"  staged snippet at {snippet_path} — wire it per the action above")
    print(f"  canonical wrapper: {hook}")
