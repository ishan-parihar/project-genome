# ---------------------------------------------------------------- domains: declarative domain packs (kernel v2, SA4 §6)
#
# `[domains]` is a closed config section (CONFIG_KEYS["domains"] = packs,
# extra_dirs) presence-gated exactly like [layout]: the section opts the repo
# into the module, `enabled = false` declares it silently, and E017 owns key
# checking. A PACK is a declarative TOML document — schema 1, frozen in SA4
# §6.1 — that suggests [layout]/[structure]/[receipts]/[trust]/[docs]/[memory]
# defaults. Merge semantics (frozen): effective config =
# `defaults < pack < genome.toml` per key, deep-merged; packs can only
# SUGGEST, never override explicit repo keys. `ignore_globs` is the one
# additive exception: a denylist unions across packs and the repo (E322
# spirit — a repo must be able to add ignores without restating the pack's).
#
# Pack sources, lowest to highest precedence (a later source's same-named
# pack wins):
#   1. DOMAINS        — embedded by scripts/build.py from domains/*.toml, so a
#                       vendored scripts/genome carries its packs (D1)
#   2. [domains] extra_dirs — repo-declared pack dirs (each must hold *.toml)
#   3. <root>/domains/     — repo-local packs beside genome.toml
#   4. $GENOME_DOMAINS_DIR — operator override dir
#   5. ./domains/          — cwd-local packs (a scratch repo needs no config)
# Every dir source is read via layout_loads — parsed, NEVER executed.
#
# `genome domains list|show|detect|apply|validate` is the whole surface.
# `apply` is dry-run by default; `--write` performs a comment-safe merge into
# genome.toml (verify-parse before atomic_write, same discipline as
# `genome layout allow`). Lint reports E336 — the only code this module mints
# (SA4 §7.3): unknown/unparsable/invalid-schema pack findings.
#
# detect probes are filename/glob matches only — no execution, no shell. A
# probe may conjoin with `&` (ALL conjuncts must hit): ts-web's
# `"package.json&tsconfig*.json"` encodes §6.4's "package.json plus
# tsconfig*.json present" inside the frozen list-of-strings schema.

_DOMAIN_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_DOMAIN_BANK_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

# The frozen §6.1 schema, as an allowed-key table per section. Tight on
# purpose: a pack key the kernel does not understand is E336, not a silent
# no-op — same rule E017 applies to genome.toml.
_PACK_KEYS = {
    "": {"schema", "name", "version", "description", "detect"},
    "layout": {"kind", "allowed_top_dirs", "allowed_top_files",
               "allowed_nested_globs", "ignore_globs"},
    "structure": {"kind", "manifest", "units"},
    "receipts": {"gate_cmd", "audit_cmd", "replicate_cmd"},
    "trust": {"zero_sorry", "prereg_required", "edition_hash_required",
              "commentary_globs"},
    "docs": {"required"},
    "memory": {"bank_suffix"},
}

# §3.1.2's structure-kind vocabulary — duplicated here (not imported) because
# the vocab is frozen in the spec and WP-3's module owns the readers, not the
# list. `auto` is the genome.toml-side spelling; packs never write it.
_DOMAIN_STRUCTURE_KINDS = frozenset(
    {"auto", "rust", "python", "ts", "lean", "empirical", "corpus", "kb", "mixed"})


def _domain_str_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _domain_probe_problem(probe) -> str | None:
    """Why a detect probe is not a safe filename/glob match, or None."""
    if not isinstance(probe, str) or not probe.strip():
        return "empty probe"
    for part in probe.split("&"):
        part = part.strip()
        if not part:
            return "empty conjunct"
        if part.startswith(("/", "~", "\\")):
            return "absolute probes are not allowed"
        if any(c.isspace() for c in part):
            return "whitespace is not allowed in a probe"
        segs = [s for s in re.split(r"[/\\]", part) if s not in ("", ".")]
        if ".." in segs:
            return "probes may not escape the repo root"
    return None


def _domain_probe_hit(root: Path, probe: str) -> bool:
    """One detect probe against the repo root: `&` conjuncts ALL must hit;
    trailing `/` means directory; glob chars mean Path.glob; else exists()."""
    for part in probe.split("&"):
        part = part.strip()
        if part.endswith("/"):
            if not (root / part.rstrip("/")).is_dir():
                return False
        elif any(c in part for c in "*?["):
            try:
                if not any(root.glob(part)):
                    return False
            except Exception:
                return False
        elif not (root / part).exists():
            return False
    return True


def _domain_validate(doc, name: str, origin: str, stem: str | None) -> list[str]:
    """Schema-check one parsed pack document. Returns E336 finding lines."""
    out: list[str] = []

    def bad(msg: str) -> None:
        out.append(f"E336 domain pack `{name}` ({origin}): {msg}")

    if not isinstance(doc, dict):
        return [f"E336 domain pack `{name}` ({origin}): not a TOML table"]
    top_ok = _PACK_KEYS[""] | {k for k in _PACK_KEYS if k}
    for k in doc:
        if k not in top_ok:
            bad(f"unknown top-level key `{k}`")
    if doc.get("schema") != 1 or isinstance(doc.get("schema"), bool):
        bad("`schema` must be 1")
    nm = doc.get("name")
    if not isinstance(nm, str) or not _DOMAIN_NAME_RE.match(nm):
        bad("`name` must match [a-z0-9-]+")
    elif stem is not None and nm != stem:
        bad(f"`name` `{nm}` does not match its file `{stem}`")
    ver = doc.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        bad("`version` must be a positive integer")
    if not isinstance(doc.get("description", ""), str):
        bad("`description` must be a string")
    det = doc.get("detect", [])
    if not _domain_str_list(det):
        bad("`detect` must be a list of probe strings")
    else:
        for p in det:
            prob = _domain_probe_problem(p)
            if prob:
                bad(f"detect probe {p!r}: {prob}")
    for sec, keys in _PACK_KEYS.items():
        if not sec:
            continue
        tbl = doc.get(sec)
        if tbl is None:
            continue
        if not isinstance(tbl, dict):
            bad(f"[{sec}] must be a table")
            continue
        for k in tbl:
            if k not in keys:
                bad(f"[{sec}] unknown key `{k}`")
        _domain_check_section(sec, tbl, bad)
    return out


def _domain_check_section(sec: str, t: dict, bad) -> None:
    if sec == "layout":
        k = t.get("kind")
        kinds = globals().get("_LAYOUT_KINDS") or ()
        if k is not None and (not isinstance(k, str)
                              or (k != "" and k not in kinds)):
            bad("[layout] kind must be empty or one of " + ", ".join(kinds))
        for key in ("allowed_top_dirs", "allowed_top_files",
                    "allowed_nested_globs", "ignore_globs"):
            if key in t and not _domain_str_list(t[key]):
                bad(f"[layout] {key} must be a list of strings")
    elif sec == "structure":
        k = t.get("kind")
        if k is not None and k not in _DOMAIN_STRUCTURE_KINDS:
            bad("[structure] kind must be one of "
                + ", ".join(sorted(_DOMAIN_STRUCTURE_KINDS)))
        if "manifest" in t and not isinstance(t["manifest"], str):
            bad("[structure] manifest must be a string")
        if "units" in t and not _domain_str_list(t["units"]):
            bad("[structure] units must be a list of strings")
    elif sec == "receipts":
        for key in ("gate_cmd", "audit_cmd", "replicate_cmd"):
            if key in t and not isinstance(t[key], str):
                bad(f"[receipts] {key} must be a string")
    elif sec == "trust":
        for key in ("zero_sorry", "prereg_required", "edition_hash_required"):
            if key in t and not isinstance(t[key], bool):
                bad(f"[trust] {key} must be a boolean")
        if "commentary_globs" in t and not _domain_str_list(t["commentary_globs"]):
            bad("[trust] commentary_globs must be a list of strings")
    elif sec == "docs":
        if "required" in t and not _domain_str_list(t["required"]):
            bad("[docs] required must be a list of strings")
    elif sec == "memory":
        bs = t.get("bank_suffix")
        if bs is not None and (not isinstance(bs, str)
                               or (bs != "" and not _DOMAIN_BANK_RE.match(bs))):
            bad("[memory] bank_suffix must be empty or [a-z0-9-]+")


def _domain_check_text(stem: str, text: str, origin: str) -> list[str]:
    """Parse + validate one pack file's text. E336 lines, never raises."""
    try:
        doc = layout_loads(text)
    except LayoutTomlError as e:
        return [f"E336 domain pack `{stem}` ({origin}): unparsable TOML — {e}"]
    except Exception as e:
        return [f"E336 domain pack `{stem}` ({origin}): unreadable — {e}"]
    return _domain_validate(doc, stem, origin, stem)


# ---------------------------------------------------------------- pack sources

def _domain_pack_dirs(cfg) -> list[Path]:
    """Repo-local pack dirs in precedence order: [domains] extra_dirs entries,
    then <root>/domains. Type errors are the caller's E336, not a crash here."""
    dirs: list[Path] = []
    if cfg is None:
        return dirs
    sec = cfg.sec.get("domains")
    ed = sec.get("extra_dirs") if isinstance(sec, dict) else None
    if isinstance(ed, list):
        for d in ed:
            if isinstance(d, str) and d.strip():
                p = Path(d.strip()).expanduser()
                dirs.append(p if p.is_absolute() else cfg.root / p)
    rd = cfg.root / "domains"
    if rd.is_dir():
        dirs.append(rd)
    return dirs


def _domain_dir_pack_files(cfg) -> list[tuple[str, Path]]:
    """(stem, path) for every *.toml in the repo-local pack dirs, deduped by
    resolved dir, in precedence order (later dirs shadow earlier same-stem)."""
    out: list[tuple[str, Path]] = []
    seen: set = set()
    for d in _domain_pack_dirs(cfg):
        try:
            key = d.resolve()
        except OSError:
            key = d
        if key in seen or not d.is_dir():
            continue
        seen.add(key)
        try:
            files = sorted(d.glob("*.toml"))
        except OSError:
            continue
        out += [(p.stem, p) for p in files]
    # env + cwd overrides ride the same list, highest precedence last
    for env in (os.environ.get("GENOME_DOMAINS_DIR"),):
        if not env:
            continue
        d = Path(env).expanduser()
        try:
            key = d.resolve()
        except OSError:
            key = d
        if key in seen or not d.is_dir():
            continue
        seen.add(key)
        try:
            out += [(p.stem, p) for p in sorted(d.glob("*.toml"))]
        except OSError:
            continue
    cwd_d = Path.cwd() / "domains"
    try:
        key = cwd_d.resolve()
    except OSError:
        key = cwd_d
    if key not in seen and cwd_d.is_dir():
        try:
            out += [(p.stem, p) for p in sorted(cwd_d.glob("*.toml"))]
        except OSError:
            pass
    return out


def _domain_sources(cfg) -> "dict[str, tuple[str, str]]":
    """name -> (toml text, origin), lowest to highest precedence merged so a
    later source's same-named pack wins."""
    out: dict[str, tuple[str, str]] = {}
    emb = globals().get("DOMAINS")
    if isinstance(emb, dict):
        for stem, text in emb.items():
            if isinstance(text, str):
                out[str(stem)] = (text, "embedded")
    for stem, p in _domain_dir_pack_files(cfg):
        try:
            out[stem] = (p.read_text(errors="replace"), str(p))
        except OSError:
            continue
    return out


def _domain_load_pack(name: str, cfg=None):
    """(doc|None, findings, text|None, origin|None) for one pack name.

    doc is None when the pack is unknown OR fails validation — findings then
    carry the E336 lines. A valid pack returns empty findings.
    """
    hit = _domain_sources(cfg).get(name)
    if hit is None:
        return None, [f"E336 domain pack `{name}` is unknown — not embedded and not "
                      "found in domains/, [domains] extra_dirs, "
                      "GENOME_DOMAINS_DIR, or ./domains"], None, None
    text, origin = hit
    try:
        doc = layout_loads(text)
    except LayoutTomlError as e:
        return None, [f"E336 domain pack `{name}` ({origin}): unparsable TOML — {e}"], text, origin
    except Exception as e:
        return None, [f"E336 domain pack `{name}` ({origin}): unreadable — {e}"], text, origin
    findings = _domain_validate(doc, name, origin, name)
    if findings:
        return None, findings, text, origin
    return doc, [], text, origin


def _domain_deep_merge(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _domain_deep_merge(dst[k], v)
        else:
            dst[k] = v


def domains_effective(cfg) -> dict:
    """The merged domain view for this repo (SA4 §6, frozen signature).

    Returns {"packs": [names in [domains] packs order], "pack": {name: doc},
    "unknown": [names that failed to load], "layout"/"structure"/"receipts"/
    "trust"/"docs"/"memory": deep-merged suggestions with genome.toml's own
    sections applied last so explicit repo keys always win. ignore_globs is
    the additive exception: it unions across packs and the repo's [layout].
    WP-3's structure readers and WP-5's own checkers consume this; other
    modules read [domains] packs names only (SA4 §8.1)."""
    sec = cfg.sec.get("domains")
    raw = sec.get("packs") if isinstance(sec, dict) else None
    names = [str(n) for n in raw if isinstance(n, str)] if isinstance(raw, list) else []
    packs: dict = {}
    unknown: list = []
    for n in names:
        doc, _f, _t, _o = _domain_load_pack(n, cfg=cfg)
        if doc is None:
            unknown.append(n)
        else:
            packs[n] = doc
    eff = {"packs": names, "pack": packs, "unknown": unknown,
           "layout": {}, "structure": {}, "receipts": {}, "trust": {},
           "docs": {}, "memory": {}}
    for n in names:
        doc = packs.get(n)
        if not doc:
            continue
        for s in ("layout", "structure", "receipts", "trust", "docs", "memory"):
            tbl = doc.get(s)
            if isinstance(tbl, dict):
                _domain_deep_merge(eff[s], tbl)
    for s in ("layout", "structure"):
        repo_sec = cfg.sec.get(s)
        if isinstance(repo_sec, dict):
            _domain_deep_merge(eff[s], repo_sec)
    # ignore_globs unions additively across packs AND the repo's own [layout]
    # — the repo's explicit list must not shadow the pack's ephemeral dirs.
    ig: list = []
    for n in names:
        lay = (packs.get(n) or {}).get("layout") or {}
        ig += [str(x) for x in (lay.get("ignore_globs") or []) if isinstance(x, str)]
    repo_lay = cfg.sec.get("layout") or {}
    repo_ig = repo_lay.get("ignore_globs") if isinstance(repo_lay, dict) else None
    if isinstance(repo_ig, list):
        ig += [str(x) for x in repo_ig if isinstance(x, str)]
    if ig:
        seen: set = set()
        eff["layout"]["ignore_globs"] = [x for x in ig
                                       if not (x in seen or seen.add(x))]
    return eff


def _domain_pack_ignore_globs(cfg) -> list[str]:
    """Pack-contributed [layout] ignore_globs for the 18g layout context —
    ephemeral dirs like .lake/ that must never trip E031/E032 (SA4 §6.5).

    Gated on [domains]/[structure] presence so v1 repos stay byte-identical
    (G1). Never raises: a broken pack is an E336 lint finding, not a guard
    crash — the same never-fail contract the guard itself keeps."""
    try:
        if not (isinstance(cfg.sec.get("domains"), dict)
                or isinstance(cfg.sec.get("structure"), dict)):
            return []
        eff = domains_effective(cfg)
        out: list = []
        for n in eff.get("packs") or []:
            lay = ((eff.get("pack") or {}).get(n) or {}).get("layout") or {}
            for x in lay.get("ignore_globs") or []:
                if isinstance(x, str) and x.strip() and x not in out:
                    out.append(x)
        return out
    except Exception:
        return []


# ---------------------------------------------------------------- lint

def lint_domains(cfg) -> list[str]:
    """The `[domains]` lint surface: declared pack names must resolve, every
    *.toml in a declared/discovered pack dir must parse + validate, and
    extra_dirs entries must be well-formed. E336 only (SA4 §7.3)."""
    out: list[str] = []
    sec = cfg.sec.get("domains") or {}
    packs = sec.get("packs")
    names: list = []
    if packs is not None:
        if _domain_str_list(packs):
            names = packs
        else:
            out.append("E336 [domains] packs must be a list of pack name strings")
    for n in names:
        _doc, findings, _t, _o = _domain_load_pack(n, cfg=cfg)
        out += findings
    ed = sec.get("extra_dirs")
    if ed is not None and not _domain_str_list(ed):
        out.append("E336 [domains] extra_dirs must be a list of directory strings")
    elif isinstance(ed, list):
        for d in ed:
            if not isinstance(d, str) or not d.strip():
                continue
            p = Path(d.strip()).expanduser()
            if not p.is_absolute():
                p = cfg.root / p
            if not p.is_dir():
                out.append(f"E336 [domains] extra_dirs entry `{d}` does not exist")
    # every pack file in the discovered dirs must validate, not only the ones
    # named in packs — a broken sibling pack is still a defect worth reporting
    for stem, p in _domain_dir_pack_files(cfg):
        try:
            text = p.read_text(errors="replace")
        except OSError as e:
            out.append(f"E336 domain pack `{stem}` ({p}): unreadable — {e}")
            continue
        out += _domain_check_text(stem, text, str(p))
    return out


# ---------------------------------------------------------------- `genome domains` CLI

def _domains_cfg():
    """find_cfg() without the die: list/show/validate work outside a repo;
    detect/apply require one and die honestly when absent."""
    p = Path.cwd().resolve()
    for cand in (p, *p.parents):
        if (cand / "genome.toml").is_file() or (cand / "kb.toml").is_file():
            try:
                return find_cfg(cand)
            except SystemExit:
                return None
    return None


def _domain_detect_rows(cfg) -> list[dict]:
    """Ranked pack suggestions: packs with >=1 matched probe, sorted by
    (matched desc, probe-count asc, name) — more hits and fewer probes mean a
    more specific fit."""
    rows: list[dict] = []
    for name in sorted(_domain_sources(cfg)):
        doc, _f, _t, origin = _domain_load_pack(name, cfg=cfg)
        if doc is None:
            continue
        probes = [str(p) for p in doc.get("detect", []) if isinstance(p, str)]
        matched = [p for p in probes if _domain_probe_hit(cfg.root, p)]
        if matched:
            rows.append({"name": name, "version": doc.get("version"),
                         "origin": origin, "probes": len(probes),
                         "matched": len(matched), "hits": matched,
                         "description": str(doc.get("description") or "")})
    rows.sort(key=lambda r: (-r["matched"], r["probes"], r["name"]))
    return rows


def _domains_list(args) -> None:
    cfg = _domains_cfg()
    rows = []
    for name in sorted(_domain_sources(cfg)):
        _doc, findings, _t, origin = _domain_load_pack(name, cfg=cfg)
        if _doc is None:
            rows.append({"name": name, "origin": origin, "valid": False,
                         "errors": findings})
            continue
        rows.append({"name": name, "version": _doc.get("version"),
                     "description": str(_doc.get("description") or ""),
                     "detect": [str(p) for p in _doc.get("detect", [])
                                if isinstance(p, str)],
                     "origin": origin, "valid": True})
    if getattr(args, "json", False):
        jprint({"packs": rows})
        return
    for r in rows:
        if not r["valid"]:
            print(f"{r['name']:<12} INVALID — {r['origin']}")
            for e in r["errors"]:
                print(f"  {e}")
            continue
        print(f"{r['name']:<12} v{r['version']!s:<4} {r['origin']}")
        print(f"{'':<12} {r['description']}")
        print(f"{'':<12} detect: {', '.join(r['detect']) or '(none)'}")


def _domains_show(args) -> None:
    name = str(getattr(args, "name", "") or "").strip()
    if not name:
        die("domains show needs a pack name — `genome domains list` shows what is available", ERR)
    hit = _domain_sources(_domains_cfg()).get(name)
    if hit is None:
        die(f"unknown domain pack `{name}` — `genome domains list` shows what is available", ERR)
    text, origin = hit
    if getattr(args, "json", False):
        jprint({"name": name, "origin": origin, "toml": text})
        return
    print(f"# domain pack `{name}` — {origin}")
    print(text, end="" if text.endswith("\n") else "\n")


def _domains_detect(args) -> None:
    cfg = _domains_cfg()
    if cfg is None:
        die("domains detect needs a genome repo — run it inside one "
            "(genome.toml upward of cwd)", ERR)
    rows = _domain_detect_rows(cfg)
    if getattr(args, "json", False):
        jprint({"root": cfg.rel(cfg.root), "matches": rows})
        return
    if not rows:
        print(f"domains detect: no pack probes matched {cfg.rel(cfg.root)}")
        return
    print(f"domains detect: {len(rows)} pack(s) match {cfg.rel(cfg.root)}")
    for r in rows:
        print(f"  {r['name']:<12} {r['matched']}/{r['probes']} probes  "
              f"v{r['version']}  {r['description']}")
        print(f"{'':<12} matched: {', '.join(r['hits'])}")


def _domains_validate(args) -> None:
    target = getattr(args, "dir", None)
    findings: list[str] = []
    if target:
        d = Path(str(target)).expanduser()
        if not d.is_dir():
            die(f"domains validate: `{target}` is not a directory", ERR)
        files = sorted(d.glob("*.toml"))
        if not files:
            die(f"domains validate: no *.toml packs in `{target}`", ERR)
        for p in files:
            findings += _domain_validate_file(p)
    else:
        emb = globals().get("DOMAINS")
        if isinstance(emb, dict):
            for stem, text in sorted(emb.items()):
                if isinstance(text, str):
                    findings += _domain_check_text(str(stem), text, "embedded")
        cfg = _domains_cfg()
        if cfg is not None:
            for stem, p in _domain_dir_pack_files(cfg):
                findings += _domain_validate_file(p)
    if getattr(args, "json", False):
        jprint({"ok": not findings, "findings": findings})
    elif findings:
        for f in findings:
            print(f)
        print(f"domains validate: {len(findings)} finding(s)")
    else:
        print("domains validate: clean")
    if findings:
        raise SystemExit(1)


def _domain_validate_file(p: Path) -> list[str]:
    try:
        text = p.read_text(errors="replace")
    except OSError as e:
        return [f"E336 domain pack `{p.stem}` ({p}): unreadable — {e}"]
    return _domain_check_text(p.stem, text, str(p))


# ---------------------------------------------------------------- apply (merge into genome.toml)

def _domain_toml_value(v) -> str:
    """One TOML value rendering for the merge — strings escaped, lists inline,
    inline tables for dicts (packs only carry flat types after validation)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return _toml_escape(v)
    if isinstance(v, list):
        return "[" + ", ".join(_domain_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_domain_toml_value(x)}"
                                for k, x in v.items()) + " }"
    return _toml_escape(str(v))


def _domain_apply_plan(cfg, doc: dict, name: str) -> dict:
    """What `apply` would merge: the new [domains] packs list plus per-section
    pack keys the repo has NOT declared (explicit repo keys always win)."""
    sec = cfg.sec.get("domains") or {}
    raw = sec.get("packs")
    packs = [str(x) for x in raw if isinstance(x, str)] if isinstance(raw, list) else []
    if name not in packs:
        packs.append(name)
    plan: dict = {"pack": name, "packs": packs, "sections": {}}
    st = doc.get("structure") or {}
    repo_st = cfg.sec.get("structure") or {}
    st_plan = {}
    pk = st.get("kind")
    if isinstance(pk, str) and pk and pk != "auto":
        rk = repo_st.get("kind")
        if rk in (None, "", "auto"):
            st_plan["kind"] = pk
    pm = st.get("manifest")
    if isinstance(pm, str) and pm.strip():
        rm = repo_st.get("manifest")
        if not (isinstance(rm, str) and rm.strip()):
            st_plan["manifest"] = pm
    if st_plan:
        plan["sections"]["structure"] = st_plan
    lay = doc.get("layout") or {}
    repo_lay = cfg.sec.get("layout") or {}
    lay_plan = {k: v for k, v in lay.items() if k not in repo_lay}
    if lay_plan:
        plan["sections"]["layout"] = lay_plan
    return plan


def _toml_find_section(lines: list[str], sec: str):
    """(header_idx, end_idx) of `[sec]` — generalized from 18g's layout helper;
    `[sec.*]` subtables correctly end it."""
    pat = re.compile(r"^\s*\[\s*" + re.escape(sec) + r"\s*\]\s*(#.*)?$")
    start = None
    for i, ln in enumerate(lines):
        if pat.match(ln):
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if re.match(r"^\s*\[", lines[i]):
            end = i
            break
    return start, end


def _toml_key_line(lines: list[str], start: int, end: int, key: str):
    """First top-level `key =` line inside a section span, or None. Depth is
    tracked so a `key =` inside a multiline array/table value cannot match."""
    pat = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
    depth = 0
    for i in range(start, end):
        ln = lines[i]
        if depth == 0 and pat.match(_toml_strip_comment(ln)):
            return i
        depth += _toml_depth(ln)
        if depth < 0:
            depth = 0
    return None


def _toml_value_end(lines: list[str], ai: int, end: int):
    """Last line index of the value starting at `ai` (multiline-aware)."""
    j = ai
    while j < end:
        if _toml_depth("".join(lines[ai:j + 1])) <= 0:
            return j
        j += 1
    return None


def _domain_merge_toml(text: str, plan: dict) -> str | None:
    """Comment-safe merge of the apply plan into genome.toml text: every line
    outside the touched keys is preserved byte-for-byte; absent keys insert
    after their section header; absent sections append at EOF. Returns None
    when a present key's value span cannot be bounded (caller dies, no write)."""
    lines = text.splitlines(keepends=True)
    name = plan["pack"]
    packs = plan["packs"]
    packs_line = "packs = [" + ", ".join(_toml_escape(str(p)) for p in packs) + "]\n"
    span = _toml_find_section(lines, "domains")
    if span is None:
        tail = [("domains", [packs_line])]
    else:
        s, e = span
        ai = _toml_key_line(lines, s + 1, e, "packs")
        if ai is None:
            lines.insert(s + 1, packs_line)
        else:
            j = _toml_value_end(lines, ai, e)
            if j is None:
                return None
            lines[ai:j + 1] = [packs_line]
        tail = []
    for sec in ("structure", "layout"):
        kv = (plan.get("sections") or {}).get(sec)
        if not kv:
            continue
        klines = [f"{k} = {_domain_toml_value(v)}\n" for k, v in kv.items()]
        span = _toml_find_section(lines, sec)
        if span is None:
            tail.append((sec, klines))
        else:
            # plan keys are absent from the parsed doc by construction, so this
            # is an insert-after-header. A textually-present duplicate would
            # mean parse and text disagree — verify-parse then refuses the
            # write, which is the safe failure.
            s, _e = span
            lines[s + 1:s + 1] = klines
    out = "".join(lines)
    for sec, klines in tail:
        if out and not out.endswith("\n"):
            out += "\n"
        if out and not out.endswith("\n\n"):
            out += "\n"
        out += f"[{sec}]\n" + "".join(klines)
    return out


def _domains_apply(args) -> None:
    cfg = _domains_cfg()
    if cfg is None:
        die("domains apply needs a genome repo — run it inside one "
            "(genome.toml upward of cwd)", ERR)
    cfgfile = None
    for fn in ("genome.toml", "kb.toml"):
        f = cfg.root / fn
        if f.is_file():
            cfgfile = f
            break
    if cfgfile is None:
        die("no genome.toml/kb.toml at the repo root — run `genome init` first", ERR)
    name = str(getattr(args, "name", "") or "").strip()
    if name:
        doc, findings, _t, _o = _domain_load_pack(name, cfg=cfg)
        if doc is None:
            die(findings[0] if findings else f"unknown domain pack `{name}`", ERR)
    else:
        rows = _domain_detect_rows(cfg)
        if not rows:
            die("domains apply: no pack probes matched this repo — "
                "pass a pack name explicitly (`genome domains list`)", ERR)
        top = rows[0]
        if len(rows) > 1 and rows[1]["matched"] == top["matched"] \
                and rows[1]["probes"] == top["probes"]:
            tied = ", ".join(r["name"] for r in rows
                             if r["matched"] == top["matched"]
                             and r["probes"] == top["probes"])
            die(f"domains apply: ambiguous detection ({tied} tie) — "
                "pass a pack name explicitly", ERR)
        name = top["name"]
        doc, _f, _t, _o = _domain_load_pack(name, cfg=cfg)
    plan = _domain_apply_plan(cfg, doc, name)
    sections = plan.get("sections") or {}
    already = name in [str(x) for x in
                       ((cfg.sec.get("domains") or {}).get("packs") or [])
                       if isinstance(x, str)]
    if getattr(args, "write", False):
        text = read(cfgfile)
        try:
            layout_loads(text)  # refuse to edit what we cannot verify
        except LayoutTomlError as e:
            die(f"{cfgfile.name}: {e} — domains apply refuses to edit a file it cannot verify", ERR)
        new_text = _domain_merge_toml(text, plan)
        if new_text is None:
            die("could not bound a rewritable value in genome.toml — file unchanged", ERR)
        try:
            check = layout_loads(new_text)
        except LayoutTomlError:
            die("verify-parse failed — genome.toml left unchanged", ERR)
        cd = check.get("domains") or {}
        if name not in [str(x) for x in (cd.get("packs") or []) if isinstance(x, str)]:
            die("verify-parse failed — pack name absent after merge; genome.toml left unchanged", ERR)
        for sec, kv in sections.items():
            csec = check.get(sec) or {}
            for k, v in kv.items():
                if csec.get(k) != v:
                    die(f"verify-parse failed — [{sec}] {k} did not merge; genome.toml left unchanged", ERR)
        atomic_write(cfgfile, new_text)
        if getattr(args, "json", False):
            jprint({"ok": True, "pack": name, "file": cfg.rel(cfgfile),
                    "packs": plan["packs"], "sections": sections,
                    "already_declared": already})
        else:
            verb = "already declared" if already else "merged"
            print(f"domains apply: pack `{name}` {verb} into {cfg.rel(cfgfile)}")
            print(f"  [domains] packs = {plan['packs']}")
            for sec, kv in sections.items():
                for k, v in kv.items():
                    print(f"  [{sec}] {k} = {_domain_toml_value(v)}")
        return
    # dry-run (the default): print exactly what --write would merge
    frag = [f"[domains]  packs = {plan['packs']}"]
    for sec in ("structure", "layout"):
        for k, v in (sections.get(sec) or {}).items():
            frag.append(f"[{sec}]  {k} = {_domain_toml_value(v)}")
    if getattr(args, "json", False):
        jprint({"ok": True, "dry_run": True, "pack": name,
                "file": cfg.rel(cfgfile), "packs": plan["packs"],
                "sections": sections, "already_declared": already,
                "fragment": "\n".join(frag)})
        return
    print(f"domains apply (dry-run) — pack `{name}` would merge into {cfg.rel(cfgfile)}:")
    for line in frag:
        print(f"  {line}")
    if already:
        print("  (pack already in [domains] packs — only missing keys would merge)")
    print("pass --write to merge; genome.toml keys always win over pack suggestions")


def cmd_domains(args) -> None:
    sub = getattr(args, "domains_cmd", None)
    if sub == "list":
        return _domains_list(args)
    if sub == "show":
        return _domains_show(args)
    if sub == "detect":
        return _domains_detect(args)
    if sub == "apply":
        return _domains_apply(args)
    if sub == "validate":
        return _domains_validate(args)
    die("genome domains needs a subcommand: list | show | detect | apply | validate", ERR)


V2_HANDLERS["domains"] = cmd_domains
CHECKS["domains"] = lint_domains
