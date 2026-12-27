# ---------------------------------------------------------------- structure: [structure] manifest<->tree drift (kernel v2 WP-2, SA4 §3.3)
#
# `[structure]` is presence-gated like `[contract]`/`[layout]`: the section IS
# the enablement, `enabled = false` declares it silently, and a repo with no
# `[structure]` table gets zero findings — G1 byte-identity by construction.
#
# The bidirectional rule (§3.3, frozen):
#   M = the unit set the kind's manifest declares (Cargo workspace members,
#       pyproject packages, package.json workspaces, lakefile lean_lib/lean_exe,
#       experiments/studies TOMLs, corpus manifests)
#   T = the set of tree dirs at depth >= 1 holding a container manifest
#   M\\T  -> E320 (the manifest declares a unit the tree does not have)
#   T\\(M u allow u layout-covered) -> E321 (the tree grew an undeclared unit)
#
# `sync --apply` writes ONLY `[structure] allow` inline-table entries
# {path, kind:"module", reason:"structure sync"} — the same comment-safe
# rewrite discipline as `_layout_rewrite_allow`. It can never write a foreign
# manifest: E324 is the lint-side tripwire for an allow entry that names one.
#
# Codes minted here (SA4 §7 only): E320-E324, W320-W322. Nothing else.

_STRUCTURE_KINDS = ("auto", "rust", "python", "ts", "lean", "empirical",
                    "corpus", "kb", "mixed")
_STRUCTURE_SYNC_MODES = ("report", "apply")
_STRUCTURE_DEFAULTS = {
    "enabled": True,
    "kind": "auto",
    "manifest": "",
    "sync": "report",
    "allow": [],
    "ephemeral_denylist": [],
}

# The frozen base denylist (SA4 §3.3, non-overridable — the spec's full 17
# names); `[structure] ephemeral_denylist` may only ADD repo-local names.
# A declaration that ALLOWS one of these names is E322 — build output is
# never architecture.
_STRUCTURE_EPHEMERAL_BASE = ("dist", "build", "coverage", "tmp", "scratch",
                             "catboost_info", "playwright-report",
                             "test-results", ".genome", "node_modules",
                             "target", "__pycache__", ".venv", "venv",
                             "graphify-out", "out")

# Container manifests = a dir holding one of these at depth >= 1 is a tree
# unit T. Superset of _LAYOUT_CONTAINER_MANIFESTS for the kinds [structure]
# owns (lean + empirical/corpus markers ride their own readers).
_STRUCTURE_CONTAINER_MANIFESTS = tuple(dict.fromkeys(
    _LAYOUT_CONTAINER_MANIFESTS + (
        "lakefile.toml", "lakefile.lean", "lake-manifest.json",
    )))

# Per-kind manifest discovery order for kind="auto" and manifest="".
_STRUCTURE_KIND_FILES = {
    "rust": ("Cargo.toml",),
    "python": ("pyproject.toml", "setup.py", "setup.cfg"),
    "ts": ("package.json",),
    "lean": ("lakefile.toml", "lakefile.lean", "lake-manifest.json"),
    "empirical": (),
    "corpus": (),
}


# ---------------------------------------------------------------- [structure] config

def _structure_table(cfg: Cfg) -> dict | None:
    """The active `[structure]` table, or None when absent / enabled=false."""
    sec = cfg.sec.get("structure")
    if not isinstance(sec, dict) or not sec:
        return None
    en = sec.get("enabled", True)
    if en is False or (isinstance(en, str)
                       and en.strip().lower() in ("false", "no", "0", "off")):
        return None
    return sec


def _structure_cfg(cfg: Cfg) -> tuple[dict, list[str]]:
    """(values, problems). E323 config findings — reported, never clamped."""
    sec = cfg.sec.get("structure")
    sec = sec if isinstance(sec, dict) else {}
    out = dict(_STRUCTURE_DEFAULTS)
    out.update({k: v for k, v in sec.items() if k in _STRUCTURE_DEFAULTS})
    problems: list[str] = []
    en = out["enabled"]
    if not isinstance(en, bool):
        problems.append("E323 [structure] enabled must be true or false")
    kind = str(out["kind"] or "auto").strip().lower()
    if kind not in _STRUCTURE_KINDS:
        problems.append(f"E323 [structure] kind {out['kind']!r} is not one of "
                        f"{', '.join(_STRUCTURE_KINDS)}")
        out["kind"] = "auto"
    else:
        out["kind"] = kind
    sync = str(out["sync"] or "report").strip().lower()
    if sync not in _STRUCTURE_SYNC_MODES:
        problems.append(f"E323 [structure] sync {out['sync']!r} is not one of "
                        f"{', '.join(_STRUCTURE_SYNC_MODES)}")
        out["sync"] = "report"
    else:
        out["sync"] = sync
    man = out["manifest"]
    if not isinstance(man, str):
        problems.append("E323 [structure] manifest must be a repo-relative path")
        out["manifest"] = ""
    elif man.strip():
        m = _norm_struct_path(man)
        if not m or m.startswith("/") or ".." in m.split("/"):
            problems.append(f"E323 [structure] manifest {man!r} is not a "
                            "repo-relative path")
            out["manifest"] = ""
        else:
            out["manifest"] = m
    allow = out["allow"]
    if not isinstance(allow, list):
        problems.append("E323 [structure] allow must be a list of inline tables")
        out["allow"] = []
    deny = out["ephemeral_denylist"]
    if not isinstance(deny, list) or not all(isinstance(x, str) and x.strip()
                                             for x in deny):
        problems.append("E323 [structure] ephemeral_denylist must be a list "
                        "of directory names")
        out["ephemeral_denylist"] = []
    else:
        out["ephemeral_denylist"] = [x.strip() for x in deny]
    return out, problems


def _norm_struct_path(p: str) -> str:
    p = str(p).strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def _structure_allow_entries(cfg: Cfg) -> list[dict]:
    """`[structure] allow` rows: inline tables {path, kind, reason}; a bare
    string is tolerated as {"path": s}. Malformed rows are dropped here and
    reported as E323 by _structure_cfg's caller-side check. Extra string
    keys survive the round-trip so `sync --apply` never silently rewrites a
    hand-declared entry's metadata (kernel v2 F7)."""
    sec = cfg.sec.get("structure")
    raw = sec.get("allow") if isinstance(sec, dict) else []
    out = []
    for e in (raw or []):
        if isinstance(e, dict) and str(e.get("path") or "").strip():
            row = {"path": _norm_struct_path(str(e["path"])),
                   "kind": str(e.get("kind") or "module"),
                   "reason": str(e.get("reason") or "")}
            for k, v in e.items():
                if k not in row and isinstance(v, str):
                    row[k] = v
            out.append(row)
        elif isinstance(e, str) and e.strip():
            out.append({"path": _norm_struct_path(e), "kind": "module",
                        "reason": ""})
    return [e for e in out if e["path"]]


# ---------------------------------------------------------------- kind resolution

def _structure_detect_kinds(cfg: Cfg) -> set[str]:
    """Ecosystems with a manifest on disk — the auto-detection evidence."""
    kinds = set()
    root = cfg.root
    try:
        cargo = layout_load_toml(root / "Cargo.toml") if (root / "Cargo.toml").is_file() else {}
        ws = cargo.get("workspace") if isinstance(cargo, dict) else None
        if isinstance(ws, dict) and (ws.get("members") or (root / "crates").is_dir()):
            kinds.add("rust")
        elif (root / "Cargo.toml").is_file():
            kinds.add("rust")
    except LayoutTomlError:
        kinds.add("rust")          # a broken manifest is still a rust repo
    if any((root / n).is_file() for n in ("lakefile.toml", "lakefile.lean",
                                          "lake-manifest.json")):
        kinds.add("lean")
    if (root / "package.json").is_file():
        ts_markers = ((root / "tsconfig.json").is_file()
                      or any((root / n).is_file() for n in
                             ("svelte.config.js", "vite.config.ts",
                              "vite.config.js", "tsconfig.json"))
                      or (root / "src").is_dir()
                      and any((root / "src").glob("*.ts")))
        if ts_markers:
            kinds.add("ts")
    if any((root / n).is_file() for n in ("pyproject.toml", "setup.py",
                                          "setup.cfg")) \
            or any((root / n).is_file() for n in ("requirements.txt",
                                                  "requirements-dev.txt")):
        kinds.add("python")
    if (root / "experiments").is_dir() or (root / "studies").is_dir():
        if any((root / d).glob("*.toml") for d in ("experiments", "studies")
               if (root / d).is_dir()):
            kinds.add("empirical")
    if (root / "corpora").is_dir() or (root / "corpus.toml").is_file() \
            or (root / "corpus").is_dir():
        kinds.add("corpus")
    return kinds


def _structure_kind(cfg: Cfg, st: dict) -> str:
    """Resolved kind: explicit non-auto wins; auto -> detected ecosystem
    (0 -> kb, 1 -> it, >1 -> mixed)."""
    kind = str(st["kind"])
    if kind != "auto":
        return kind
    detected = _structure_detect_kinds(cfg)
    if not detected:
        return "kb"
    if len(detected) == 1:
        return next(iter(detected))
    return "mixed"


# ---------------------------------------------------------------- manifest readers -> M

def _units_from_globdirs(cfg: Cfg, patterns: list[str],
                         require_manifest: str | None = None) -> set[str]:
    """Expand workspace-style globs (`crates/*`, `packages/*`) to repo-relative
    dirs. A LITERAL pattern is a declaration: it joins M even when the dir is
    absent (that absence IS the E320 finding); an existing dir lacking
    `require_manifest` is not a unit. Globs expand to existing dirs only — a
    pattern is not a declaration of specific units."""
    out = set()
    for pat in patterns:
        pat = _norm_struct_path(str(pat))
        if not pat:
            continue
        if not any(c in pat for c in "*?["):
            d = cfg.root / pat
            if not d.is_dir() or require_manifest is None \
                    or (d / require_manifest).is_file():
                out.add(pat)
            continue
        base = pat.split("*")[0].split("?")[0].rstrip("/") or "."
        scan = cfg.root / base if base != "." else cfg.root
        if not scan.is_dir():
            continue
        for dirpath, dirs, _files in os.walk(scan):
            rel = cfg.rel(Path(dirpath))
            if rel == ".":
                rel = ""
            if rel and _cargo_glob_match(rel, pat) \
                    and (require_manifest is None
                         or (Path(dirpath) / require_manifest).is_file()):
                out.add(rel)
            # prune: never descend deeper than the pattern can match
            if rel.count("/") + 1 > pat.count("/") + 2:
                dirs[:] = []
    return {u for u in out if u}


def _units_rust(cfg: Cfg, mpath: Path) -> tuple[set[str], list[str]]:
    """Cargo.toml [workspace] members <-> exclude -> M. A bare [package]
    root is the "." unit. Nested member manifests are discovered through the
    member dirs themselves."""
    notes: list[str] = []
    try:
        doc = layout_load_toml(mpath)
    except LayoutTomlError as e:
        return set(), [f"W321 {cfg.rel(mpath)}: Cargo.toml parse degraded — {e}"]
    ws = doc.get("workspace") if isinstance(doc, dict) else None
    if isinstance(ws, dict):
        members = ws.get("members") or []
        exclude = ws.get("exclude") or []
        pats = [str(m.get("path") if isinstance(m, dict) else m)
                for m in members if str(m.get("path") if isinstance(m, dict)
                                       else m).strip()]
        epats = [str(x) for x in exclude]
        units = _units_from_globdirs(cfg, pats, require_manifest="Cargo.toml")
        if isinstance(doc.get("package"), dict):
            units.add(".")
        for pat in epats:
            for u in list(units):
                if u != "." and (_cargo_glob_match(u, pat)
                                 or u == _norm_struct_path(pat)):
                    units.discard(u)
        if not pats:
            notes.append("W321 Cargo.toml [workspace] declares no members — "
                         "M is empty; every tree crate reports E321")
        return units, notes
    if isinstance(doc, dict) and "package" in doc:
        return {"."}, notes
    return set(), notes


def _units_python(cfg: Cfg, mpath: Path) -> tuple[set[str], list[str]]:
    """pyproject.toml packages / src layout -> M; setup.py/setup.cfg -> {"."}."""
    notes: list[str] = []
    name = mpath.name
    if name in ("setup.py", "setup.cfg"):
        return {"."}, notes
    try:
        doc = layout_load_toml(mpath)
    except LayoutTomlError as e:
        return set(), [f"W321 {cfg.rel(mpath)}: pyproject.toml parse degraded — {e}"]
    tool = doc.get("tool") if isinstance(doc, dict) else None
    sp = tool.get("setuptools") if isinstance(tool, dict) else None
    pkgs = sp.get("packages") if isinstance(sp, dict) else None
    find = pkgs.get("find") if isinstance(pkgs, dict) else None
    if isinstance(find, dict):
        wheres = find.get("where") or ["."]
        includes = find.get("include") or ["*"]
        units = set()
        for w in wheres:
            w = _norm_struct_path(str(w)) or "."
            for inc in includes:
                inc = str(inc)
                pat = inc if w == "." else f"{w}/{inc}"
                units |= _units_from_globdirs(cfg, [pat])
        if units:
            return units, notes
    # hatch/poetry/flit and src-layout: the project root is the unit; `src/`
    # itself is a container only when it holds packages the manifest names
    if isinstance(doc, dict) and ("project" in doc or "build-system" in doc
                                  or (isinstance(tool, dict) and tool)):
        units = {"."}
        src = cfg.root / "src"
        if src.is_dir():
            for child in sorted(src.iterdir()):
                if child.is_dir() and not child.name.startswith((".", "_")) \
                        and (child / "__init__.py").is_file():
                    units.add(f"src/{child.name}")
        return units, notes
    return {"."}, notes


def _units_ts(cfg: Cfg, mpath: Path) -> tuple[set[str], list[str]]:
    """package.json workspaces -> M (dirs holding package.json)."""
    notes: list[str] = []
    try:
        doc = json.loads(read(mpath))
    except (json.JSONDecodeError, OSError) as e:
        return set(), [f"W321 {cfg.rel(mpath)}: package.json parse degraded — {e}"]
    ws = doc.get("workspaces") if isinstance(doc, dict) else None
    pats: list[str] = []
    if isinstance(ws, list):
        pats = [str(x) for x in ws]
    elif isinstance(ws, dict):
        pats = [str(x) for x in (ws.get("packages") or [])]
    if not pats:
        return {"."}, notes
    units = _units_from_globdirs(cfg, pats, require_manifest="package.json")
    return units | {"."}, notes


def _units_lean(cfg: Cfg) -> tuple[set[str], list[str]]:
    """lakefile.toml lean_lib/lean_exe roots, lake-manifest.json packages,
    lakefile.lean `roots :=` patterns -> M."""
    notes: list[str] = []
    units: set[str] = set()
    toml_path = cfg.root / "lakefile.toml"
    if toml_path.is_file():
        try:
            doc = layout_load_toml(toml_path)
        except LayoutTomlError as e:
            notes.append(f"W321 lakefile.toml parse degraded — {e}")
            doc = {}
        for key in ("lean_lib", "lean_exe"):
            ent = doc.get(key) if isinstance(doc, dict) else None
            entries = ent if isinstance(ent, list) else [ent]
            for e in entries:
                if not isinstance(e, dict):
                    continue
                for rk in ("roots", "globs"):
                    for r in (e.get(rk) or []):
                        units |= _units_from_globdirs(cfg, [str(r)])
        # a lakefile with no lib/exe roots still makes the root a unit
        if not units:
            units.add(".")
    man = cfg.root / "lake-manifest.json"
    if man.is_file():
        try:
            doc = json.loads(read(man))
            for pkg in (doc.get("packages") or []) if isinstance(doc, dict) else []:
                name = str(pkg.get("name") or pkg.get("src") or "") \
                    if isinstance(pkg, dict) else str(pkg)
                if name:
                    units.add(name.split("/")[-1] if "/" not in name else name)
        except (json.JSONDecodeError, OSError) as e:
            notes.append(f"W321 lake-manifest.json parse degraded — {e}")
    lf = cfg.root / "lakefile.lean"
    if lf.is_file() and not units:
        try:
            text = read(lf)
            for m in re.finditer(r"roots\s*:?=\s*#[^\n]*\n?\s*\[([^\]]+)\]|"
                                 r"roots\s*:=\s*`([^`]+)`|"
                                 r"roots\s*:=\s*\[([^\]]+)\]", text):
                for g in m.groups():
                    if g:
                        for tok in re.findall(r'"([^"]+)"|`([^`]+)`', g):
                            pat = tok[0] or tok[1]
                            units |= _units_from_globdirs(cfg, [pat])
            if not units:
                units.add(".")
        except OSError:
            pass
    return units, notes


def _units_empirical(cfg: Cfg) -> tuple[set[str], list[str]]:
    """experiments//studies/ *.toml -> M (each file's dir). Every manifest must
    carry `id` + `prereg_sha256` — a study without a frozen prereg is not a
    unit, it is a W321 degradation."""
    notes: list[str] = []
    units: set[str] = set()
    for d in ("experiments", "studies"):
        root = cfg.root / d
        if not root.is_dir():
            continue
        for f in sorted(root.glob("*.toml")):
            rel = cfg.rel(f)
            units.add(d)
            try:
                doc = layout_load_toml(f)
            except LayoutTomlError as e:
                notes.append(f"W321 {rel}: TOML parse degraded — {e}")
                continue
            if isinstance(doc, dict):
                if not str(doc.get("id") or "").strip():
                    notes.append(f"W321 {rel}: missing `id`")
                if not str(doc.get("prereg_sha256") or "").strip():
                    notes.append(f"W321 {rel}: missing `prereg_sha256`")
    return units, notes


def _units_corpus(cfg: Cfg) -> tuple[set[str], list[str]]:
    """corpus.toml / corpora/** -> M (declared corpus dirs; primary vs
    commentary is a content split the map reports, not a unit split)."""
    notes: list[str] = []
    units: set[str] = set()
    for name in ("corpus.toml", "corpora/corpus.toml"):
        p = cfg.root / name
        if not p.is_file():
            continue
        try:
            doc = layout_load_toml(p)
        except LayoutTomlError as e:
            notes.append(f"W321 {cfg.rel(p)}: parse degraded — {e}")
            continue
        for key in ("corpora", "corpus", "sources"):
            ent = doc.get(key) if isinstance(doc, dict) else None
            if isinstance(ent, dict):
                for k, v in ent.items():
                    d = _norm_struct_path(str(v.get("path") if isinstance(v, dict)
                                                   else v))
                    if d:
                        units.add(d)
            elif isinstance(ent, list):
                for v in ent:
                    d = _norm_struct_path(str(v.get("path") if isinstance(v, dict)
                                                   else v))
                    if d:
                        units.add(d)
    croot = cfg.root / "corpora"
    if croot.is_dir():
        for child in sorted(croot.iterdir()):
            if child.is_dir():
                units.add(f"corpora/{child.name}")
    if (cfg.root / "corpus").is_dir():
        for child in sorted((cfg.root / "corpus").iterdir()):
            if child.is_dir():
                units.add(f"corpus/{child.name}")
    return units, notes


_MANIFEST_READERS = {
    "rust": lambda cfg, mp: _units_rust(cfg, mp),
    "python": lambda cfg, mp: _units_python(cfg, mp),
    "ts": lambda cfg, mp: _units_ts(cfg, mp),
    "lean": lambda cfg, _mp: _units_lean(cfg),
    "empirical": lambda cfg, _mp: _units_empirical(cfg),
    "corpus": lambda cfg, _mp: _units_corpus(cfg),
    "kb": lambda cfg, _mp: (set(), []),
}


def _structure_manifest_file(cfg: Cfg, kind: str, st: dict) -> Path | None:
    """The manifest path for `kind`: `[structure] manifest` overrides; else the
    kind's first existing candidate; None when the kind has no file manifest
    (empirical/corpus read directories)."""
    if st["manifest"]:
        p = cfg.root / st["manifest"]
        return p if p.is_file() else None
    for name in _STRUCTURE_KIND_FILES.get(kind, ()):
        p = cfg.root / name
        if p.is_file():
            return p
    return None


def structure_units(cfg: Cfg) -> tuple[set[str], set[str], list[str], str]:
    """(M, T, notes, kind) — the frozen §3.3 hook WP-3's admit/trust checks
    consume. M = manifest-declared units, T = tree container dirs, notes =
    W321 degradations, kind = resolved [structure] kind. (set(), set(), [], "")
    when [structure] is absent/disabled."""
    if _structure_table(cfg) is None:
        return set(), set(), [], ""
    st, _probs = _structure_cfg(cfg)
    kind = _structure_kind(cfg, st)
    notes: list[str] = []
    mset: set[str] = set()
    kinds = [kind] if kind != "mixed" else sorted(
        k for k in _structure_detect_kinds(cfg) if k in _MANIFEST_READERS)
    if kind == "mixed" and not kinds:
        kinds = ["kb"]
    for k in kinds:
        if k not in _MANIFEST_READERS:
            continue
        if k in ("empirical", "corpus", "kb", "lean"):
            units, ns = _MANIFEST_READERS[k](cfg, None)
        else:
            mp = _structure_manifest_file(cfg, k, st)
            if mp is None:
                continue
            units, ns = _MANIFEST_READERS[k](cfg, mp)
        mset |= units
        notes += ns
    return mset, _structure_tree_units(cfg, _structure_ephemeral_denylist(cfg, st)), notes, kind


# ---------------------------------------------------------------- tree set T

def _structure_ignore_globs(cfg: Cfg) -> list[str]:
    """Globs pruning the T walk: the repo's own [layout] ignore_globs plus
    pack-contributed ones (SA4 §6.5 — the same additive union 18g applies).
    Empty for a repo declaring neither, so v1/v2 repos without ignores keep
    byte-identical T (G1). Never raises: a broken pack is an E336 finding,
    not a structure crash — the _domain_pack_ignore_globs contract."""
    out: list[str] = []
    sec = cfg.sec.get("layout")
    if isinstance(sec, dict):
        for x in sec.get("ignore_globs") or []:
            if isinstance(x, str) and x.strip() and x.strip() not in out:
                out.append(x.strip())
    fn = globals().get("_domain_pack_ignore_globs")
    if fn:
        try:
            for x in fn(cfg):
                if x not in out:
                    out.append(x)
        except Exception:
            pass
    return out


def _structure_path_ignored(cfg: Cfg, globs: list[str], rel: str) -> bool:
    """True when dir `rel` is ignored: the glob matches it or its whole
    subtree (`dir/**` probes `dir/.`, the _layout_ignored trick)."""
    for p in globs:
        if gmatch(rel, p, cfg) or gmatch(rel + "/.", p, cfg):
            return True
    return False


def _structure_tree_units(cfg: Cfg, deny: list[str] | None = None) -> set[str]:
    """Dirs at depth >= 1 holding a container manifest — the tree side of the
    bidirectional check. Walks the filesystem (tracked or not) so an
    uncommitted new package still counts. Ephemeral-denylist dirs are pruned
    outright: build output is never architecture, so `node_modules/x` or
    `target/pkg` can never mint an E321. [layout] ignore_globs (repo + packs)
    prune the same way — a vendored or audit-archive container is material,
    not a declared unit."""
    denyset = set(deny or _STRUCTURE_EPHEMERAL_BASE)
    iglobs = _structure_ignore_globs(cfg)
    out = set()
    root = cfg.root
    stack = [(root, 0)]
    while stack:
        d, depth = stack.pop()
        if depth > 5:
            continue
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        has_manifest = any((d / m).is_file() for m in _STRUCTURE_CONTAINER_MANIFESTS)
        if has_manifest and depth >= 1 and d.name not in denyset:
            out.add(cfg.rel(d))
        for e in entries:
            if e.is_dir() and not e.name.startswith(".") \
                    and e.name not in HEAVY_DIRS and e.name != ".git" \
                    and e.name not in denyset:
                rel = cfg.rel(e)
                if rel and rel != "." \
                        and _structure_path_ignored(cfg, iglobs, rel):
                    continue
                stack.append((e, depth + 1))
    return {u for u in out if u and u != "."}


def _structure_layout_covered(cfg: Cfg) -> set[str]:
    """Dirs [layout] already sanctions — allow entries (crate/module/
    component/dir kinds) count as layout-covered for the E321 exclusion."""
    out = set()
    sec = cfg.sec.get("layout")
    if not isinstance(sec, dict):
        return out
    for e in (sec.get("allow") or []):
        if isinstance(e, dict):
            p = _norm_struct_path(str(e.get("path") or ""))
            if p:
                out.add(p)
        elif isinstance(e, str) and e.strip():
            out.add(_norm_struct_path(e))
    return out


def _structure_drift(cfg: Cfg) -> tuple[set[str], set[str], set[str], set[str],
                                        list[str], str]:
    """(M, T, E320-set, E321-set, notes, kind). E321 excludes units already
    covered by [structure] allow or [layout] allow — declared is declared."""
    mset, tset, notes, kind = structure_units(cfg)
    st_allow = {e["path"] for e in _structure_allow_entries(cfg)}
    lay = _structure_layout_covered(cfg)
    covered = st_allow | lay
    def _covered(u: str) -> bool:
        return any(u == c or u.startswith(c.rstrip("/") + "/") or
                   c.startswith(u.rstrip("/") + "/") for c in covered)
    # a manifest unit that exists on disk counts as a tree unit for drift
    # purposes even before it grows a container manifest — it is declared
    # architecture either way
    tset_eff = set(tset)
    for u in mset:
        if u != "." and (cfg.root / u).is_dir():
            tset_eff.add(u)
    e320 = {u for u in mset if u != "." and u not in tset_eff}
    e321 = {u for u in tset if u not in mset and not _covered(u)}
    return mset, tset, e320, e321, notes, kind


# ---------------------------------------------------------------- ephemeral denylist (E322)

def _structure_ephemeral_denylist(cfg: Cfg, st: dict) -> list[str]:
    return list(_STRUCTURE_EPHEMERAL_BASE) + [
        str(x) for x in st["ephemeral_denylist"]]


def _structure_declared_dirs(cfg: Cfg) -> list[tuple[str, str]]:
    """(where, declared-name-or-glob) for every top-dir-ish declaration the
    ephemeral check audits: [layout] allowed_top_dirs, allowed_nested_globs
    first segments, [structure] allow path first segments."""
    out: list[tuple[str, str]] = []
    lsec = cfg.sec.get("layout")
    if isinstance(lsec, dict):
        for d in (lsec.get("allowed_top_dirs") or []):
            out.append(("[layout] allowed_top_dirs", str(d)))
        for g in (lsec.get("allowed_nested_globs") or []):
            first = _norm_struct_path(str(g)).split("/")[0]
            if first and "*" not in first and "?" not in first:
                out.append(("[layout] allowed_nested_globs", first))
    for e in _structure_allow_entries(cfg):
        first = e["path"].split("/")[0]
        if first:
            out.append(("[structure] allow", first))
    return out


def _structure_ephemeral_findings(cfg: Cfg, st: dict) -> list[str]:
    deny = set(_structure_ephemeral_denylist(cfg, st))
    out = []
    for where, name in _structure_declared_dirs(cfg):
        if name in deny:
            out.append(f"E322 {where} allows ephemeral dir `{name}` — build "
                       "output is never architecture; remove the declaration "
                       "or extend [structure] ignore coverage instead")
    return out


# ---------------------------------------------------------------- lint surface

def lint_structure(cfg: Cfg) -> list[str]:
    """CHECKS["structure"]: E323 config, W320/W321 advisories, E320/E321 drift,
    E322 ephemeral declarations, E324 allow-on-manifest tripwire."""
    if _structure_table(cfg) is None:
        return []
    st, problems = _structure_cfg(cfg)
    out = list(problems)
    kind = _structure_kind(cfg, st)
    # W320: auto-detection vs a pack-declared kind (WP-5 seam — domains packs
    # may suggest a kind; disagreement is advisory only)
    hint_fn = globals().get("structure_pack_kind_hint")
    if kind == "auto" or st["kind"] == "auto":
        try:
            hint = hint_fn(cfg) if hint_fn else None
        except Exception:
            hint = None
        if hint and hint != kind:
            out.append(f"W320 [structure] kind=auto resolved to {kind!r} but "
                       f"the active pack suggests {hint!r} — declare "
                       "`kind` explicitly to settle it")
    mset, tset, e320, e321, notes, _k = _structure_drift(cfg)
    out += notes
    for u in sorted(e320)[:10]:
        out.append(f"E320 {u}: manifest declares a unit the tree does not "
                   "have — remove the member or create the dir")
    if len(e320) > 10:
        out.append(f"E320 ... {len(e320) - 10} more manifest-declared units "
                   "absent from the tree")
    for u in sorted(e321)[:10]:
        out.append(f"E321 {u}: tree container has no manifest declaration — "
                   "add it to the manifest or `[structure] allow`")
    if len(e321) > 10:
        out.append(f"E321 ... {len(e321) - 10} more undeclared tree containers")
    out += _structure_ephemeral_findings(cfg, st)
    # E324: an allow entry naming a container manifest is a foreign-manifest
    # write attempt by declaration — sync --apply can never produce one
    for e in _structure_allow_entries(cfg):
        if e["path"].rsplit("/", 1)[-1] in _STRUCTURE_CONTAINER_MANIFESTS:
            out.append(f"E324 {e['path']}: [structure] allow names a "
                       "container manifest — allow entries declare dirs, "
                       "never manifests")
    return out


# ---------------------------------------------------------------- `genome structure`

def cmd_structure(args) -> None:
    cfg = find_cfg()
    if _structure_table(cfg) is None:
        die("`genome structure` is registered by the kernel-v2 spine but this "
            "repo has no active [structure] section — the surface is "
            "presence-gated (V2_HANDLERS['structure'] is gated off); add "
            "`[structure]` (or `genome init --v2`) first", ERR)
    sub = getattr(args, "structure_cmd", None)
    if sub == "check":
        return _structure_check(cfg, args)
    if sub == "map":
        return _structure_map(cfg, args)
    if sub == "sync":
        return _structure_sync(cfg, args)
    die("genome structure needs a subcommand: check | map | sync", ERR)


def _structure_check(cfg: Cfg, args) -> None:
    findings = lint_structure(cfg)
    mset, tset, e320, e321, notes, kind = _structure_drift(cfg)
    doc = {"kind": kind, "manifest_units": sorted(mset),
           "tree_units": sorted(tset), "missing_in_tree": sorted(e320),
           "undeclared": sorted(e321), "findings": findings}
    if getattr(args, "json", False):
        jprint(doc)
        if any(f.startswith("E") for f in findings):
            raise SystemExit(ERR)
        return
    print(f"structure kind={kind}  manifest_units={len(mset)}  "
          f"tree_units={len(tset)}")
    for f in findings:
        print(f"  {f}")
    if not findings:
        print("  clean — manifest and tree agree")
    raise SystemExit(ERR if any(f.startswith("E") for f in findings) else 0)


def _structure_graph(cfg: Cfg) -> tuple[str, dict]:
    """The derived module graph: kind -> units -> containment edges. Returned
    as (markdown_body, machine_doc)."""
    mset, tset, _e320, _e321, notes, kind = _structure_drift(cfg)
    units = sorted((mset | tset) - {"."})
    lines = [f"kind: `{kind}`", "",
             "| unit | source |", "|---|---|"]
    for u in units:
        src = "manifest" if u in mset else ("allow" if any(
            u == e["path"] or u.startswith(e["path"] + "/")
            for e in _structure_allow_entries(cfg)) else "tree")
        lines.append(f"| `{u}` | {src} |")
    if not units:
        lines.append("| _(no container units)_ | — |")
    if notes:
        lines += ["", "degradations:"] + [f"- {n}" for n in notes]
    doc = {"kind": kind, "units": units,
           "manifest": sorted(mset - {"."}), "tree": sorted(tset)}
    return "\n".join(lines), doc


def _structure_map(cfg: Cfg, args) -> None:
    body, doc = _structure_graph(cfg)
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(body)
    # refresh the generated zone in docs/ARCHITECTURE.md when the file exists —
    # same zone discipline as `genome outline` (sha-gated, never hand-edited)
    arch = cfg.paths.get("architecture") or "docs/ARCHITECTURE.md"
    p = cfg.root / arch
    if not p.is_file():
        return
    text = read(p)
    zone_body = "<!-- genome:zone structure sha=" + _sha(body) + " -->\n" \
        + body + "\n<!-- genome:end structure -->"
    m = next((m for m in ZONE_RE.finditer(text) if m.group(1) == "structure"),
             None)
    if m:
        new = text[:m.start()] + zone_body + text[m.end():]
    else:
        sep = "" if text.endswith("\n") else "\n"
        new = text + sep + "\n" + zone_body + "\n"
    if new != text:
        atomic_write(p, new)
        print(f"\nmap: refreshed `genome:zone structure` in {arch}")


def _structure_find_section(lines: list[str]) -> tuple[int, int] | None:
    """(header_idx, end_idx) of `[structure]` — mirrors _layout_find_section."""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^\s*\[\s*structure\s*\]\s*(#.*)?$", ln):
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


def _structure_rewrite_allow(text: str, entries: list[dict]) -> str | None:
    """Comment-safe `[structure] allow` rewrite — the _layout_rewrite_allow
    pattern with the section name swapped. Every line outside the `allow`
    array survives byte-for-byte."""
    lines = text.splitlines(keepends=True)
    span = _structure_find_section(lines)
    block = _allow_block(entries)
    if span is None:
        sep = "" if (not text or text.endswith("\n")) else "\n"
        return text + sep + "\n[structure]\n" + block if text.strip() \
            else text + "[structure]\n" + block
    start, end = span
    ai = None
    for i in range(start + 1, end):
        if re.match(r"^\s*allow\s*=", lines[i]):
            ai = i
            break
    if ai is None:
        lines.insert(start + 1, block)
        return "".join(lines)
    j = ai
    while j < end:
        delta = _toml_depth("".join(lines[ai:j + 1]))
        if delta <= 0:
            break
        j += 1
    if j >= end:
        return None
    lines[ai:j + 1] = [block]
    return "".join(lines)


def _structure_cfg_file(cfg: Cfg) -> Path | None:
    for name in ("genome.toml", "kb.toml"):
        f = cfg.root / name
        if f.is_file():
            return f
    return None


def _structure_sync(cfg: Cfg, args) -> None:
    """Report manifest<->tree drift; `--apply` writes ONLY `[structure] allow`
    entries {path, kind:"module", reason:"structure sync"} for undeclared
    tree containers — idempotent (existing entries are kept, deduped by path).
    The manifest side (E320) is report-only: sync never invents members."""
    mset, tset, e320, e321, notes, kind = _structure_drift(cfg)
    apply_it = bool(getattr(args, "apply", False))
    doc = {"kind": kind, "apply": apply_it,
           "missing_in_tree": sorted(e320), "undeclared": sorted(e321),
           "notes": notes}
    if not apply_it:
        doc["proposal"] = [{"path": u, "kind": "module",
                            "reason": "structure sync"} for u in sorted(e321)]
        if getattr(args, "json", False):
            jprint(doc)
            return
        print(f"structure sync (report) kind={kind}")
        for u in sorted(e320):
            print(f"  E320 manifest declares `{u}` — absent from tree")
        for u in sorted(e321):
            print(f"  would allow `{u}` (undeclared tree container)")
        for n in notes:
            print(f"  {n}")
        if not e320 and not e321:
            print("  manifest and tree agree — nothing to sync")
        else:
            print("  re-run with --apply to write [structure] allow entries")
        return
    if not e321:
        doc["written"] = []
        if getattr(args, "json", False):
            jprint(doc)
            return
        print("structure sync --apply: nothing to declare — manifest and "
              "tree agree")
        return
    cfg_file = _structure_cfg_file(cfg)
    if cfg_file is None:
        die("structure sync --apply needs genome.toml or kb.toml to hold "
            "[structure] allow", ERR)
    entries = _structure_allow_entries(cfg)
    have = {e["path"] for e in entries}
    # F7: pre-existing allow entries naming ephemeral dirs are E322 findings —
    # sync carries them through (never proposes new ones: the tree walk
    # prunes the denylist) but must say so instead of silently rewriting.
    try:
        st, _probs = _structure_cfg(cfg)
        deny = set(_structure_ephemeral_denylist(cfg, st))
        eph = sorted(e["path"] for e in entries
                     if e["path"].split("/")[0] in deny)
    except Exception:
        eph = []
    if eph:
        doc["ephemeral_warnings"] = [
            f"{p}: allow entry names an ephemeral dir (E322) — preserved "
            "verbatim; remove it or extend ignore coverage" for p in eph]
    added = []
    for u in sorted(e321):
        if u in have:
            continue
        entries.append({"path": u, "kind": "module",
                        "reason": "structure sync"})
        added.append(u)
    text = read(cfg_file)
    new_text = _structure_rewrite_allow(text, entries)
    if new_text is None:
        die("structure sync --apply could not rewrite [structure] allow — "
            "the section shape is not rewritable; add the entries by hand",
            ERR)
    if new_text != text:
        atomic_write(cfg_file, new_text)
    doc["written"] = added
    doc["config"] = cfg.rel(cfg_file)
    if getattr(args, "json", False):
        jprint(doc)
        return
    print(f"structure sync --apply: wrote {len(added)} allow entr"
          f"{'y' if len(added) == 1 else 'ies'} to {doc['config']}")
    for u in added:
        print(f"  + {u}")
    for w in doc.get("ephemeral_warnings", []):
        print(f"  ! {w}")


# ---------------------------------------------------------------- lint dispatch + verb registration
CHECKS["structure"] = lint_structure
V2_HANDLERS["structure"] = cmd_structure
