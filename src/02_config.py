# ---------------------------------------------------------------- config

RECORD_ROOT_ROLES = ("decisions", "regressions")


def _record_roots(role: str, v) -> bool:
    return role in RECORD_ROOT_ROLES and isinstance(v, list) and all(isinstance(x, str) for x in v)


class Cfg:
    """genome.toml (or a legacy kb.toml) resolved against the project root."""

    def __init__(self, root: Path, data: dict, legacy: bool):
        self.root, self.legacy = root, legacy
        g = data.get("genome", {})
        mods = g.get("modules", LEGACY_MODULES if legacy else PROFILES["software"])
        bad = set(mods) - set(MODULES)
        if bad:
            die(f"unknown module(s) in config: {sorted(bad)} (known: {', '.join(MODULES)})")
        self.modules = {"core", *mods}
        # `[layout]` presence IS the enablement (Wave 5 Contract A): the section
        # opts the repo into the layout module's lint surface without a
        # modules-list edit — `enabled = false` still declares the module so
        # `lint --only layout` / `genome layout` resolve, and the checks
        # themselves read the flag and stay silent.
        if isinstance(data.get("layout"), dict):
            self.modules.add("layout")
        # Kernel v2 surfaces (SA4 §3.1): same presence-gate as [layout] — the
        # section opts the repo into the module without a modules-list edit, and
        # `enabled = false` still declares it so `--only <mod>` resolves while
        # the module's own checks read the flag and stay silent.
        for sec in ("contract", "structure", "admit", "memory", "domains"):
            if isinstance(data.get(sec), dict):
                self.modules.add(sec)
        raw = data.get("paths", {})
        self.declared = {k for k, v in raw.items() if isinstance(v, str) or _record_roots(k, v)}
        self.zones_declared = "zones" in data.get("records", {})
        # `decisions`/`regressions` may be a TOML list of dirs or glob patterns (federated
        # record roots, e.g. per-organ cores). `paths` keeps the FIRST entry — every
        # existing consumer sees the primary/write root; `record_dirs` expands the rest.
        self._record_entries = {k: list(v) for k, v in raw.items() if _record_roots(k, v)}
        self.paths = {**DEFAULT_PATHS, **{k: (v[0] if _record_roots(k, v) else v)
                                          for k, v in raw.items()
                                          if isinstance(v, str) or _record_roots(k, v)}}
        self.sec = {s: dict(data.get(s, {})) for s in tuple(CONFIG_KEYS) + ("paths", "project")}
        self.schema_version = int(g.get("schema_version", 0))
        # `[federation] parent` names the genome this scope inherits from (org → dept):
        # a path to its root or its genome.toml, resolved in `parent_cfg`.
        par = (data.get("federation") or {}).get("parent")
        self.parent = par if isinstance(par, str) else None
        self.kinds = dict(data.get("kinds", {}))
        self.views = dict(data.get("views", {}))
        # `[hooks.<cmd>]`, `[rules.<id>]`, `[typology.<class>]`, and `[skills.<name>]`
        # are open sub-tabled sections: their member names are the repo's own, so
        # they are stored whole, not key-checked. `[skills]` is the Wave-5 learn
        # surface (E21 consumes it; E20 only reserves the shape).
        self.hooks = data.get("hooks") or {}
        self.rules = data.get("rules") or {}
        self.typology = data.get("typology") or {}
        self.skills = data.get("skills") or {}
        self.unknown = [] if legacy else \
            [f"[{s}]" for s in data if s not in CONFIG_KEYS and s not in ("paths", "kinds", "views", "hooks", "rules", "typology", "skills")] + \
            [f"[paths] {k}" for k in raw if k not in DEFAULT_PATHS and k not in RETIRED_PATHS] + \
            [f"[{s}] {k}" for s, keys in CONFIG_KEYS.items() if isinstance(data.get(s), dict)
             for k in data[s] if k not in keys]
        for k in ("pointer_ignore", "dated_pattern"):  # legacy kb.toml kept these under [paths]
            if k in raw:
                self.sec["core"].setdefault(k, raw[k])

    def get(self, sec: str, key: str, default=None):
        return self.sec.get(sec, {}).get(key, default)

    def form(self, role: str) -> tuple[str, str]:
        v = self.paths[role]
        for f in ("overlay", "native"):
            if v.startswith(f + ":"):
                return f, v.split(":", 1)[1]
        return "file", v

    def path(self, role: str) -> Path:
        """The file a role lives in; a `path#heading` value (a register inside a section of a doc) names that file.
        For a multi-root record role this is the FIRST root — the write target; readers use `record_dirs`."""
        v = self.paths[role]
        return self.root / v.split(":", 1)[-1] if self.form(role)[0] != "file" \
            else (self.root / v.split("#", 1)[0])

    def record_dirs(self, role: str) -> list[Path]:
        """Every existing dir a record role spans: a TOML list may add glob roots
        (`organs/*/core/decisions`); `paths[role]` itself is always the primary dir."""
        entries = self._record_entries.get(role, [self.paths.get(role, "")])
        out: list[Path] = []
        for e in entries:
            e = e.split(":", 1)[-1].split("#", 1)[0]
            if any(c in e for c in "*?["):
                out += [d for d in sorted(self.root.glob(e)) if d.is_dir()]
            else:
                d = self.root / e
                if d.is_dir():
                    out.append(d)
        seen, dedup = set(), []
        for d in out:
            if d not in seen:
                seen.add(d)
                dedup.append(d)
        return dedup

    def has(self, role: str) -> bool:
        return self.form(role)[0] == "file" and self.path(role).exists()

    def require(self, role: str, cmd: str) -> Path:
        """Writers never follow a pointer note into a literal path."""
        form, target = self.form(role)
        if form != "file":
            die(f"the {role} role is {form}-owned ({target}) — `{cmd}` does not write it here")
        return self.path(role)

    def need(self, module: str) -> None:
        if module not in self.modules:
            die(f"module `{module}` is not enabled — add it to genome.toml [genome] modules")

    def rel(self, p: Path) -> str:
        try:
            return p.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)

    def globs(self, patterns) -> list[Path]:
        """Files matching root-relative `Path.glob` patterns (`**/x` for any depth). The ownership and bulk keys use
        `gmatch` instead (a pattern without `/` matches anywhere); `genome upgrade` will unify the two under schema_version 2."""
        out: list[Path] = []
        for g in patterns or []:
            out += [p for p in self.root.glob(g) if p.is_file()]
        return sorted(set(out))

    def ignore(self) -> set[str]:
        v = self.get("core", "pointer_ignore", "")
        return set(v.split() if isinstance(v, str) else v)

    def evidence_roots(self) -> list[Path]:
        """Extra roots a register's evidence tokens may resolve against, repo-relative.

        A federation or audit repo cites artifacts that live in SIBLING checkouts —
        `project-genome/scripts/genome`, `operant/.tmpwork/` — and without a declared
        root every one of them reads as a missing file. `evidence_roots = [".."]`
        says "paths here may live one level up"; each entry resolves against root.
        """
        v = self.get("core", "evidence_roots", [])
        if isinstance(v, str):
            v = v.split()
        return [(self.root / r).resolve() for r in v if isinstance(r, str) and r.strip()]

    def coord_root(self) -> Path:
        """The checkout the agents module's mutable state (boards, feed, seen marks) lives in: inside
        a linked git worktree that is the MAIN worktree — the coordination home — so flock guards one
        real inode, feed ids are minted once and the inbox is not per-worktree. Everywhere else it is
        root. The main worktree is trusted only when it carries this genome's config (a submodule's or
        bare repo's common dir does not, and a pruned main worktree must not strand the state)."""
        if getattr(self, "_coord", None) is None:
            home = self.root
            if (self.root / ".git").is_file():  # a linked worktree: .git is a file into <main>/.git/worktrees/<id>
                gitdir = sh(self.root, "git", "rev-parse", "--path-format=absolute", "--git-dir").strip()
                common = sh(self.root, "git", "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
                main = Path(common).resolve().parent if common else None
                if common and gitdir and common != gitdir and main \
                        and ((main / "genome.toml").is_file() or (main / "kb.toml").is_file()):
                    home = main
            self._coord = home
        return self._coord

    def coord(self, p: Path) -> Path:
        """Re-root a role path onto the coordination home (see coord_root)."""
        home = self.coord_root()
        return p if home == self.root else home / p.relative_to(self.root)


def deep_merge(base: dict, more: dict) -> dict:
    for k, v in more.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def _boundary_only(data: dict) -> bool:
    ws = data.get("workspace")
    return isinstance(ws, dict) and ws.get("boundary_only") is True


def find_cfg(start: Path | None = None) -> Cfg:
    p = (start or Path.cwd()).resolve()
    home = p if p.is_dir() else p.parent  # the dir whose config may bind; a file start binds its parent
    boundary = False
    for cand in [p, *p.parents]:
        for name, legacy in (("genome.toml", False), ("kb.toml", True)):
            f = cand / name
            if f.is_file():
                try:
                    data = tomllib.loads(f.read_text())
                    # [workspace] boundary_only: this genome.toml is a federation/workspace
                    # ROOT, not a repo. It still binds the directory that declares it; below
                    # that dir the upward walk must NOT capture a child repo that merely lives
                    # underneath — and the boundary is a wall, so the walk stops here rather
                    # than binding the child to a config above the workspace (OD-6).
                    if cand != home and _boundary_only(data):
                        boundary = True
                        break
                    # genome/kinds/*.toml (a blueprint's copy, or hand-written) deep-merge in name order, so an
                    # extension adds a relation to a base kind without restating it; genome.toml merges last and wins
                    layered: dict = {"kinds": {}, "views": {}}
                    for extra in sorted((cand / "genome" / "kinds").glob("*.toml")) if not legacy else []:
                        try:
                            more = tomllib.loads(extra.read_text())
                        except tomllib.TOMLDecodeError as e:
                            die(f"{extra}: {e}")
                        for sec in ("kinds", "views"):
                            deep_merge(layered[sec], more.get(sec, {}))
                    for sec in ("kinds", "views"):
                        data[sec] = deep_merge(layered[sec], data.get(sec, {}))
                    return Cfg(cand, data, legacy)
                except tomllib.TOMLDecodeError as e:
                    die(f"{f}: {e}")
        if boundary:
            break
    die("no genome.toml upward of cwd — run `genome init` at the project root")


def parent_cfg(cfg: Cfg):
    """The genome `[federation] parent` points at, or None. The parent may name its
    root or its genome.toml; a missing or unreadable parent is no parent, never a die —
    inheritance is a bonus, not a gate."""
    if not getattr(cfg, "parent", None):
        return None
    p = Path(cfg.parent)
    if not p.is_absolute():
        p = cfg.root / p
    try:
        p = p.resolve()
    except OSError:
        return None
    if p.is_file():
        p = p.parent
    # Quiet upward search: an absent parent is "no inheritance", not an error — unlike
    # find_cfg, which must die because the caller needed SOME genome.
    for cand in [p, *p.parents]:
        for name, legacy in (("genome.toml", False), ("kb.toml", True)):
            f = cand / name
            if f.is_file():
                try:
                    return Cfg(cand, tomllib.loads(f.read_text()), legacy)
                except (tomllib.TOMLDecodeError, OSError):
                    return None
    return None


# ---------------------------------------------------------------- canonical repo id (P1-2, OD-3)
#
# One deterministic ladder, matching memory-wire's BANK_IDENTITY.md so a genome
# repo-id and a memory bank-id name the same repository the same way:
#   1. [federation] repo_id  — the operator's explicit override, always wins
#   2. origin owner/repo     — parsed as TEXT from .git/config, never a subprocess
#   3. sanitized basename    — `kb-<slug>` for non-git KBs and kb-profiled roots
# The result is reused as the app-health cache filename under ~/.cache/genome/.

def _git_config_paths(root: Path) -> list[Path]:
    """Candidate `config` files for this checkout: `.git/config` for a normal repo,
    the resolved gitdir's config for a worktree/submodule (`.git` is a `gitdir:` file),
    and its `commondir` config when the gitdir is a linked worktree's own dir."""
    g = root / ".git"
    if g.is_dir():
        return [g / "config"]
    if not g.is_file():
        return []
    try:
        text = g.read_text(errors="replace")
    except OSError:
        return []
    m = re.search(r"^gitdir:\s*(\S+)\s*$", text, re.M)
    if not m:
        return []
    gd = Path(m.group(1))
    if not gd.is_absolute():
        gd = root / gd
    try:
        gd = gd.resolve()
    except OSError:
        return []
    out = [gd / "config"]
    try:
        common = (gd / "commondir").read_text(errors="replace").strip()
    except OSError:
        common = ""
    if common:
        cd = Path(common)
        if not cd.is_absolute():
            cd = gd / cd
        out.append(cd / "config")
    return out


def _origin_owner_repo(root: Path) -> str | None:
    """`owner/repo` from the `origin` remote's url, parsed as text — no subprocess.
    Handles https/ssh/scp-like urls (`git@host:owner/repo.git`); a local-path or
    missing remote yields None so the ladder falls through to the basename."""
    for cfgp in _git_config_paths(root):
        try:
            text = cfgp.read_text(errors="replace")
        except OSError:
            continue
        m = re.search(r'(?ms)^\[remote\s+"origin"\](.*?)(?=^\[|\Z)', text)
        if not m:
            continue
        u = re.search(r'(?m)^\s*url\s*=\s*"?([^"\n]+?)"?\s*$', m.group(1))
        if not u:
            continue
        url = u.group(1).strip()
        # scp-like `git@host:owner/repo` -> `git@host/owner/repo` so one split works
        if re.match(r"^[\w.-]+@[\w.-]+:", url):
            url = re.sub(r"^([\w.-]+@[\w.-]+):", r"\1/", url)
        # strip scheme+authority for http(s)/ssh/file urls; a bare local path has
        # no authority and must NOT be mistaken for owner/repo
        if "://" in url:
            url = url.split("://", 1)[1]
            url = url.split("/", 1)[1] if "/" in url else ""
        else:
            # no scheme: only scp-like (handled above) carries a host; anything else
            # (`/home/x/repo`, `../sibling`) is a local path -> no owner/repo
            if not re.match(r"^[\w.-]+@", url):
                return None
            url = url.split("/", 1)[1] if "/" in url else ""
        path = re.sub(r"\.git/?$", "", url.split("?", 1)[0].split("#", 1)[0]).strip("/")
        segs = [s for s in path.split("/") if s]
        if len(segs) >= 2:
            return f"{segs[-2]}-{segs[-1]}"
        return None
    return None


def repo_id(cfg: Cfg) -> str:
    """The canonical repo id (see ladder above). Deterministic: same checkout,
    same id, on every machine — which is what makes it safe as a cache filename."""
    v = cfg.get("federation", "repo_id")
    if isinstance(v, str) and v.strip():
        s = slugify(v.strip())
        if s:
            return s
    oid = _origin_owner_repo(cfg.root)
    if oid:
        return slugify(oid)
    base = slugify(cfg.root.name) or "repo"
    # non-git knowledge bases and kb-profiled roots get the `kb-` namespace so a
    # vault never collides with a code repo of the same basename
    prof = str((cfg.typology or {}).get("profile") or "")
    g = cfg.root / ".git"
    if not (g.is_dir() or g.is_file()) or prof == "kb-vault":
        return f"kb-{base}"
    return base


