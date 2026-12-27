# ---------------------------------------------------------------- kinds

# A kind is a declared entity type: fields, states, transitions, typed relations. It lives in genome.toml
# ([kinds.<name>]) or genome/kinds/*.toml. Text is the source of truth: `dir` kinds keep one markdown file per
# entity, `jsonl` kinds one append-only event log. Any index is a cache (see the index module).

RESERVED_FIELDS = {"id", "kind", "state", "title"}
STRUCTURAL_KEYS = {"id", "kind", "state", "title"}  # front-matter keys every entity may carry: not fields, not errors
STORES = ("dir", "jsonl")
MUTABILITY = ("current", "amendable", "append-only", "immutable")
KIND_KEYS = {"path", "id", "store", "mutability", "fields", "states", "initial", "transitions", "evidence_on", "evidence_ref",
             "human_only", "quarantine", "retired_states", "relations", "description", "key_fields", "rules", "field_defaults"}
REL_KEYS = {"to", "inverse", "max", "min", "required_in", "taint", "graph", "symmetric", "default", "external_ns", "external"}
RULE_KEYS = {"code", "message", "severity", "if_present", "if_empty", "if_state_in", "if_eq",
             "then_present", "then_non_empty", "then_enum"}
EXT_NS_RE = re.compile(r"^[a-z][a-z0-9_-]*(?::[a-z][a-z0-9_-]*)*$")
EXT_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-\d{1,6}$")
WHERE_RE = re.compile(r"^\s*([A-Za-z_][\w.-]*)\s*(<=|>=|!=|=|<|>|~)\s*(.*?)\s*$")


def _as_list(val) -> list[str]:
    if val is None:
        return []
    if isinstance(val, str):
        return [val] if val else []
    if isinstance(val, list):
        return [str(x) for x in val]
    return [str(val)]


def parse_external_ref(ref: str) -> tuple[str, str] | None:
    """Parse `<repo_ns>:<ID>` (including multi-segment `service:foo:ID`) or return None."""
    if not isinstance(ref, str) or ":" not in ref:
        return None
    ns, _, eid = ref.rpartition(":")
    if not EXT_NS_RE.fullmatch(ns) or not EXT_ID_RE.fullmatch(eid):
        return None
    return ns, eid


def _external_namespaces(cfg: Cfg, rs: dict | None = None) -> set[str]:
    """Opt-in external namespaces allowed for relation targets."""
    ns: set[str] = set(_as_list(cfg.get("relations", "external_ns", [])))
    ext_map = cfg.get("relations", "external", {})
    if isinstance(ext_map, dict):
        ns.update(str(k) for k in ext_map.keys())
    elif ext_map is True:
        ns.add("*")
    if cfg.get("federation", "allow_external_refs") is True:
        ns.add("*")
    if rs:
        ns.update(_as_list(rs.get("external_ns")))
        if rs.get("external") is True:
            ns.add("*")
    return ns


def is_allowed_external_ref(cfg: Cfg, rs: dict | None, target: str) -> bool:
    """True only when `target` matches `<ns>:<ID>` AND opt-in external namespaces allow it."""
    parsed = parse_external_ref(target)
    if not parsed:
        return False
    allowed_ns = _external_namespaces(cfg, rs)
    if not allowed_ns:
        return False
    return "*" in allowed_ns or parsed[0] in allowed_ns


def _rule_problems(k: dict, e: dict, where: str) -> list[str]:
    """Evaluate declarative `[[kinds.<k>.rules]]` cross-field checks for one entity."""
    out: list[str] = []
    fields = e["fields"]
    for rule in k.get("rules") or []:
        if not isinstance(rule, dict):
            continue
        code = str(rule.get("code", "E512")).strip() or "E512"
        sev = str(rule.get("severity", "error")).lower()
        if sev == "warning" and not code.startswith(("W", "E")):
            code = "W" + code
        elif sev == "error" and not code.startswith(("E", "W")):
            code = "E" + code

        if_state_in = _as_list(rule.get("if_state_in"))
        if if_state_in and e["state"] not in if_state_in:
            continue
        if_present = _as_list(rule.get("if_present"))
        if any(fields.get(f) in (None, "") for f in if_present):
            continue
        if_empty = _as_list(rule.get("if_empty"))
        if any(fields.get(f) not in (None, "") for f in if_empty):
            continue
        if_eq = rule.get("if_eq") or {}
        if isinstance(if_eq, dict) and any(str(fields.get(f, "")) != str(v) for f, v in if_eq.items()):
            continue

        msg_tpl = str(rule.get("message", "")).strip()
        for f in _as_list(rule.get("then_present")):
            if f not in fields:
                msg = msg_tpl or f"{e['id']}.{f} must be present"
                out.append(f"{code} {where} {msg.format(id=e['id'], field=f, value=fields.get(f, ''))}")
        for f in _as_list(rule.get("then_non_empty")):
            if not str(fields.get(f, "") if fields.get(f) is not None else "").strip():
                msg = msg_tpl or f"{e['id']}.{f} must not be empty"
                out.append(f"{code} {where} {msg.format(id=e['id'], field=f, value=fields.get(f, ''))}")
        then_enum = rule.get("then_enum") or {}
        if isinstance(then_enum, dict):
            for f, allowed in then_enum.items():
                allowed_s = [str(x) for x in (allowed if isinstance(allowed, list) else [allowed])]
                cur = str(fields.get(f, "") if fields.get(f) is not None else "")
                if cur not in allowed_s:
                    msg = msg_tpl or f"{e['id']}.{f} must be one of {allowed_s} (got `{cur}`)"
                    out.append(f"{code} {where} {msg.format(id=e['id'], field=f, value=cur)}")
    return out


def kind_specs(cfg: Cfg) -> dict[str, dict]:
    """The declared kinds, each with its defaults filled in.

    A kind whose declaration CANNOT WORK is not handed out. Measured
    2026-11-05: `kind_dir()` read `k["path"]` with no guard, so a `[kinds.x]`
    block with no `path` made `graph`, `show`, `card`, `impact` and `place`
    die with a raw `KeyError: 'path'` traceback — while `lint` reported E501
    correctly and `doctor` reported `healthy: true`.

    A traceback is a failure of the TOOL, not of the repo, and the repo's
    mistake is already named by E501 (`path` is required). So the declaration is
    dropped here, and the reason is said ONCE on stderr — the commands then
    report "no such kind" instead of dying, and the linter still names E501.

    Dropping it is not hiding it: the kind never appears in `genome kinds`
    output, and the stderr line says which one and why. The alternative —
    handing out a kind that cannot be read — is what made the commands crash.
    """
    out = {}
    for name, k in cfg.kinds.items():
        if not isinstance(k.get("path"), str) or not k["path"]:
            # said once per process, not once per command
            if not getattr(cfg, "_kind_warned", False):
                print(f"genome: note: kind `{name}` is not usable — `path` is required, so it is "
                      f"skipped (run `genome lint` for E501)", file=sys.stderr)
                try:
                    cfg._kind_warned = True
                except AttributeError:
                    pass
            continue
        s = dict(k)
        s.setdefault("store", "dir")
        s.setdefault("mutability", "append-only" if s["store"] == "jsonl" else "current")
        s.setdefault("fields", {})
        s.setdefault("key_fields", [])
        s.setdefault("retired_states", [])
        s.setdefault("field_defaults", {})
        s.setdefault("relations", {})
        s["states"] = list(s.get("states", []))
        s.setdefault("initial", s["states"][0] if s["states"] else "")
        s["name"] = name
        out[name] = s
    return out


def kind_problems(cfg: Cfg) -> list[str]:
    """E501: a kind declaration that cannot work (checked before any entity is read).

    This reads the RAW declarations, not `kind_specs()`. Measured 2026-11-05:
    `kind_specs()` began skipping a kind that has no `path`, so that the
    commands would stop crashing on it — and because this function iterated
    `kind_specs()`, the linter stopped REPORTING it too. The fix for a crash
    must not silence the check that names the defect: E501 is the only place
    the operator is told what to fix.

    So the raw kinds are validated here, and `kind_specs()` is what the
    commands read.
    """
    out, specs = [], kind_specs(cfg)
    # the kinds `kind_specs` could not hand out are still checked: they are the
    # ones the operator most needs to be told about.
    for n, k in cfg.kinds.items():
        if n in specs:
            continue
        out.append(f"E501 kind `{n}`: `path` is required")
    for n, k in specs.items():
        def bad(msg):
            out.append(f"E501 kind `{n}`: {msg}")
        if set(k) - KIND_KEYS - {"name"}:
            bad(f"unknown key(s) {sorted(set(k) - KIND_KEYS - {'name'})} (known: {', '.join(sorted(KIND_KEYS))})")
        if not isinstance(k.get("path"), str) or not k["path"]:
            bad("`path` is required")
        elif not inside(k["path"]):
            bad("`path` must be a path inside the repo (no `..`, not absolute)")
        if "{n" not in str(k.get("id", "")):
            bad("`id` needs a counter, e.g. \"EN-{n:04}\"")
        if k["store"] not in STORES:
            bad(f"store must be one of {STORES}")
        if k["mutability"] not in MUTABILITY:
            bad(f"mutability must be one of {MUTABILITY}")
        st = set(k["states"])
        if k["states"] and k["initial"] not in st:
            bad(f"initial `{k['initial']}` is not one of its states")
        for key in ("evidence_on", "human_only"):
            if set(k.get(key, [])) - st:
                bad(f"{key} names states that do not exist: {sorted(set(k[key]) - st)}")
        for a, ts in k.get("transitions", {}).items():
            if a not in st or set(ts) - st:
                bad(f"transitions mention unknown states ({a} → {ts})")
        for f, spec in k["fields"].items():
            if f in RESERVED_FIELDS or f in k["relations"]:
                bad(f"field `{f}` clashes with a reserved name or a relation")
            elif field_error(str(spec), None, ignore_missing=True) == "spec":
                bad(f"field `{f}` has an unreadable type `{spec}`")
        for s_, spec in k.get("evidence_ref", {}).items():
            rk, _, cond = str(spec).partition("?")
            f_, _, vals = cond.partition("=")
            if s_ not in k.get("evidence_on", []) and s_ != k.get("quarantine"):
                bad(f"evidence_ref names `{s_}`, which does not take evidence (list it in evidence_on)")
            elif rk not in specs:
                bad(f"evidence_ref `{s_}` names unknown kind `{rk}`")
            elif cond and (not f_ or not vals or (f_ != "state" and f_ not in specs[rk]["fields"] and not (vals == "@self" and f_ in specs[rk]["relations"]))):
                bad(f"evidence_ref `{s_}`: `{spec}` should read kind, kind?field=a|b (field may be `state`) or kind?relation=@self")
        if k.get("quarantine") and k["quarantine"] not in st:
            bad(f"quarantine state `{k['quarantine']}` is not one of its states")
        key_fields = k.get("key_fields") or []
        for f in key_fields:
            if f not in k["fields"]:
                bad(f"`key_fields` names `{f}`, which is not a field of this kind (the check would silently never fire)")
        fd = k.get("field_defaults")
        if fd is not None and not isinstance(fd, dict):
            bad("`field_defaults` must be a table of field = value")
        else:
            for f, d in (fd or {}).items():
                if f not in k["fields"]:
                    bad(f"`field_defaults` names `{f}`, which is not a field of this kind")
                else:
                    err = field_error(str(k["fields"][f]), str(d).lower() if isinstance(d, bool) else str(d))
                    if err not in (None, "spec"):
                        bad(f"`field_defaults.{f}` default `{d}` does not satisfy `{k['fields'][f]}`")
        for r, rs in k["relations"].items():
            if not isinstance(rs, dict):
                bad(f"relation `{r}` must be a table, e.g. {{ to = \"kind\" }}")
                continue
            if set(rs) - REL_KEYS:
                bad(f"relation `{r}` has unknown keys {sorted(set(rs) - REL_KEYS)} (known: {', '.join(sorted(REL_KEYS))})")
            targets = [t for t in str(rs.get("to", "")).split("|") if t]
            has_ext_ns = bool(_external_namespaces(cfg, rs))
            for t in targets:
                if t != "*" and t not in specs and not has_ext_ns:
                    bad(f"relation `{r}` points at unknown kind `{t}`")
            for key in ("min", "max"):
                if key in rs and not (isinstance(rs[key], int) and rs[key] >= 0):
                    bad(f"relation `{r}`: {key} must be a whole number")
            if set(rs.get("required_in", [])) - st:
                bad(f"relation `{r}`: required_in names states that do not exist: {sorted(set(rs['required_in']) - st)}")
            if rs.get("taint"):
                if not k.get("quarantine"):
                    bad(f"relation `{r}` has `taint` but the kind declares no `quarantine` state to move into")
                known = {s for t in targets for s in (specs[t]["states"] if t in specs else [])}
                if "*" not in targets and set(rs["taint"]) - known:
                    bad(f"relation `{r}`: taint names states its targets do not have: {sorted(set(rs['taint']) - known)}")
            if "external_ns" in rs:
                if not isinstance(rs["external_ns"], list) or not all(isinstance(x, str) for x in rs["external_ns"]):
                    bad(f"relation `{r}`: `external_ns` must be a list of namespace strings")
            if "external" in rs and not isinstance(rs["external"], bool):
                bad(f"relation `{r}`: `external` must be a boolean")
        for idx, rule in enumerate(k.get("rules") or [], 1):
            if not isinstance(rule, dict):
                bad(f"rules[{idx}] must be a table")
                continue
            extra_rk = set(rule) - RULE_KEYS
            if extra_rk:
                bad(f"rules[{idx}] has unknown keys {sorted(extra_rk)} (known: {', '.join(sorted(RULE_KEYS))})")
            if not isinstance(rule.get("code"), str) or not rule["code"].strip():
                bad(f"rules[{idx}] requires a non-empty `code` string")
            sev = rule.get("severity", "error")
            if sev not in ("error", "warning"):
                bad(f"rules[{idx}]: severity must be 'error' or 'warning', got `{sev}`")
            for fkey in ("if_present", "if_empty", "then_present", "then_non_empty"):
                for fn in _as_list(rule.get(fkey)):
                    if fn not in k["fields"]:
                        bad(f"rules[{idx}].{fkey} names unknown field `{fn}`")
            for fkey in ("if_eq", "then_enum"):
                if fkey in rule:
                    if not isinstance(rule[fkey], dict):
                        bad(f"rules[{idx}].{fkey} must be a table mapping field -> value")
                    else:
                        for fn in rule[fkey]:
                            if fn not in k["fields"]:
                                bad(f"rules[{idx}].{fkey} names unknown field `{fn}`")
            if "if_state_in" in rule and st and set(_as_list(rule["if_state_in"])) - st:
                bad(f"rules[{idx}].if_state_in names unknown states: {sorted(set(_as_list(rule['if_state_in'])) - st)}")
    return out


def field_error(spec: str, value, ignore_missing: bool = False) -> str | None:
    """None when the value fits the field spec; 'spec' when the spec itself is unreadable; else a message.
    Specs: text · int[:lo..hi][@unit] · float[:lo..hi][@unit] · enum:a|b|c · enum:lo..hi · date · bool;
    a trailing `!` makes the field required. `@unit` is declarative metadata (validated, never stored)."""
    req = spec.endswith("!")
    base = spec.rstrip("!")
    typ, _, arg = base.partition(":")
    if typ not in ("text", "int", "float", "enum", "date", "bool") or (typ == "enum" and not arg):
        return "spec"
    if typ in ("int", "float"):
        rng, sep, unit = arg.partition("@")
        if sep and not re.fullmatch(r"[^\s|!@]+", unit):
            return "spec"
    if value in (None, ""):
        return None if ignore_missing or not req else "is required"
    v = str(value)
    if typ == "int" or (typ == "enum" and re.fullmatch(r"-?\d+\.\.-?\d+", arg)):
        if not re.fullmatch(r"-?\d+", v):
            return f"`{v}` is not an integer"
        m = re.fullmatch(r"(-?\d+)\.\.(-?\d+)", arg.partition("@")[0])
        if m and not int(m.group(1)) <= int(v) <= int(m.group(2)):
            return f"{v} is outside {arg.partition('@')[0]}"
    elif typ == "float":
        try:
            fv = float(v)
        except ValueError:
            return f"`{v}` is not a number"
        if not math.isfinite(fv):
            return f"`{v}` is not a finite number"
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\.\.(-?\d+(?:\.\d+)?)", arg.partition("@")[0])
        if m and not float(m.group(1)) <= fv <= float(m.group(2)):
            return f"{v} is outside {arg.partition('@')[0]}"
    elif typ == "enum" and v not in arg.split("|"):
        return f"`{v}` is not one of {arg}"
    elif typ == "date" and not re.fullmatch(r"\d{4}-\d\d-\d\d", v):
        return f"`{v}` is not a date (YYYY-MM-DD)"
    elif typ == "bool" and v not in ("true", "false"):
        return f"`{v}` is not true/false"
    return None


def id_regex(k: dict) -> re.Pattern:
    pre, post = re.split(r"\{n[^}]*\}", k["id"], maxsplit=1)
    return re.compile(re.escape(pre) + r"(\d+)" + re.escape(post))


def kind_dir(cfg: Cfg, k: dict) -> Path:
    return cfg.root / k["path"]


def _entity(k: dict, id_: str, state: str, title: str, fields: dict, rels: dict, history: list, path: Path, line: int = 0, body: str = "", extra: list | None = None) -> dict:
    return {"id": id_, "kind": k["name"], "state": state, "title": title, "fields": fields, "rels": rels,
            "history": history, "path": path, "line": line, "body": body, "extra": extra or []}


def inside(rel: str) -> bool:
    """A repo-relative path that stays in the repo: not absolute, no `..`."""
    return bool(rel) and not Path(rel).is_absolute() and ".." not in Path(rel).parts


def parse_dir_entity(k: dict, p: Path) -> dict | None:
    text = read(p)
    fm = frontmatter(text)
    if "id" not in fm or fm.get("kind") != k["name"]:
        return None
    rels = {r: [x.strip() for x in fm[r].split(",") if x.strip()] for r in k["relations"] if fm.get(r)}
    fields = {f: fm[f] for f in k["fields"] if f in fm}
    # An undeclared key is a typo the write paths validated against the kind, so it is an error, not data:
    # it must reach lint (E502) yet must never enter `fields`, or a re-write would re-quote and adopt it.
    extra = sorted(set(fm) - set(k["fields"]) - set(k["relations"]) - STRUCTURAL_KEYS)
    hist = [ln[2:] for ln in text.partition("\n## History")[2].splitlines() if ln.startswith("- ")]
    pre = text.partition("\n## History")[0]
    m = re.match(r"---\n.*?\n---\n", pre, re.S)
    body = re.sub(r"^\s*# .*\n", "", pre[m.end():] if m else pre, count=1).strip()
    return _entity(k, fm["id"], fm.get("state", ""), fm.get("title", ""), fields, rels, hist, p, 0, body, extra)


def fold_jsonl(k: dict, p: Path) -> tuple[dict[str, dict], list[str]]:
    ents: dict[str, dict] = {}
    bad: list[str] = []
    for n, ln in enumerate(read(p).splitlines() if p.is_file() else [], 1):
        if not ln.strip():
            continue
        try:
            ev = json.loads(ln)
            id_, op = ev["id"], ev["op"]
        except (ValueError, KeyError, TypeError):
            bad.append(f"E504 {p.name}:{n} not a JSON event with `id` and `op`")
            continue
        e = ents.get(id_)
        if op == "new":
            if e:
                bad.append(f"E504 {p.name}:{n} duplicate id {id_}")
                continue
            ents[id_] = _entity(k, id_, ev.get("state", k["initial"]), ev.get("title", ""), dict(ev.get("fields", {})),
                                {r: list(v) for r, v in ev.get("rels", {}).items()}, [f"{ev.get('ts', '')} created"], p, n, ev.get("body", ""))
        elif not e:
            bad.append(f"E505 {p.name}:{n} event `{op}` for unknown id {id_}")
        elif op == "move":
            e["history"].append(f"{ev.get('ts', '')} {e['state']} → {ev['state']}" + (f" · evidence: {ev['evidence']}" if ev.get("evidence") else "")
                                + (f" · by {ev['by']}" if ev.get("by") else ""))
            e["state"] = ev["state"]
        elif op == "set":
            e["fields"].update(ev.get("fields", {}))
        elif op in ("link", "unlink"):
            lst = e["rels"].setdefault(ev["rel"], [])
            if op == "link" and ev["to"] not in lst:
                lst.append(ev["to"])
            elif op == "unlink" and ev["to"] in lst:
                lst.remove(ev["to"])
    return ents, bad


def load_entities(cfg: Cfg) -> tuple[dict[str, dict], list[str]]:
    """Every entity of every kind, by id; plus read problems (E504 duplicate or unreadable)."""
    ents: dict[str, dict] = {}
    bad: list[str] = []
    for k in kind_specs(cfg).values():
        found: list[dict] = []
        if k["store"] == "jsonl":
            es, b = fold_jsonl(k, kind_dir(cfg, k))
            found, bad = found + list(es.values()), bad + b
        elif kind_dir(cfg, k).is_dir():
            for f in sorted(kind_dir(cfg, k).glob("*.md")):
                e = parse_dir_entity(k, f)
                if e:
                    found.append(e)
                elif f.name not in ("README.md", "INDEX.md"):
                    # A tombstone is a deliberate pointer the archive workflow leaves behind, so it
                    # carries no `id`/`kind` front-matter by design. It is not a malformed entity.
                    if TOMBSTONE.search(f.read_text(errors="replace")):
                        continue
                    bad.append(f"W501 {cfg.rel(f)} is in kind `{k['name']}`'s directory but has no `id` and `kind: {k['name']}` front-matter")
        for e in found:
            if e["id"] in ents:
                bad.append(f"E504 duplicate id {e['id']} ({cfg.rel(ents[e['id']]['path'])}, {cfg.rel(e['path'])})")
            else:
                ents[e["id"]] = e
    return ents, bad


def inverse_edges(cfg: Cfg, ents: dict[str, dict]) -> dict[str, list[tuple[str, str]]]:
    """id → [(inverse relation name, source id)]: edges are stored once, forward, and read both ways."""
    specs, out = kind_specs(cfg), {}
    for e in ents.values():
        for r, tos in e["rels"].items():
            rs = specs[e["kind"]]["relations"].get(r, {})
            inv = rs.get("inverse") or (r if rs.get("symmetric") else f"~{r}")
            for t in tos:
                out.setdefault(t, []).append((inv, e["id"]))
    return out


def relation_problems(k: dict, e: dict, ents: dict[str, dict], state: str, rels: dict | None = None) -> list[tuple[str, str]]:
    """(code, message) for E511 (a required relation missing) and E510 (an edge to a target in a taint state from an
    entity not in quarantine), judging entity `e` as if it were in `state`. Lint and `move` share this, so a step
    that lint would refuse is refused on write."""
    out, rels = [], e["rels"] if rels is None else rels
    for r, rs in k["relations"].items():
        need = int(rs.get("min", 0)) or (1 if state in rs.get("required_in", []) else 0)
        if len(rels.get(r, [])) < need:
            when = f" in state `{state}`" if not rs.get("min") else ""
            out.append(("E511", f"{e['id']}.{r} needs at least {need} target(s){when}: `genome link {e['id']} {r} <id>`"))
        if rs.get("taint") and state != k.get("quarantine"):
            for t in rels.get(r, []):
                if t in ents and ents[t]["state"] in rs["taint"]:
                    out.append(("E510", f"{e['id']}.{r} → {t} which is `{ents[t]['state']}`: "
                                        f"`genome move {e['id']} {k['quarantine']} --evidence {t}`, or unlink it"))
    return out


def taint_closure(specs: dict[str, dict], ents: dict[str, dict], e: dict,
                  seen: set[str] | None = None) -> list[str]:
    """W511: every entity transitively downstream of a tainted target, in one pass. `relation_problems`
    stays one hop by design (the next hop appears once the pointer is quarantined, each hop reviewed);
    this walks the whole closure so `genome close` can NAME the blast radius without mutating anything."""
    seen = set() if seen is None else seen
    out: list[str] = []
    k = specs.get(e["kind"])
    if k is None or e["state"] == k.get("quarantine"):
        return out  # already resolved to its quarantine state: the cascade was walked, nothing is live
    for r, rs in k["relations"].items():
        if not rs.get("taint"):
            continue
        for t in e["rels"].get(r, []):
            if t in seen or t not in ents:
                continue
            seen.add(t)
            if ents[t]["state"] in rs["taint"]:
                out.append(f"{e['id']}.{r} → {t} is `{ents[t]['state']}`")
            else:
                out += [f"{e['id']}.{r} → {t} → {x}" for x in taint_closure(specs, ents, ents[t], seen)]
    return out


def lint_kinds(cfg: Cfg) -> list[str]:
    """E501-E510 / W501-W502, W511-W512: schema-derived checks over every declared kind. W511 is transitive taint, W512 an unfalsifiable hypothesis."""
    out = kind_problems(cfg)
    if out:
        return out
    specs = kind_specs(cfg)
    ents, bad = load_entities(cfg)
    out += bad
    for v, vs in cfg.views.items():
        if vs.get("into") and not inside(str(vs["into"]).partition("#")[0]):
            out.append(f"E501 view `{v}`: `into` must be a path inside the repo")
    for e in ents.values():
        k, where = specs[e["kind"]], f"{cfg.rel(e['path'])}" + (f":{e['line']}" if e["line"] else "")
        if not id_regex(k).fullmatch(e["id"]):
            out.append(f"E504 {where} id {e['id']} does not match `{k['id']}`")
        if k["store"] == "dir" and not e["title"]:
            out.append(f"E502 {where} {e['id']}: title is required")
        for f, spec in k["fields"].items():
            err = field_error(str(spec), e["fields"].get(f))
            if err:
                out.append(f"E502 {where} {e['id']}.{f} {err}")
        for f in e.get("extra") or []:
            out.append(f"E502 {where} {e['id']}.{f} is not a field of kind `{k['name']}`")
        for f in set(e["fields"]) - set(k["fields"]):
            out.append(f"E502 {where} {e['id']}.{f} is not a field of kind `{k['name']}`")
        if k["states"] and e["state"] not in k["states"]:
            out.append(f"E503 {where} {e['id']}: state `{e['state']}` is not one of {k['states']}")
        out += _rule_problems(k, e, where)
        out += [f"{code} {where} {msg}" for code, msg in relation_problems(k, e, ents, e["state"])]
        for r, tos in e["rels"].items():
            rs = k["relations"].get(r)
            if rs is None:
                out.append(f"E506 {where} {e['id']}: unknown relation `{r}`")
                continue
            if rs.get("max") and len(tos) > int(rs["max"]):
                out.append(f"E507 {where} {e['id']}.{r} has {len(tos)} targets, the limit is {rs['max']}")
            allowed = [t for t in str(rs.get("to", "*")).split("|") if t]
            for t in tos:
                if t not in ents:
                    if is_allowed_external_ref(cfg, rs, t):
                        continue
                    out.append(f"E505 {where} {e['id']}.{r} → {t}: no such entity")
                elif "*" not in allowed and ents[t]["kind"] not in allowed:
                    out.append(f"E506 {where} {e['id']}.{r} → {t}: `{ents[t]['kind']}` is not one of {allowed}")
        for st in k.get("evidence_on", []):
            if e["state"] == st and not any(f"→ {st}" in h and "evidence:" in h for h in e["history"]):
                out.append(f"E509 {where} {e['id']} is `{st}` but its history names no evidence")
        if (k["name"] == "hypothesis" and e["state"] not in ("proposed", k.get("quarantine"))
                and e["state"] in k.get("states", [])):
            missing = [f for f in ("prediction", "test") if not str(e["fields"].get(f, "")).strip()]
            if missing:
                out.append(f"W512 {where} {e['id']} is `{e['state']}` without a {' or '.join(missing)}: "
                           f"a hypothesis past `proposed` must name what it predicts and how to test it")
        for st in k.get("human_only", []):
            if e["state"] == st and not any(f"→ {st}" in h and "by human:" in h for h in e["history"]):
                out.append(f"W502 {where} {e['id']} is `{st}`, a human-only state, with no human sign-off in its history")
    # A COMPOSITE KEY, for a kind that declares one. The `drive` kind stores a cell as two fields
    # (direction, scope) and its identity is their PAIR; nothing in the schema stops a second row
    # with the same pair, and without this check the cells degenerate into "a list of labels".
    # Ported 2026-12-05 from holon's vendored patch (commit 689f2c4): holon declared `key_fields`
    # on its `drive` kind and lint E501'd under the PATH kernel, which did not know the keys.
    for k in specs.values():
        key_fields = k.get("key_fields") or []
        if not key_fields:
            continue
        # RETIRED/SUPERSEDED ROWS DO NOT OCCUPY THE KEY. A duplicate that has been put away is the
        # system working: supersede, never delete. If a tombstone still held the pair, the only way
        # to clear the error would be to delete the row, which this pipeline forbids.
        # NB: a kind with `states = []` has initial "", which is a LIVE row, not a dead one.
        dead_states = set(k.get("retired_states") or [])
        if k.get("quarantine"):
            dead_states.add(k["quarantine"])
        seen: dict[tuple, str] = {}
        for e in ents.values():
            if e["kind"] != k["name"] or e["state"] in dead_states:
                continue
            key = tuple(str(e["fields"].get(f, "")) for f in key_fields)
            if not all(key):
                continue
            if key in seen:
                at = f"{cfg.rel(e['path'])}" + (f":{e['line']}" if e["line"] else "")
                out.append(f"E513 {at} {e['id']}: duplicate "
                           f"{'/'.join(key_fields)}={'/'.join(key)} — already held by {seen[key]}. "
                           f"A cell is the unit, so two rows for one pair makes the cell unnameable")
            else:
                seen[key] = e["id"]
    for k in specs.values():  # frozen kinds: the laws a table of contents only asserts
        path = kind_dir(cfg, k)
        if not path.exists() or not is_git(cfg):
            continue
        if k["mutability"] == "append-only" and k["store"] == "jsonl":
            # Only a removal that is STILL removed is a violation. An in-place rewrite later
            # repaired by restoring the original rows and appending the change as set ops is a
            # defect that was caught and fixed; keeping it in the error list forever means the
            # tree can never be green again after one such commit. So the test is whether the
            # log still CONTAINS the lines that commit removed.
            log = sh(cfg.root, "git", "log", "--numstat", "--format=%h", "--", k["path"])
            commits = []
            commit = None
            for ln in log.splitlines():
                if not ln.strip():
                    continue  # `git log --numstat` separates the hash from its rows with a blank line
                m = re.fullmatch(r"(\d+)\t(\d+)\t.*", ln)
                if not m:
                    commit = ln
                elif int(m.group(2)):
                    commits.append(commit)
            # A removal that a later commit repaired is closed, not permanent: the lines a
            # commit removed must be present in the log now, or the removal still stands.
            live = {l.strip() for l in path.read_text().splitlines()}
            for commit in commits:
                removed = {l.strip()[1:] for l in
                           sh(cfg.root, "git", "show", commit, "--", k["path"]).splitlines()
                           if l.strip().startswith("-{")}
                if any(r not in live for r in removed):
                    out.append(f"E508 {k['path']}: commit {commit} removed lines from an append-only log")
        elif k["mutability"] == "immutable" and k["store"] == "dir":
            for f in sorted(path.glob("*.md")):
                n = len(sh(cfg.root, "git", "log", "--format=%h", "--", cfg.rel(f)).split())
                if n > 1:
                    out.append(f"E508 {cfg.rel(f)} is immutable but was changed in {n} commits")
    for e in ents.values():  # W511: the full downstream closure, warning only
        for hit in taint_closure(specs, ents, e):
            out.append(f"W511 {cfg.rel(e['path'])} {hit}: transitive taint (reviewed per hop; see `genome impact`)")
    return out


# ---- commands

def next_entity_id(k: dict, ents: dict[str, dict], counters: dict | None = None) -> str:
    """The next free id. A batch passes `counters` so the scan over every id happens once per kind, not once per entity."""
    if counters is not None and k["name"] in counters:
        n = counters[k["name"]] + 1
    else:
        rx = id_regex(k)
        n = max([int(m.group(1)) for i in ents for m in [rx.fullmatch(i)] if m], default=0) + 1
    if counters is not None:
        counters[k["name"]] = n
    return k["id"].format(n=n)


def parse_sets(pairs: list[str] | None) -> dict[str, str]:
    out = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep:
            die(f"--set expects key=value, got `{p}`")
        out[k.strip()] = v.strip()
    return out


def entity_text(k: dict, e: dict, body: str = "") -> str:
    fm = {"id": e["id"], "kind": k["name"], "state": e["state"], "title": e["title"], **e["fields"],
          **{r: ", ".join(v) for r, v in e["rels"].items() if v}}
    head = "".join(f'{key}: "{yq(v)}"\n' for key, v in fm.items())
    hist = "".join(f"- {h}\n" for h in e["history"])
    return f"---\n{head}---\n\n# {e['title']}\n\n" + (body + "\n\n" if body else "") + f"## History\n\n{hist}"


def write_entity(cfg: Cfg, k: dict, e: dict) -> None:
    """Persist one entity: a dir kind rewrites its file (front-matter + history); a jsonl kind never calls this."""
    p = e["path"]
    old = read(p) if p.exists() else ""
    if old:
        fields = {"state": e["state"], **e["fields"], **{r: ", ".join(v) for r, v in e["rels"].items()}}
        text = set_front(old, {key: val for key, val in fields.items()})
        text = text.rstrip("\n") + "\n"
        marker = "## History"
        head = text.split(marker)[0].rstrip("\n") + "\n\n" if marker in text else text.rstrip("\n") + "\n\n"
        text = head + marker + "\n\n" + "".join(f"- {h}\n" for h in e["history"])
        atomic_write(p, text)
    else:
        atomic_write(p, entity_text(k, e))


def append_event(path: Path, ev: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps({"ts": now(), **ev}, ensure_ascii=False) + "\n")


def kind_of(cfg: Cfg, name: str) -> dict:
    specs = kind_specs(cfg)
    if name not in specs:
        die(f"no kind `{name}` — declared kinds: {', '.join(specs) or '(none)'}; declare one under [kinds.{name}] in genome.toml")
    probs = [p for p in kind_problems(cfg)]
    if probs:
        die("\n".join(probs))
    return specs[name]


def entity_of(cfg: Cfg, id_: str) -> tuple[dict, dict, dict[str, dict]]:
    ents, _ = load_entities(cfg)
    if id_ not in ents:
        die(f"no entity `{id_}`")
    return ents[id_], kind_specs(cfg)[ents[id_]["kind"]], ents


def human_check(k: dict, state: str, args) -> str:
    who = f"human:{args.human}" if args.human else args.agent or os.environ.get("GENOME_AGENT_ID", "agent")
    if state in k.get("human_only", []) and not args.human:
        die(f"`{state}` is human-only for kind `{k['name']}`: the operator runs `genome move <id> {state} --human <name>`", ERR)
    return who


def parse_links(pairs) -> dict[str, list[str]]:
    """`rel=ID` pairs (repeatable; `rel=A,B` for several), or a JSON object {rel: id | [ids]}."""
    out: dict[str, list[str]] = {}
    items = pairs.items() if isinstance(pairs, dict) else [p.partition("=")[::2] for p in pairs or []]
    for r, v in items:
        r = r.strip()
        if not r or not v:
            die(f"--link expects relation=ID, got `{r}={v}`")
        for t in (v if isinstance(v, list) else str(v).split(",")):
            if "=" in str(t):
                die(f"--link {r}={v}: `=` inside a value. Repeat the flag for each relation: --link {r}=A --link {str(t).partition('=')[0]}=B")
            if str(t).strip() and str(t).strip() not in out.setdefault(r, []):
                out[r].append(str(t).strip())
    return out


def draft_entity(cfg: Cfg, k: dict, ents: dict[str, dict], title: str, sets: dict, links: dict[str, list[str]], who: str, counters: dict | None = None, id_: str | None = None) -> dict:
    """Validate one new entity against its kind (fields, relation targets, cardinality, defaults) and give it an id.
    Raises SystemExit with the reason; writes nothing."""
    for f in sets:
        if f not in k["fields"]:
            die(f"`{f}` is not a field of `{k['name']}` (fields: {', '.join(k['fields']) or 'none'})")
    fd = k.get("field_defaults")
    if isinstance(fd, dict):  # creation-time defaults only; `genome set` writes what it is given
        for f, d in fd.items():
            sets.setdefault(f, str(d).lower() if isinstance(d, bool) else str(d))
    for f, spec in k["fields"].items():
        err = field_error(str(spec), sets.get(f))
        if err:
            die(f"{k['name']}.{f} {err}")
    if k["store"] == "dir" and not title:
        die(f"a title is required for `{k['name']}` (a directory kind)")
    for r, rs in k["relations"].items():
        if r not in links and rs.get("default"):
            links[r] = [rs["default"]]
    for r, tos in links.items():
        rs = k["relations"].get(r)
        if rs is None:
            die(f"`{k['name']}` has no relation `{r}` (relations: {', '.join(k['relations']) or 'none'})")
        allowed = [t for t in str(rs.get("to", "*")).split("|") if t]
        for t in tos:
            if t not in ents:
                if is_allowed_external_ref(cfg, rs, t):
                    continue
                die(f"{k['name']}.{r} → {t}: no such entity")
            if "*" not in allowed and ents[t]["kind"] not in allowed:
                die(f"{r} points at {allowed}, but {t} is `{ents[t]['kind']}`", ERR)
        if rs.get("max") and len(tos) > int(rs["max"]):
            die(f"{r} allows at most {rs['max']} target(s), got {len(tos)}", ERR)
    missing = [r for r, rs in k["relations"].items() if int(rs.get("min", 0)) > len(links.get(r, []))
               or (k["initial"] in rs.get("required_in", []) and not links.get(r))]
    if missing:
        die(f"`{k['name']}` needs " + ", ".join(f"--link {r}=<id>" + (f"×{k['relations'][r]['min']}" if int(k['relations'][r].get('min', 0)) > 1 else "")
                                              for r in missing), ERR)
    tainted = [m.split(": `genome")[0] for c, m in relation_problems(k, {"id": f"new {k['name']}"}, ents, k["initial"], links) if c == "E510"]
    if tainted:
        die("a new entity must not depend on a tainted target (quarantine state): " + "; ".join(tainted), ERR)
    id_ = id_ or next_entity_id(k, ents, counters)
    path = kind_dir(cfg, k) if k["store"] == "jsonl" else kind_dir(cfg, k) / f"{id_}-{slugify(title, 50)}.md"
    return _entity(k, id_, k["initial"], title or "", dict(sets), links,
                   [f"{now()} created · state {k['initial']} · by {who}"], path)


def persist_new(cfg: Cfg, k: dict, e: dict, body: str, who: str) -> None:
    if k["store"] == "jsonl":
        append_event(e["path"], {"id": e["id"], "op": "new", "state": e["state"], "title": e["title"], "fields": e["fields"],
                                 **({"rels": e["rels"]} if e["rels"] else {}), **({"body": body} if body else {}), "by": who})
    else:
        atomic_write(e["path"], entity_text(k, e, body))


def batch_lines(src: str, kind: str | None) -> list[dict]:
    text = sys.stdin.read() if src == "-" else read(Path(src)) if Path(src).is_file() else die(f"no batch file `{src}`")
    out = []
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip():
            continue
        try:
            d = json.loads(ln)
        except ValueError as ex:
            die(f"batch line {n}: not JSON ({ex})")
        if not isinstance(d, dict) or not (d.get("kind") or kind):
            die(f"batch line {n}: needs an object with `kind` (or pass the kind as the argument)")
        out.append({"n": n, "kind": d.get("kind") or kind, "title": d.get("title", ""), "set": d.get("set", {}),
                    "link": d.get("link", {}), "body": d.get("body", "")})
    return out


def cmd_new(args) -> None:
    """One entity (`new <kind> --title T --set k=v --link rel=ID`), or many from `--batch FILE|-` (JSON lines of
    {kind, title, set, link, body}; `@N` in a link names the entity made by batch line N). A batch is validated whole
    before anything is written: one bad line writes nothing."""
    cfg = find_cfg()
    who = args.agent or os.environ.get("GENOME_AGENT_ID", "agent")
    if args.batch:
        items = batch_lines(args.batch, args.kind)
    elif not args.kind:
        die("new needs a kind (or --batch FILE)")
    else:
        items = [{"n": 0, "kind": args.kind, "title": args.title or "", "set": parse_sets(args.set),
                  "link": args.link, "body": args.body or ""}]
    with Guarded(cfg.root / ".genome" / "entities"):
        ents, _ = load_entities(cfg)
        made, by_line, counters = [], {}, {}
        global DIE_PREFIX
        if args.batch:  # every line gets its id first, so `@N` may name a later line and a loop can close inside one batch
            for it in items:
                DIE_PREFIX = f"batch line {it['n']}: "
                k = kind_of(cfg, it["kind"])
                by_line[str(it["n"])] = i_ = next_entity_id(k, ents, counters)
                ents[i_] = _entity(k, i_, k["initial"], it["title"], {}, {}, [], None)  # a placeholder until its line is drafted
        for it in items:
            DIE_PREFIX = f"batch line {it['n']}: " if it["n"] else ""
            k = kind_of(cfg, it["kind"])
            links = parse_links(it["link"])
            own = by_line.get(str(it["n"]))
            if it["n"]:
                links = {r: [by_line.get(t[1:], t) if t.startswith("@") else t for t in tos] for r, tos in links.items()}
                bad = [t for tos in links.values() for t in tos if t.startswith("@")]
                if bad:
                    die(f"{bad[0]} names no line of this batch (lines are numbered from 1 over the input)")
                if own in [t for tos in links.values() for t in tos]:
                    die("a line cannot link to itself")
            sets = {f: str(v).lower() if isinstance(v, bool) else str(v) for f, v in it["set"].items()}
            e = draft_entity(cfg, k, ents, it["title"], sets, links, who, counters, id_=own)
            ents[e["id"]] = e
            made.append((k, e, it["body"]))
        DIE_PREFIX = ""
        for k, e, body in made:
            persist_new(cfg, k, e, body, who)
    if args.json:
        res = [{"id": e["id"], "kind": k["name"], "state": e["state"]} for k, e, _ in made]
        jprint(res if args.batch else res[0])
    else:
        for k, e, _ in made:
            print(f"{e['id']} created ({k['name']}{', ' + e['state'] if e['state'] else ''})")


def evidence_ref_problem(k: dict, state: str, ev: str, ents: dict[str, dict], me: str = "") -> str:
    """Why `ev` is not the kind of evidence this kind's `evidence_ref` demands for `state`, or "" when it is."""
    spec = k.get("evidence_ref", {}).get(state)
    if not spec:
        return ""
    rk, _, cond = str(spec).partition("?")
    f, _, vals = cond.partition("=")
    t = ents.get(ev)
    if t is None or t["kind"] != rk:
        return f"evidence for `{state}` must be the id of a `{rk}` entity" + (f" with {f}={vals}" if f else "")
    if vals == "@self":  # the evidence must itself point at the entity being moved (a red-team of *this* thesis)
        return "" if me in t["rels"].get(f, []) else f"evidence {ev} must have `{f}` pointing at {me}"
    have = t["state"] if f == "state" else t["fields"].get(f, "")
    if f and have not in vals.split("|"):
        return f"evidence {ev} has {f}={have or '(unset)'}; `{state}` needs {f}={vals}"
    return ""


def evidence_ok(cfg: Cfg, ev: str, ents: dict[str, dict]) -> bool:
    return ev.startswith(("commit:", "http://", "https://")) or (cfg.root / ev).exists() or ev in ents


def applied_sha_for(e: dict, cfg: Cfg, ents: dict) -> str:
    """The `applied_sha` value an entity captures when it moves to `applied`, or "".

    WHY THIS IS COMPUTED RATHER THAN ASKED FOR (toe plan G8, T47). `applied_sha` exists so a
    backpressure checker can tell a target that MOVED ON from one that was never in the gated
    state: the hash is `sha256("state: <state>")[:16]` of the state the gated target was in at
    application time. A capture the operator must remember to type is a capture that will be
    forgotten, and the first thing a forgotten capture does is silently disable the check it
    exists for. So the move path writes it, and only for a kind that DECLARES the field.

    The `gates` field names `kind.state` pairs (comma-separated); `applies_to` is a RELATION on
    the entity, arriving in e["rels"] as an already-split list. Returns "" when there is nothing
    to capture: no `gates`, no gated target that is a record, or no target currently in its
    gated state. An empty string is written as an absent field.
    """
    raw = e["fields"].get("gates", "")
    pairs = []
    for tok in raw.split(","):
        tok = tok.strip()
        if "." in tok:
            k, _, st = tok.partition(".")
            pairs.append((k.strip(), st.strip()))
    if not pairs:
        return ""

    targets = list(e["rels"].get("applies_to") or [])
    if not targets:
        return ""

    # `cfg.path()` resolves ROLES from [paths], not kind names - it raises KeyError on a kind.
    # The kind's own `path` in the schema is what locates its records, which is why this reads
    # the spec rather than the role map.
    where = {}
    for kind, _st in pairs:
        spec = kind_specs(cfg).get(kind)
        if not spec or not spec.get("path"):
            continue
        base = cfg.root / spec["path"]
        if not base.is_dir():
            continue
        for f in sorted(base.glob("*.md")):
            txt = read(f)
            m = re.search(r"^---\n(.*?)\n---", txt, re.S)
            if not m:
                continue
            fm = m.group(1)
            rid = (re.search(r'^id:\s*"?([^"\n]+)"?', fm, re.M) or [None, None])[1]
            st = (re.search(r'^state:\s*"?([^"\n]+)"?', fm, re.M) or [None, None])[1]
            if rid:
                where[rid.strip()] = (kind, (st or "").strip())

    states = []
    for kind, gated in pairs:
        for rid in targets:
            hit = where.get(rid)
            if hit and hit[0] == kind and hit[1] == gated:
                states.append(gated)
    if not states:
        return ""
    return hashlib.sha256(("state: " + states[0]).encode()).hexdigest()[:16]


def cmd_move(args) -> None:
    """move <id>[,<id>…] <state>: every id is checked before any is moved."""
    cfg = find_cfg()
    specs, (ents, _) = kind_specs(cfg), load_entities(cfg)
    plan = []
    for id_ in [i for i in args.id.split(",") if i]:
        if id_ not in ents:
            die(f"no entity `{id_}`")
        e = ents[id_]
        k = specs[e["kind"]]
        if k["states"] and args.state not in k["states"]:
            die(f"`{args.state}` is not a state of `{k['name']}` ({', '.join(k['states'])})")
        allowed = k.get("transitions", {})
        exit_ = args.state == k.get("quarantine")  # quarantine is reachable from anywhere, with the tainting id as evidence
        if allowed and not exit_ and args.state not in allowed.get(e["state"], []):
            die(f"{e['id']}: {e['state']} → {args.state} is not allowed; from `{e['state']}` you may go to {allowed.get(e['state'], []) or 'nowhere (terminal)'}", ERR)
        if args.state in k.get("evidence_on", []) or exit_:
            if not args.evidence:
                die(f"{e['id']} → {args.state} needs --evidence <existing path | entity id | commit:<sha> | URL>")
            if not evidence_ok(cfg, args.evidence, ents):
                die(f"evidence is not an existing path, entity id, commit:<sha> or URL: {args.evidence}")
            why = evidence_ref_problem(k, args.state, args.evidence, ents, e["id"])
            if why:
                die(f"{e['id']} → {args.state} is refused: {why}", ERR)
        probs = relation_problems(k, e, ents, args.state)
        if probs:
            die(f"{e['id']} → {args.state} is refused: " + "; ".join(m for _, m in probs), ERR)
        plan.append((e, k, human_check(k, args.state, args)))
    for e, k, who in plan:
        entry = f"{now()} {e['state']} → {args.state}" + (f" · evidence: {args.evidence}" if args.evidence else "") + f" · by {who}"
        with Guarded(e["path"]):
            if k["store"] == "jsonl":
                append_event(e["path"], {"id": e["id"], "op": "move", "state": args.state, "evidence": args.evidence or "", "by": who})
            else:
                cur = parse_dir_entity(k, e["path"])
                cur["state"], cur["history"] = args.state, cur["history"] + [entry]
                # G8/T47: capture the gated target state at the moment an entity is applied, so a
                # backpressure checker can later tell "moved on" from "never was". Only on the
                # applied transition, and only for a kind that declares `applied_sha`.
                if args.state == "applied" and "applied_sha" in k["fields"]:
                    sha = applied_sha_for(cur, cfg, ents)
                    if sha:
                        cur["fields"]["applied_sha"] = sha
                    else:
                        cur["fields"].pop("applied_sha", None)
                elif "applied_sha" in cur["fields"] and args.state != "applied":
                    # Leaving `applied` gives up the capture: the hash described a moment that has
                    # passed, and keeping it would make a re-opened entity look applied.
                    cur["fields"].pop("applied_sha", None)
                write_entity(cfg, k, cur)
        print(f"{e['id']}: → {args.state}")


def cmd_link(args, undo: bool = False) -> None:
    """link <a> <relation> <b>[,<b>…]: every target is checked before any edge is written."""
    cfg = find_cfg()
    e, k, ents = entity_of(cfg, args.a)
    rs = k["relations"].get(args.rel)
    if rs is None:
        die(f"`{k['name']}` has no relation `{args.rel}` (relations: {', '.join(k['relations']) or 'none'})")
    targets = list(dict.fromkeys(t for t in args.b.split(",") if t))
    missing = [t for t in targets if t not in ents and not (undo or is_allowed_external_ref(cfg, rs, t))]
    if missing:
        die(f"no entity `{missing[0]}`")
    allowed = [t for t in str(rs.get("to", "*")).split("|") if t]
    cur, changed = list(e["rels"].get(args.rel, [])), []
    # `--replace` re-points a saturated relation in one guarded step. Without it a max=1 relation
    # is a trap: the old target cannot be unlinked (E511 still needs `min`), and the new one cannot
    # be linked (max is already taken), so a wrong `cites` could only be fixed by hand-editing the
    # op-log. The unlink is queued here and written by `add_edge` only after every check passes.
    dropped = []
    if getattr(args, "replace", False) and rs.get("max") and len(cur) >= int(rs["max"]):
        for t in cur:
            if t not in targets:
                dropped.append(t)
    for b in targets:
        if not undo and b in ents and "*" not in allowed and ents[b]["kind"] not in allowed:
            die(f"{args.rel} points at {allowed}, but {b} is `{ents[b]['kind']}`", ERR)
        if not undo and b in ents and rs.get("symmetric") and args.a in ents[b]["rels"].get(args.rel, []):
            print(f"{args.a} {args.rel} {b} already holds ({b} → {args.a}; `{args.rel}` is symmetric)")
        elif undo and b in cur:
            cur.remove(b)
            changed.append(b)
        elif not undo and b not in cur:
            # Dropped targets already freed their slot, so the saturation test counts the slot the
            # new target will occupy, not the ones the drop is about to vacate.
            free = int(rs["max"]) - len(dropped) if rs.get("max") else None
            if free is not None and len(cur) >= free:
                if not dropped:
                    die(f"{args.rel} allows at most {rs['max']} target(s) and {args.a} has {len(cur)} "
                        f"(use --replace to re-point an existing target)", ERR)
            cur.append(b)
            changed.append(b)
    # A dropped target is validated in its absence: the check that refuses the change is
    # relation_problems against the target set that would exist afterwards, not the one before.
    # Validated against the target set that exists AFTER the change: a swap removes the old
    # target, so check-copy without the dropped ones, or E511 refuses the re-point it enables.
    # `cur` is the post-loop target list: undo removals are already out of it, and --replace
    # drops are still in it (they are unlinked only after every check passes), so exclude them
    # here or E511 refuses the re-point it enables.
    after = [b for b in cur if b not in dropped]
    probs = relation_problems(k, e, ents, e["state"], {**e["rels"], args.rel: after})
    if undo:
        gone = [m for c, m in probs if c == "E511" and f"{args.a}.{args.rel} " in m]
        if gone:
            die("cannot unlink: " + "; ".join(gone), ERR)
    else:
        tainted = [m.split(": `genome")[0] for c, m in probs if c == "E510" and any(f"→ {b} " in m for b in changed)]
        if tainted:
            die("cannot link: " + "; ".join(tainted) + f" (a tainted target is linked only from a `{k.get('quarantine')}` entity)", ERR)
    for b in dropped:
        add_edge(cfg, k, e, args.rel, b, True)
        print(f"{args.a} {args.rel} -/-> {b}  (replaced)")
    for b in changed:
        add_edge(cfg, k, e, args.rel, b, undo)
        print(f"{args.a} {args.rel} {'-/->' if undo else '->'} {b}")


def add_edge(cfg: Cfg, k: dict, e: dict, rel: str, to: str, undo: bool = False) -> None:
    with Guarded(e["path"]):
        if k["store"] == "jsonl":
            append_event(e["path"], {"id": e["id"], "op": "unlink" if undo else "link", "rel": rel, "to": to})
        else:
            cur = parse_dir_entity(k, e["path"])
            lst = cur["rels"].setdefault(rel, [])
            if undo and to in lst:
                lst.remove(to)
            elif not undo and to not in lst:
                lst.append(to)
            write_entity(cfg, k, cur)


def cmd_set(args) -> None:
    """set <id> --set field=value …: typed field updates, recorded in History (dir) or as a `set` event (jsonl)."""
    cfg = find_cfg()
    e, k, _ = entity_of(cfg, args.id)
    if k["mutability"] == "immutable":
        die(f"`{k['name']}` is immutable: supersede {e['id']} with a new entity instead", ERR)
    sets = parse_sets(args.set)
    if not sets:
        die("set needs at least one --set field=value")
    for f, v in sets.items():
        if f not in k["fields"]:
            die(f"`{f}` is not a field of `{k['name']}` (fields: {', '.join(k['fields']) or 'none'})")
        err = field_error(str(k["fields"][f]), v)
        if err:
            die(f"{f} {err}")
    who = args.agent or os.environ.get("GENOME_AGENT_ID", "agent")
    with Guarded(e["path"]):
        if k["store"] == "jsonl":
            append_event(e["path"], {"id": e["id"], "op": "set", "fields": sets, "by": who})
        else:
            cur = parse_dir_entity(k, e["path"])
            cur["fields"].update(sets)
            cur["history"].append(f"{now()} set {', '.join(sets)} · by {who}")
            write_entity(cfg, k, cur)
    print(f"{e['id']}: set {', '.join(f'{f}={v}' for f, v in sets.items())}")


def cmd_show(args) -> None:
    """show <id>[,<id>…]: one call reads several entities (fields, relations both ways, recent history)."""
    cfg = find_cfg()
    ents, _ = load_entities(cfg)
    invs = inverse_edges(cfg, ents)
    ids = [i for i in args.id.split(",") if i]
    missing = [i for i in ids if i not in ents]
    if missing:
        die(f"no entity `{missing[0]}`" + (f" (and {len(missing) - 1} more)" if len(missing) > 1 else ""))
    docs = []
    for id_ in ids:
        e, inv = ents[id_], invs.get(id_, [])
        if args.json:
            docs.append({"id": e["id"], "kind": e["kind"], "state": e["state"], "title": e["title"], "fields": e["fields"],
                         "relations": e["rels"], "inverse": [{"rel": r, "from": s} for r, s in inv], "history": e["history"],
                         **({"body": e["body"]} if e["body"] else {}), "path": cfg.rel(e["path"])})
            continue
        if docs:
            print()
        docs.append(e)
        print(f"{e['id']}  {e['kind']}  [{e['state']}]  {e['title']}")
        for f, v in e["fields"].items():
            print(f"  {f}: {v}")
        for r, tos in e["rels"].items():
            # PEP 701 (3.12+) permits a same-quote f-string nest; the 3.11 floor does
            # not, so the join is spelled out — output is byte-identical to the
            # one-liner. Upstreamed from holon's vendored_cli_patch (py311-fstring).
            names = ", ".join(
                f"{t} ({ents[t]['title'] or ents[t]['kind']})" if t in ents else t + " (missing)"
                for t in tos)
            print(f"  {r} → {names}")
        for r, sid in inv:
            print(f"  {r} ← {sid} ({ents[sid]['title'] or ents[sid]['kind']})")
        if e["body"]:
            lines = e["body"].splitlines()
            print("  | " + "\n  | ".join(lines[:30]) + (f"\n  | … {len(lines) - 30} more line(s) in the file" if len(lines) > 30 else ""))
        for h in e["history"][-5:]:
            print(f"  · {h}")
        print(f"  {cfg.rel(e['path'])}" + (f":{e['line']}" if e["line"] else ""))
    if args.json:
        jprint(docs[0] if len(docs) == 1 else docs)


def entity_value(e: dict, key: str) -> str:
    return {"id": e["id"], "kind": e["kind"], "state": e["state"], "title": e["title"]}.get(key, e["fields"].get(key, ""))


def matches(e: dict, conds: list[str]) -> bool:
    for c in conds or []:
        m = WHERE_RE.match(c)
        if not m:
            die(f"cannot read the condition `{c}` — use `field op value` with op one of = != < > <= >= ~")
        key, op, want = m.groups()
        have = entity_value(e, key)
        if op == "~":
            ok = want.lower() in have.lower()
        else:
            try:
                a, b = float(have), float(want)
            except ValueError:
                a, b = have, want
            ok = {"=": a == b, "!=": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op] if have != "" or op == "!=" else False
        if not ok:
            return False
    return True


def find_entities(cfg: Cfg, kind: str | None, conds: list[str], state: str | None = None) -> list[dict]:
    ents, _ = load_entities(cfg)
    return [e for e in ents.values() if (not kind or e["kind"] == kind) and (not state or e["state"] == state) and matches(e, conds)]


def cmd_find(args) -> None:
    cfg = find_cfg()
    kind_of(cfg, args.kind)
    hits = find_entities(cfg, args.kind, args.where, args.state)[:args.limit]
    if args.json:
        jprint([{"id": e["id"], "state": e["state"], "title": e["title"], "fields": e["fields"]} for e in hits])
        return
    for e in hits:
        extra = " ".join(f"{f}={v}" for f, v in e["fields"].items())[:70]
        print(f"{e['id']:12} {e['state']:12} {e['title'][:50]:50} {extra}")
    print(f"{len(hits)} {args.kind}")


def cmd_kinds(args) -> None:
    """The declared kinds and their record counts, from the tool's own loader.

    Ported upstream 2026-12 from toe's vendored patch (G10). kind_specs() is the
    loader: blueprints deep-merge in name order, genome.toml merges last and wins —
    printing its keys means prose counts and tool counts cannot diverge. Counts come
    from load_entities (NOT toe's count_kind file-count): a jsonl kind is ONE file
    holding N records, and geroscience's ray_node is exactly that case."""
    cfg = find_cfg()
    specs = kind_specs(cfg)
    if args.json:
        ents, _ = load_entities(cfg)
        jprint([{"kind": k, "records": sum(1 for e in ents.values() if e["kind"] == k),
                 "id": specs[k].get("id", "")} for k in sorted(specs)])
        return
    if not specs:
        print("no kinds declared (declare one under [kinds.<name>] in genome.toml)")
        return
    ents, _ = load_entities(cfg)
    counts = {}
    for e in ents.values():
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    width = max(len(k) for k in specs)
    total = 0
    for k in sorted(specs):
        n = counts.get(k, 0)
        total += n
        print(f"{k:<{width}}  {n:>5}  {specs[k].get('id', '')}")
    print(f"{len(specs)} kinds, {total} records")


def _first_sentence(text: str, limit: int = 160) -> str:
    """The first sentence of a statement, clamped to `limit` characters.

    WHY A SENTENCE AND NOT A WORD COUNT. A claim's opening clause carries its subject, which is
    what a reader needs to recognise it; the rest is derivation and qualification. Truncating at
    a word boundary cuts mid-qualifier, which reads as a different claim.

    HOW THE BOUNDARY IS CHOSEN. The first `. ` after a reasonable length. A `;` or `,` is not
    a sentence end: `H_n(t) = (1/7^7 \\sum ...; the set-point is ...` is one claim, not two.

    WHY IT IS ALSO CLAMPED. Sentence-finding alone is not enough: a claim whose statement is one
    long sentence with no internal `. ` would return whole and one line would cost more than the
    five records either side of it. The clamp is what bounds the digest; the full statement stays
    one `genome show <id>` away, which is the point of the digest.
    """
    s = " ".join((text or "").split())
    if len(s) <= limit:
        return s
    # The sentence must not only START past the floor, it must also END inside the clamp: a
    # sentence that opens at char 53 and closes at char 240 is one long sentence, and returning
    # it whole is what let a single claim cost 241 characters before this check existed.
    cut = s.find(". ", limit // 3)
    if 0 < cut <= limit:
        return s[:cut + 1]
    cut = s.rfind(" ", 0, limit)
    return (s[:cut] if cut > 0 else s[:limit]) + " ..."


def cmd_overview(args) -> None:
    """A derived, call-time digest of the record set: one line per record, nothing committed.

    WHY THIS IS DERIVED AND NOT A FIELD (toe plan 2026-11-23 addendum 9, P4). An authored
    per-record `summary` DUPLICATES what a claim already carries, CANNOT BE GATED (a formal
    claim shares almost no words with its prose, so any threshold loose enough to pass formal
    claims also passes drifted ones), and is ungated prose that drifts — the exact defect class
    behind every failure in this repo's history. Derived at call time, this digest cannot go
    stale and needs no gate.

    HOW IT IS GROUPED. Records are grouped by the section they sit in (`in_section`), which is
    the corpus's own spine, and a record with no section is grouped under its own kind. The
    grouping is the useful axis because it is what a reader asks first — what does this section
    contain — and it is what `genome ask` resolves to.
    """
    cfg = find_cfg()
    ents, bad = load_entities(cfg)
    if bad and not args.json:
        for m in bad[:5]:
            print(f"note: {m}")
    groups: dict[str, list[dict]] = {}
    kind_order: dict[str, int] = {}
    for e in sorted(ents.values(), key=lambda x: x["id"]):
        sec = ",".join(e["rels"].get("in_section") or []) or e["kind"]
        groups.setdefault(sec, []).append(e)
        kind_order[e["kind"]] = len(kind_order)
    if args.json:
        out = []
        for sec in sorted(groups):
            out.append({"group": sec,
                        "records": [{"id": e["id"], "state": e["state"], "title": e["title"],
                                     "digest": _first_sentence(e["fields"].get("statement", "")
                                                              or e["fields"].get("summary", "")
                                                              or e["title"])} for e in groups[sec]]})
        jprint(out)
        return
    # Warm surface first: the counts a reader needs before reading any line, and the kind each
    # group's records come from — because `in_section` mixes kinds, and a reader needs to know
    # which authority the line rests on.
    for sec in sorted(groups):
        rows_ = groups[sec]
        kinds = ",".join(sorted({e["kind"] for e in rows_},
                                 key=lambda k: kind_order.get(k, 99)))
        print(f"\n## {sec}")
        print(f"   {len(rows_)} record(s) - kinds: {kinds}")
        for e in rows_:
            one = _first_sentence(e["fields"].get("statement", "") or
                                  e["fields"].get("summary", "") or e["title"])
            print(f"   {e['id']:10} {e['state']:11} {one}")


def view_hits(cfg: Cfg, v: dict) -> list[dict]:
    hits = find_entities(cfg, v.get("kind"), v.get("where", []), v.get("state"))
    sort = v.get("sort", "id")
    hits.sort(key=lambda e: entity_value(e, sort.lstrip("-")), reverse=sort.startswith("-"))
    return hits


def wake_views(cfg: Cfg) -> list[str]:
    """`wake = true` views: a blueprint's work queue, 5 rows each, so orientation needs no further call.

    A view's filter is a decision about what belongs in a queue, and a count taken through a filter
    reads as a count of the kind. `unlifted-bridges` is the worked case (toe plan addendum 5, A4;
    T38): it filters `direction=inward`, so `wake` printed "6" while eight bridges exist and the two
    it omits are structurally invisible - the explanation lived in the schema, 200 lines from the
    line that printed the number. So a view that leaves records behind says how many, by comparing
    its own hits against the kind's whole record set. The number is derived from the view and the
    store, so it cannot go stale, and a view with no filter has nothing to report.
    """
    out, empty = [], []
    for name, v in cfg.views.items():
        if v.get("wake") and not v.get("group_count"):
            hits = view_hits(cfg, v)
            if hits:
                out.append(f"- {name}: {len(hits)}")
                out += [f"    {e['id']} [{e['state']}] {e['title'][:70]}" for e in hits[:5]]
                # How many of this kind the view's own predicate leaves out. Only meaningful when
                # the view filters: an unfiltered view is the whole set and the line would be 0.
                if v.get("where") or v.get("state"):
                    # No filter = the kind's whole record set, from the same finder the view uses.
                    allrecs = find_entities(cfg, v.get("kind"), [], None)
                    left = len(allrecs) - len(hits)
                    if left > 0:
                        out.append(f"    ({left} more {v.get('kind')} record(s) exist outside this "
                                   f"view's filter - run `genome view {name}` after widening it, or "
                                   f"`genome find {v.get('kind')}` for all)")
            else:
                empty.append(name)
    return out + ([f"- empty: {', '.join(empty)}"] if empty else [])


def render_view(cfg: Cfg, v: dict) -> str:
    hits = view_hits(cfg, v)
    cols = v.get("columns", ["id", "state", "title"])
    if v.get("group_count"):  # a generated count per state: numbers are never hand-written
        counts: dict[str, int] = {}
        for e in hits:
            counts[e["state"]] = counts.get(e["state"], 0) + 1
        return "| state | count |\n|---|---|\n" + "".join(f"| {s} | {n} |\n" for s, n in counts.items()) + f"| **total** | {len(hits)} |\n"
    body = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    for e in hits[:int(v.get("limit", 200))]:
        body += "| " + " | ".join(entity_value(e, c).replace("|", "\\|") for c in cols) + " |\n"
    return body


def emitted_zone_slots(cfg: Cfg) -> dict[str, set[str]]:
    """{file: zone names} every emitter writes, so a zone left behind by a removed view is visible.

    A zone with no emitter is orphaned: `emit` never rewrites it, the stale-zone lint never
    compares it, and E006 only sees a sha mismatch. The round-5 audit told the KB to drop a view
    and the definition was dropped while its empty zone kept sitting in the generated doc, and
    no gate said a word.
    """
    out: dict[str, set[str]] = {}
    for name, v in cfg.views.items():
        target = v.get("into")
        if not target:
            continue
        path, _, zone = str(target).partition("#")
        out.setdefault(path, set()).add(zone or name)
    # `genome outline` writes its own zones (`stack`, and `gate` when opted in) into the same
    # files — they are emitters too, or every AGENTS.md reads as one big orphan.
    for t in outline_targets(cfg):
        slots = out.setdefault(t, set())
        slots.add(OUTLINE_ZONE)
        if gate_zone_on(cfg, t):
            slots.add(GATE_ZONE)
    return out


def drop_orphan_zones(cfg: Cfg) -> list[str]:
    """Remove generated zones whose view is no longer declared. Returns the `file#zone` removed.

    Class R: the zone is derived, so removing it cannot lose information the live schema still
    declares. A hand-written zone has no emitter at all, so the same membership test that finds it
    would also delete it — which would destroy work. Distinguishing them by sha cannot work
    (`zone_sha` is content-derived, and a correctly-computed sha says nothing about who wrote it).
    What DOES hold for a derived zone: nothing else in the live schema writes it. So an orphan a
    declared emitter never wrote is dropped, and one whose sha does not match its body is left in
    place for `orphan_zones` to report instead — that mismatch is the one observable sign of a
    hand edit, and E006 already owns that finding.
    """
    slots = emitted_zone_slots(cfg)
    gone = []
    for path, keep in slots.items():
        fp = cfg.root / path
        if not fp.is_file():
            continue
        text = read(fp)
        new = text
        for m in list(ZONE_RE.finditer(new)):
            if m.group(1) in keep:
                continue
            # a zone whose recorded sha does not match its body was hand-edited: E006 owns it.
            # Deleting it would destroy the edit, so report (orphan_zones) rather than remove.
            if zone_sha(m.group(3)) != m.group(2):
                continue
            gone.append(f"{path}#{m.group(1)}")
            new = new[:m.start()] + new[m.end():]
        if new != text:
            new = re.sub(r"\n{3,}(?=<!-- genome:zone)", "\n\n", new.lstrip("\n"))
            atomic_write(fp, new)
    return gone


def orphan_zones(cfg: Cfg) -> list[str]:
    """Zones in a generated file that no live emitter writes (class R: `genome emit` drops them).

    Membership only. A sha comparison is NOT a hand-written test: a zone with a correctly computed
    sha is still only derived if a live emitter claims it. Whether deleting a specific zone is
    safe belongs in `drop_orphan_zones`, which can see the zone and refuse; here the answer is the
    fact itself.
    """
    slots = emitted_zone_slots(cfg)
    out = []
    for path, keep in slots.items():
        fp = cfg.root / path
        if not fp.is_file():
            continue
        for name, _ in zones(read(fp)).items():
            if name not in keep:
                out.append(f"{path}#{name}")
    return out


def emit_views(cfg: Cfg) -> list[str]:
    changed = []
    for name, v in cfg.views.items():
        target = v.get("into")
        if not target:
            continue
        if not inside(str(target).partition("#")[0]):
            die(f"view `{name}`: into = `{target}` leaves the repo")
        path, _, zone = target.partition("#")
        if write_zone(cfg.root / path, zone or name, render_view(cfg, v)) and path not in changed:
            changed.append(path)
    return changed


def cmd_view(args) -> None:
    cfg = find_cfg()
    if args.name not in cfg.views:
        die(f"no view `{args.name}` — declared: {', '.join(cfg.views) or '(none)'}; declare [views.{args.name}] in genome.toml")
    print(render_view(cfg, cfg.views[args.name]), end="")
