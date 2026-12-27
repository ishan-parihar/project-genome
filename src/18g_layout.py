# ---------------------------------------------------------------- layout: [layout] topology guardrails (Wave 5 Contract A)
#
# `[layout]` is a closed config section (CONFIG_KEYS["layout"]) that is
# PRESENCE-GATED: a repo with no `[layout]` table gets zero layout checks, and
# `enabled = false` declares the section without running them. It answers one
# question — "does every file live where the repo said it should?" — with four
# rules shared verbatim between `genome lint` (whole-tree scan) and `genome
# guard` step 7 (single write target, via the pure `layout_verdict`):
#
#   E031  undeclared top-level dir, or a root-level code/config file outside
#         the allow-list
#   E032  undeclared nested code container: a dir at depth >= 1 holding
#         Cargo.toml / package.json / pyproject.toml / setup.py / go.mod that
#         no allowed_nested_globs / Cargo workspace member / allow entry covers
#   E033  canonical-home dual hierarchy: both sides of a declared
#         canonical_homes (alias -> canonical) pair exist
#   E035  graphify-out/ (or .graphify*) is TRACKED in git (lint only)
#   W031  advisories: child-dir fan-out over max_children_per_dir, a stale
#         Cargo workspace member glob, and a manifest the TOML subset cannot
#         parse (Python 3.10 floor — see layout_load_toml)
#
# E034 (locked managed skill) is guard-only and lives in 16g_guard.py; E036 /
# W032 are reserved rows for the learn kernel (E21, src/18h_learn.py).
#
# `genome layout allow|list|check` manages the machine-owned `allow` array —
# the ONLY writer of that key — with a comment-safe section edit, a
# verify-parse rollback, and an audit JSONL under XDG cache.


class LayoutTomlError(Exception):
    """The manifest uses TOML outside the subset `_mini_toml` can verify.

    Callers degrade to a W031 skip (layout) or a silent no-op (guard tiers) —
    never a crash, because a parser that cannot verify must not guess.
    """


# ---------------------------------------------------------------- mini TOML (Python 3.10 floor)
#
# The kernel imports `tomllib` at top level (3.11+), but the layout module's
# contract is a ~60-line subset parser for the two manifest shapes genome
# reads outside genome.toml: Cargo.toml `[workspace]` members/exclude and
# tiers.toml `[skills."name"]` tier tables. It handles section headers
# (dotted, quoted segments), `key = value` with basic/literal strings, ints,
# floats, bools, arrays and inline tables — including multiline collections —
# and comments. Multiline strings, dates, array-of-tables and anything else
# raise LayoutTomlError so the caller skips with W031 instead of mis-parsing.

def _mini_toml(text: str) -> dict:
    doc: dict = {}
    cur = doc
    lines = text.splitlines()
    i = 0

    def err(n: int):
        raise LayoutTomlError(f"line {n}: TOML outside the layout-parseable subset")

    def collect(first: str, start: int) -> tuple[str, int]:
        """Join physical lines until [ ] { } balance outside strings/comments."""
        buf, j = first, start
        while _toml_depth(buf) > 0:
            if j >= len(lines):
                err(j)
            buf += "\n" + lines[j]
            j += 1
        return buf, j

    while i < len(lines):
        raw = lines[i]
        i += 1
        line = _toml_strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("["):
            if line.startswith("[[") or not line.rstrip().endswith("]"):
                err(i)
            inner = line[1:line.rindex("]")].strip()
            if not inner:
                err(i)
            cur = doc
            for part in _toml_dotted(inner):
                if part in cur and not isinstance(cur[part], dict):
                    err(i)
                cur = cur.setdefault(part, {})
            continue
        m = re.match(r'^("[^"]*"|\'[^\']*\'|[A-Za-z0-9_-]+)\s*=\s*(.*)$', line)
        if not m:
            err(i)
        key = _toml_key(m.group(1))
        buf, j = collect(m.group(2), i)
        i = j
        val, pos = _toml_value(buf.strip(), 0)
        if _toml_strip_comment(buf[pos:]).strip():
            err(i)
        cur[key] = val
    return doc


def _toml_strip_comment(s: str) -> str:
    """`s` up to the first `#` outside a string (comments never nest)."""
    instr = None
    i = 0
    while i < len(s):
        c = s[i]
        if instr:
            if instr == '"' and c == "\\":
                i += 2
                continue
            if c == instr:
                instr = None
        elif c in "\"'":
            instr = c
        elif c == "#":
            return s[:i]
        i += 1
    return s


def _toml_depth(s: str) -> int:
    """Unclosed [ ] { } count, ignoring string contents and comments."""
    instr = None
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if instr:
            if instr == '"' and c == "\\":
                i += 2
                continue
            if c == instr:
                instr = None
        elif c in "\"'":
            instr = c
        elif c == "#":
            break
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
        i += 1
    return depth


def _toml_dotted(s: str) -> list[str]:
    """Split a section path on dots outside quotes: a.b."c d" -> [a,b,c d]."""
    out, cur, instr = [], "", None
    i = 0
    while i < len(s):
        c = s[i]
        if instr:
            if instr == '"' and c == "\\":
                cur += s[i:i + 2]
                i += 2
                continue
            if c == instr:
                instr = None
            else:
                cur += c
        elif c in "\"'":
            instr = c
        elif c == ".":
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    out.append(cur.strip())
    return [_toml_key(p) for p in out if p]


def _toml_key(tok: str) -> str:
    tok = tok.strip()
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        body = tok[1:-1]
        if tok[0] == '"':
            return _toml_basic_unescape(body)
        return body
    return tok


def _toml_basic_unescape(s: str) -> str:
    def rep(m):
        c = m.group(1)
        return {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'",
                "b": "\b", "f": "\f"}.get(c, c)
    return re.sub(r'\\(u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)',
                  lambda m: rep(m) if len(m.group(1)) == 1 else chr(int(m.group(1)[1:], 16)),
                  s)


def _toml_value(s: str, pos: int):
    while pos < len(s) and s[pos] in " \t\n":
        pos += 1
    if pos >= len(s):
        raise LayoutTomlError("missing value")
    c = s[pos]
    if c == '"':
        if s.startswith('"""', pos):
            raise LayoutTomlError("multiline strings are outside the subset")
        out, pos = [], pos + 1
        while pos < len(s):
            ch = s[pos]
            if ch == "\\":
                out.append(s[pos:pos + 2])
                pos += 2
                continue
            if ch == '"':
                return _toml_basic_unescape("".join(out)), pos + 1
            if ch == "\n":
                raise LayoutTomlError("unterminated string")
            out.append(ch)
            pos += 1
        raise LayoutTomlError("unterminated string")
    if c == "'":
        if s.startswith("'''", pos):
            raise LayoutTomlError("multiline strings are outside the subset")
        end = s.find("'", pos + 1)
        if end < 0 or "\n" in s[pos + 1:end]:
            raise LayoutTomlError("unterminated literal string")
        return s[pos + 1:end], end + 1
    if c == "[":
        arr, pos = [], pos + 1
        while True:
            while pos < len(s) and s[pos] in " \t\n,":
                pos += 1
            if pos < len(s) and s[pos] == "]":
                return arr, pos + 1
            v, pos = _toml_value(s, pos)
            arr.append(v)
            while pos < len(s) and s[pos] in " \t\n":
                pos += 1
            if pos < len(s) and s[pos] == ",":
                pos += 1
                continue
            if pos < len(s) and s[pos] == "]":
                return arr, pos + 1
            raise LayoutTomlError("bad array")
    if c == "{":
        tbl, pos = {}, pos + 1
        while True:
            while pos < len(s) and s[pos] in " \t\n,":
                pos += 1
            if pos < len(s) and s[pos] == "}":
                return tbl, pos + 1
            km = re.match(r'("[^"]*"|\'[^\']*\'|[A-Za-z0-9_-]+)\s*=', s[pos:])
            if not km:
                raise LayoutTomlError("bad inline table")
            k = _toml_key(km.group(1))
            v, pos = _toml_value(s, pos + km.end())
            tbl[k] = v
            while pos < len(s) and s[pos] in " \t\n":
                pos += 1
            if pos < len(s) and s[pos] == ",":
                pos += 1
                continue
            if pos < len(s) and s[pos] == "}":
                return tbl, pos + 1
            raise LayoutTomlError("bad inline table")
    m = re.match(r"[^\s,\]}#]+", s[pos:])
    if not m:
        raise LayoutTomlError("bad value")
    tok = m.group(0)
    pos += len(tok)
    if tok == "true":
        return True, pos
    if tok == "false":
        return False, pos
    if re.fullmatch(r"[+-]?\d[\d_]*", tok):
        return int(tok.replace("_", ""), 10), pos
    if re.fullmatch(r"[+-]?\d[\d_]*\.\d[\d_]*", tok):
        try:
            return float(tok.replace("_", "")), pos
        except ValueError:
            raise LayoutTomlError(f"bad number {tok!r}")
    # dates, hex, exponents, bare words — all outside the verifiable subset
    raise LayoutTomlError(f"value outside the subset: {tok!r}")


def layout_loads(text: str) -> dict:
    """Parse TOML text: tomllib when present, the subset parser on the 3.10
    floor. Any parse failure raises LayoutTomlError — uniform for callers."""
    try:
        import tomllib as _t
    except ImportError:
        _t = None
    if _t is not None:
        try:
            return _t.loads(text)
        except _t.TOMLDecodeError as e:
            raise LayoutTomlError(str(e)) from e
    try:
        return _mini_toml(text)
    except LayoutTomlError:
        raise
    except Exception as e:
        raise LayoutTomlError(str(e)) from e


def layout_load_toml(path: Path) -> dict:
    return layout_loads(read(path))


# ---------------------------------------------------------------- [layout] resolution

_LAYOUT_KINDS = ("rust-workspace", "python", "ts-next", "kb-docs",
                 "infra-docker", "library", "mixed")

# Kind defaults (Contract A.1): allowed_top_dirs delta, allowed_top_files
# GLOBS (fnmatch on the basename), allowed_nested_globs (gmatch dialect).
# `mixed` is the union of every kind — the weakest gate, for repos where
# auto-detection cannot decide.
_LAYOUT_KIND_DEFAULTS = {
    "rust-workspace": {
        "dirs": ("crates", "src", "tests", "benches", "examples", "xtask"),
        "files": ("Cargo.toml", "Cargo.lock", "rust-toolchain",
                  "rust-toolchain.toml", "rustfmt.toml", "clippy.toml",
                  ".cargo"),
        "nested": ("crates/*",),
    },
    "python": {
        "dirs": ("src", "tests", "scripts", "project_genome"),
        "files": ("pyproject.toml", "setup.py", "setup.cfg", "requirements*.txt",
                  "Pipfile", "Pipfile.lock", "poetry.lock", "uv.lock",
                  "pytest.ini", "tox.ini", "conftest.py", "MANIFEST.in",
                  ".python-version"),
        "nested": ("src/*",),
    },
    "ts-next": {
        "dirs": ("src", "app", "pages", "components", "lib", "packages", "apps"),
        "files": ("package.json", "package-lock.json", "pnpm-lock.yaml",
                  "yarn.lock", "tsconfig*.json", "jsconfig*.json", "next-env.d.ts",
                  "components.json", "eslint.config.*", ".eslintrc*",
                  "eslint.config.js", "eslint.config.mjs", "eslint.config.ts",
                  "eslint.config.cjs", "prettier.config.*", ".prettierrc*",
                  "tailwind.config.*", "postcss.config.*",
                  "vitest.config.*", "jest.config.*", "playwright.config.*",
                  "next.config.*", "nuxt.config.*", "vite.config.*",
                  "turbo.json", "nx.json", "lerna.json", "pnpm-workspace.yaml",
                  "middleware.ts", "middleware.js", "instrumentation.ts"),
        "nested": ("packages/*", "apps/*"),
    },
    "kb-docs": {
        "dirs": ("docs", "kb", "notes", "research"),
        "files": (),
        "nested": (),
    },
    "infra-docker": {
        "dirs": ("docker", "deploy", "infra", "compose", "charts", "manifests"),
        "files": ("Dockerfile*", "docker-compose*.y*ml", "compose*.y*ml",
                  "*-compose.y*ml", ".dockerignore", "Chart.yaml",
                  "values.y*ml", "kustomization.y*ml"),
        "nested": (),
    },
    "library": {
        "dirs": ("src", "lib", "include", "tests", "examples"),
        "files": ("Makefile", "CMakeLists.txt", "meson.build", "configure",
                  "configure.ac", "VERSION", "CHANGELOG", "LICENSE*",
                  "COPYING*", "NOTICE*", "AUTHORS*"),
        "nested": (),
    },
}
_LAYOUT_KIND_DEFAULTS["mixed"] = {
    "dirs": tuple(dict.fromkeys(d for k in ("rust-workspace", "python", "ts-next",
                                             "kb-docs", "infra-docker", "library")
                                for d in _LAYOUT_KIND_DEFAULTS[k]["dirs"])),
    "files": tuple(dict.fromkeys(f for k in ("rust-workspace", "python", "ts-next",
                                              "kb-docs", "infra-docker", "library")
                                 for f in _LAYOUT_KIND_DEFAULTS[k]["files"])),
    "nested": tuple(dict.fromkeys(n for k in ("rust-workspace", "python", "ts-next",
                                               "kb-docs", "infra-docker", "library")
                                  for n in _LAYOUT_KIND_DEFAULTS[k]["nested"])),
}

# Root files every repo may carry without declaring them: the genome config
# itself, universal dotfiles, and generic build entrypoints. Doc extensions
# (.md/.txt/...) and asset extensions are exempt wholesale — a root document
# is not a topology violation.
_LAYOUT_BASE_FILE_GLOBS = (
    "genome.toml", "kb.toml", "Makefile", "GNUmakefile", "makefile", "justfile",
    "Justfile", "Rakefile", "Taskfile.yml", "Taskfile.yaml", "SConstruct",
    "SConscript", "Wscript", "WORKSPACE", "WORKSPACE.bazel", "BUILD",
    "BUILD.bazel", ".gitignore", ".gitattributes", ".gitmodules", ".editorconfig",
    ".mailmap", ".git-blame-ignore-revs", "LICENSE*", "LICENCE*", "COPYING*",
    "NOTICE*", "AUTHORS*", "CREDITS*", "PATENTS*", "TODO", "CHANGELOG",
    "HISTORY", "NEWS", "README", "INSTALL",
    # kernel runtime litter: Guarded's sidecar locks and atomic-write temps are
    # never project truth, same class as .gitignore itself
    "*.genome-lock", "*.genome-tmp",
)
_LAYOUT_DOC_EXTS = {".md", ".markdown", ".txt", ".rst", ".adoc", ".org",
                    ".csv", ".tsv"}
_LAYOUT_ASSET_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp", ".avif", ".bmp",
    ".pdf", ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".tar", ".jar", ".war",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".wav", ".ogg",
    ".mov", ".webm", ".flac", ".bin", ".dat", ".db", ".sqlite", ".sqlite3",
    ".parquet", ".npy", ".npz", ".onnx", ".wasm", ".exe", ".dll", ".so",
    ".dylib", ".o", ".a", ".class", ".pyc",
}

# A dir at depth >= 1 holding one of these IS a code container (E032).
_LAYOUT_CONTAINER_MANIFESTS = ("Cargo.toml", "package.json", "pyproject.toml",
                               "setup.py", "go.mod")

_LAYOUT_DEFAULT_IGNORE = ("vendor/**", "**/target/**", "node_modules/**",
                          "external-repos/**", ".genome/**", "graphify-out/**")

_ALLOW_KINDS = ("crate", "module", "component", "dir")


def _layout_table(cfg: Cfg) -> dict | None:
    """The active `[layout]` table, or None when absent / `enabled = false`."""
    sec = cfg.sec.get("layout")
    if not isinstance(sec, dict) or not sec:
        return None
    en = sec.get("enabled", True)
    if en is False or (isinstance(en, str)
                       and en.strip().lower() in ("false", "no", "0", "off")):
        return None
    return sec


def _layout_raw_table(cfg: Cfg) -> dict:
    """The declared `[layout]` table whether or not it is enabled — `layout
    list`/`allow` read declarations, not verdicts."""
    sec = cfg.sec.get("layout")
    return sec if isinstance(sec, dict) else {}


def _layout_list(sec: dict, key: str) -> list:
    v = sec.get(key)
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _layout_detect_kind(cfg: Cfg) -> str:
    """Auto-detection order (Contract A.1): first hit wins, else `mixed`."""
    r = cfg.root
    ct = r / "Cargo.toml"
    if ct.is_file() and re.search(r"(?m)^\s*\[workspace\]\s*$", read(ct)):
        return "rust-workspace"
    if (r / "package.json").is_file() and any(r.glob("tsconfig*.json")):
        return "ts-next"
    if (r / "pyproject.toml").is_file() or (r / "setup.py").is_file() \
            or any(r.glob("requirements*.txt")):
        return "python"
    docker = any(fnmatch.fnmatch(e.name.lower(), p)
                 for e in _safe_iterdir(r)
                 for p in ("dockerfile*", "*compose*.yml", "*compose*.yaml"))
    if docker:
        return "infra-docker"
    ents = [e for e in _safe_iterdir(r) if not e.name.startswith(".")]
    if ents:
        md = sum(1 for e in ents
                 if e.suffix.lower() in (".md", ".markdown"))
        if md / len(ents) > 0.8:
            return "kb-docs"
    return "mixed"


def _safe_iterdir(d: Path) -> list[Path]:
    try:
        return list(d.iterdir())
    except OSError:
        return []


def _layout_kind(cfg: Cfg, sec: dict) -> str:
    k = str(sec.get("kind") or "auto").strip().lower()
    if k in _LAYOUT_KINDS:
        return k  # an explicit kind — including `mixed` — wins outright
    return _layout_detect_kind(cfg)  # "auto" or an unknown spelling detects


def _role_topology(cfg: Cfg) -> tuple[set, set]:
    """(allowed top-level dir names, allowed root file names) contributed by
    [paths]/DEFAULT_PATHS role declarations — the base set every kind shares."""
    tops: set = set()
    files: set = set()
    for v in cfg.paths.values():
        if not isinstance(v, str):
            continue
        for pre in ("native:", "overlay:"):
            if v.startswith(pre):
                v = v[len(pre):]
        v = v.split("#", 1)[0].strip().strip("/")
        if not v:
            continue
        if "/" in v:
            tops.add(v.split("/", 1)[0])
        else:
            files.add(v)
            tops.add(v)  # harmless: no dir shares a role file's name
    return tops, files


class _LayoutCtx:
    """Everything the predicates need, resolved once per Cfg."""

    def __init__(self, cfg: Cfg, sec: dict):
        self.cfg = cfg
        self.kind = _layout_kind(cfg, sec)
        kd = _LAYOUT_KIND_DEFAULTS[self.kind]
        role_tops, role_files = _role_topology(cfg)
        self.top_dirs = set(kd["dirs"]) | set(_layout_list(sec, "allowed_top_dirs")) | role_tops
        self.top_file_pats = (list(kd["files"]) + _layout_list(sec, "allowed_top_files")
                              + sorted(role_files) + list(_LAYOUT_BASE_FILE_GLOBS))
        self.nested = list(kd["nested"]) + _layout_list(sec, "allowed_nested_globs")
        ig = sec.get("ignore_globs")
        self.ignore = [str(x) for x in ig] if isinstance(ig, list) \
            else list(_LAYOUT_DEFAULT_IGNORE)
        # Kernel v2 (SA4 §6.5): active domain packs may contribute ephemeral
        # ignore globs (.lake/ and friends) via their [layout] ignore_globs.
        # The helper self-gates on [domains]/[structure] presence, so a v1
        # repo's ignore set is byte-identical (G1); additive-only, deduped.
        for x in _domain_pack_ignore_globs(cfg):
            if x not in self.ignore:
                self.ignore.append(x)
        try:
            self.max_children = int(sec.get("max_children_per_dir", 12))
        except (TypeError, ValueError):
            self.max_children = 12
        homes = sec.get("canonical_homes")
        self.homes = {str(k): str(v) for k, v in homes.items()} \
            if isinstance(homes, dict) else {}
        self.allow = [e for e in (sec.get("allow") or []) if isinstance(e, dict)]
        # Cargo workspace cross-check: parsed lazily-tolerantly; a manifest the
        # subset cannot read is a W031 in lint and "no member info" in verdicts.
        self.ws_members: list = []
        self.ws_exclude: list = []
        self.ws_error = False
        ct = cfg.root / "Cargo.toml"
        if ct.is_file():
            try:
                doc = layout_load_toml(ct)
                ws = doc.get("workspace")
                if isinstance(ws, dict):
                    mem = ws.get("members", ["."])
                    exc = ws.get("exclude", [])
                    self.ws_members = [str(m) for m in mem] if isinstance(mem, list) else []
                    self.ws_exclude = [str(m) for m in exc] if isinstance(exc, list) else []
            except LayoutTomlError:
                self.ws_error = True
            except OSError:
                pass


def _layout_ctx(cfg: Cfg, sec: dict) -> _LayoutCtx:
    cached = getattr(cfg, "_layout_ctx", None)
    if cached is not None and cached[0] is sec:
        return cached[1]
    ctx = _LayoutCtx(cfg, sec)
    try:
        cfg._layout_ctx = (sec, ctx)
    except Exception:
        pass
    return ctx


# ---------------------------------------------------------------- shared predicates

def _layout_ignored(ctx: _LayoutCtx, rel: str, is_dir: bool = False) -> bool:
    for p in ctx.ignore:
        if gmatch(rel, p, ctx.cfg):
            return True
        # A dir whose whole subtree is ignored (`node_modules/**`) is itself
        # ignored: probe with a placeholder child.
        if is_dir and gmatch(rel + "/.", p, ctx.cfg):
            return True
    return False


def _top_dir_allowed(ctx: _LayoutCtx, top: str) -> bool:
    if top.startswith(".") or top in HEAVY_DIRS:
        return True
    if top in ctx.top_dirs:
        return True
    if any(p == top or p.startswith(top + "/") for p in ctx.nested):
        return True
    # `kind=dir` allow entries satisfy E031 for their top-level dir.
    for e in ctx.allow:
        if str(e.get("kind")) == "dir":
            ep = _norm_rel(str(e.get("path") or ""))
            if ep and ep.split("/", 1)[0] == top:
                return True
    return _layout_ignored(ctx, top, is_dir=True)


def _root_file_allowed(ctx: _LayoutCtx, name: str) -> bool:
    ext = Path(name).suffix.lower()
    if ext in _LAYOUT_DOC_EXTS or ext in _LAYOUT_ASSET_EXTS:
        return True
    if any(fnmatch.fnmatchcase(name, p) for p in ctx.top_file_pats):
        return True
    # An `allow` entry naming this exact root file exempts it — `genome layout
    # allow stray.py --kind dir --reason "…"` is the documented escape hatch
    # for a root file no glob covers (kind names the THING, dir covers files).
    for e in ctx.allow:
        if _norm_rel(str(e.get("path") or "")) == name:
            return True
    return _layout_ignored(ctx, name)


def _cargo_glob_match(d: str, pat: str) -> bool:
    """Cargo member/exclude glob -> fullmatch on a repo-relative dir path.
    `*`/`?` stay inside a segment, `**` crosses them (same dialect as gmatch,
    minus the schema-1 slashless quirk — member patterns are workspace-relative)."""
    rx = "".join("(?:.*/)?" if tok == "**/" else ".*" if tok == "**"
                 else "[^/]*" if tok == "*" else "[^/]" if tok == "?"
                 else re.escape(tok)
                 for tok in re.findall(r"\*\*/?|\*|\?|[^*?]+", pat))
    return re.fullmatch(rx, d) is not None


def _container_allowed(ctx: _LayoutCtx, d: str) -> bool:
    """May dir `d` (depth >= 1) hold a code container? Cargo `exclude` wins
    over `members`; members match the package dir exactly (no subtree
    inheritance — a nested manifest inside a member is a different package)."""
    if any(_cargo_glob_match(d, p) for p in ctx.ws_exclude):
        return True
    if any(_cargo_glob_match(d, p) for p in ctx.ws_members):
        return True
    # allowed_nested_globs / kind nested globs: the container itself or any
    # ancestor may match — an allowed subtree's inner packages are covered.
    parts = d.split("/")
    for i in range(1, len(parts) + 1):
        anc = "/".join(parts[:i])
        if any(gmatch(anc, p, ctx.cfg) for p in ctx.nested):
            return True
    for e in ctx.allow:
        if str(e.get("kind")) in ("crate", "module", "component"):
            ep = _norm_rel(str(e.get("path") or ""))
            if ep and (d == ep or d.startswith(ep + "/")):
                return True
    return False


def _canonical_remap(ctx: _LayoutCtx, rel: str) -> str | None:
    """The canonical-home suggestion for `rel`, or None. A path under an
    alias maps onto the canonical target; the mapping is unambiguous because
    canonical_homes keys are distinct paths."""
    for alias, canon in ctx.homes.items():
        a, c = _norm_rel(alias).rstrip("/"), _norm_rel(canon).rstrip("/")
        if not a or not c or a == c:
            continue
        if rel == a or rel.startswith(a + "/"):
            suffix = rel[len(a):]
            return c + suffix
    return None


def _under(rel: str, d: str) -> bool:
    d = d.rstrip("/")
    return rel == d or rel.startswith(d + "/")


def layout_verdict(cfg: Cfg, rel_path) -> tuple:
    """(code, canonical_suggestion) for one repo-relative write target — the
    pure predicate `genome guard` step 7 and `genome layout check` share.
    Returns (None, None) when [layout] is absent/disabled or the path is
    ignored. Check order is most-specific first: E033, then E032, then E031."""
    sec = _layout_table(cfg)
    if sec is None:
        return (None, None)
    rel = _norm_rel(str(rel_path))
    if not rel or rel == ".." or rel.startswith("../") or rel.startswith("/"):
        return (None, None)
    ctx = _layout_ctx(cfg, sec)
    if _layout_ignored(ctx, rel):
        return (None, None)
    # E033: the target sits inside either side of a live dual hierarchy.
    for alias, canon in ctx.homes.items():
        a, c = _norm_rel(str(alias)).rstrip("/"), _norm_rel(str(canon)).rstrip("/")
        if not a or not c or a == c:
            continue
        if (cfg.root / a).is_dir() and (cfg.root / c).is_dir() \
                and (_under(rel, a) or _under(rel, c)):
            return ("E033", _canonical_remap(ctx, rel))
    # E032: a container manifest at depth >= 1 that nothing declared covers.
    # The manifest being WRITTEN counts: `crates/foo/Cargo.toml` makes
    # `crates/foo` a container even before the file exists on disk.
    parts = rel.split("/")
    if len(parts) >= 2:
        base = parts[-1]
        dir_parts = parts[:-1]
        container_dirs = ["/".join(dir_parts[:i]) for i in range(1, len(dir_parts) + 1)]
        if base in _LAYOUT_CONTAINER_MANIFESTS and dir_parts:
            container_dirs.append("/".join(dir_parts))
        for d in dict.fromkeys(container_dirs):
            has_manifest = base in _LAYOUT_CONTAINER_MANIFESTS and d == "/".join(dir_parts) \
                or any((cfg.root / d / m).is_file() for m in _LAYOUT_CONTAINER_MANIFESTS)
            if has_manifest and not _container_allowed(ctx, d):
                return ("E032", None)
    # E031: undeclared top-level dir, or undeclared root code/config file.
    if "/" not in rel:
        if (cfg.root / rel).is_dir():
            if not _top_dir_allowed(ctx, rel):
                return ("E031", _canonical_remap(ctx, rel))
        elif not _root_file_allowed(ctx, rel):
            return ("E031", _canonical_remap(ctx, rel))
    else:
        top = rel.split("/", 1)[0]
        if not _top_dir_allowed(ctx, top):
            return ("E031", _canonical_remap(ctx, rel))
    return (None, None)


# ---------------------------------------------------------------- lint (whole-tree scan)

def _layout_walk(cfg: Cfg, ctx: _LayoutCtx):
    """(dir_rel, [child dir rels]) for every non-ignored directory, root
    first. Dot-dirs, HEAVY_DIRS and ignored dirs are pruned, not descended."""
    out = []
    stack = [("", cfg.root)]
    while stack:
        rel, d = stack.pop()
        dirs = []
        for e in _safe_iterdir(d):
            if e.name.startswith(".") or e.name in HEAVY_DIRS or e.is_symlink():
                continue
            if not e.is_dir():
                continue
            erel = f"{rel}/{e.name}" if rel else e.name
            if _layout_ignored(ctx, erel, is_dir=True):
                continue
            dirs.append((erel, e))
        out.append((rel, dirs))
        for erel, e in dirs:
            stack.append((erel, e))
    return out


def lint_layout_topology(cfg: Cfg) -> list[str]:
    """The `[layout]` lint surface (E031/E032/E033/E035, W031 advisories).
    Presence-gated: no `[layout]` table or `enabled = false` -> no findings."""
    sec = _layout_table(cfg)
    if sec is None:
        return []
    ctx = _layout_ctx(cfg, sec)
    out: list[str] = []
    # E031 — top-level dirs and root code/config files.
    for e in _safe_iterdir(cfg.root):
        if e.name.startswith("."):
            continue
        rel = e.name
        if e.is_dir():
            if e.is_symlink() or e.name in HEAVY_DIRS:
                continue
            if not _top_dir_allowed(ctx, rel):
                sugg = _canonical_remap(ctx, rel + "/")
                out.append(f"E031 {rel}/: undeclared top-level directory"
                           + (f" — canonical home is `{sugg}`" if sugg else
                              " — declare it in [layout] allowed_top_dirs or `genome layout allow "
                              f"{rel} --kind dir --reason \"...\"`"))
        elif e.is_file():
            if not _root_file_allowed(ctx, rel):
                out.append(f"E031 {rel}: undeclared root-level code/config file"
                           " — move it under a declared dir or `genome layout allow "
                           f"{rel} --kind dir --reason \"...\"`")
    # E032 + W031 fan-out — the pruned walk.
    cargo_dirs: set[str] = set()
    for rel, dirs in _layout_walk(cfg, ctx):
        if rel:
            if any((cfg.root / rel / m).is_file() for m in _LAYOUT_CONTAINER_MANIFESTS):
                if (cfg.root / rel / "Cargo.toml").is_file():
                    cargo_dirs.add(rel)
                if not _container_allowed(ctx, rel):
                    mans = [m for m in _LAYOUT_CONTAINER_MANIFESTS
                            if (cfg.root / rel / m).is_file()]
                    out.append(f"E032 {rel}/: undeclared nested code container "
                               f"({', '.join(mans)}) — declare it in "
                               "[layout] allowed_nested_globs or `genome layout allow "
                               f"{rel} --kind crate|module|component --reason \"...\"`")
        if len(dirs) > ctx.max_children:
            shown = ", ".join(sorted(d for d, _ in dirs)[:6])
            out.append(f"W031 {rel or '.'}/: {len(dirs)} child directories "
                       f"> max_children_per_dir={ctx.max_children} ({shown}…) — "
                       "group them into sub-trees")
    # E033 — canonical-home dual hierarchies (ALL declared pairs, root or nested).
    for alias, canon in ctx.homes.items():
        a, c = _norm_rel(str(alias)).rstrip("/"), _norm_rel(str(canon)).rstrip("/")
        if not a or not c or a == c:
            continue
        if (cfg.root / a).is_dir() and (cfg.root / c).is_dir():
            out.append(f"E033 dual canonical home: `{a}/` and `{c}/` both exist — "
                       f"keep `{c}/` as the single home and archive `{a}/`")
    # E035 — graphify output tracked in git (is_git only).
    if is_git(cfg):
        bad = set()
        for f in tracked_committed(cfg):
            top = f.split("/", 1)[0]
            if top == "graphify-out" or top.startswith(".graphify"):
                bad.add(top)
        for top in sorted(bad):
            out.append(f"E035 `{top}/` is tracked in git — `git rm -r --cached {top}` "
                       "and add it to .gitignore (graph output is regenerable)")
    # W031 — Cargo cross-check advisories.
    if ctx.ws_error:
        out.append("W031 Cargo.toml uses TOML features the layout parser cannot "
                   "verify — layout check skipped for this file")
    elif ctx.ws_members:
        for pat in ctx.ws_members:
            if pat in (".", ""):
                continue
            if not any(_cargo_glob_match(d, pat) for d in cargo_dirs):
                out.append(f"W031 Cargo.toml workspace member `{pat}` matches no "
                           "directory — stale member glob")
    return out


# ---------------------------------------------------------------- `genome layout` CLI

def _layout_allow_entries(cfg: Cfg) -> list[dict]:
    return [e for e in (_layout_raw_table(cfg).get("allow") or [])
            if isinstance(e, dict)]


def _toml_escape(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") \
        .replace("\t", "\\t") + '"'


def _allow_entry_toml(e: dict) -> str:
    """One canonical inline-table line for an allow entry: path/kind/reason
    first, any extra keys sorted after (the machine-managed zone owns the
    array; hand comments inside it do not survive a rewrite — documented)."""
    keys = [k for k in ("path", "kind", "reason") if k in e]
    keys += sorted(k for k in e if k not in ("path", "kind", "reason"))
    parts = ", ".join(f"{k} = {_toml_escape(str(e[k]))}" for k in keys)
    return "  { " + parts + " },"


def _allow_block(entries: list[dict]) -> str:
    if not entries:
        return "allow = []\n"
    return "allow = [\n" + "".join(_allow_entry_toml(e) + "\n" for e in entries) + "]\n"


def _layout_find_section(lines: list[str]) -> tuple[int, int] | None:
    """(header_idx, end_idx) of the `[layout]` section — end is the next
    top-level `[` header or EOF. `[layout.*]` subtables end it correctly."""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^\s*\[\s*layout\s*\]\s*(#.*)?$", ln):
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


def _layout_rewrite_allow(text: str, entries: list[dict]) -> str | None:
    """Comment-safe `[layout] allow` rewrite: every line outside the `allow`
    array is preserved byte-for-byte; the array itself is regenerated in
    canonical form. Returns None when the section shape is not rewritable."""
    lines = text.splitlines(keepends=True)
    span = _layout_find_section(lines)
    block = _allow_block(entries)
    if span is None:
        sep = "" if (not text or text.endswith("\n")) else "\n"
        return text + sep + "\n[layout]\n" + block if text.strip() \
            else text + "[layout]\n" + block
    start, end = span
    ai = None
    for i in range(start + 1, end):
        if re.match(r"^\s*allow\s*=", lines[i]):
            ai = i
            break
    if ai is None:
        lines.insert(start + 1, block)
        return "".join(lines)
    # find the line where the array's [ ] balance returns to zero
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


def _layout_cfg_file(cfg: Cfg) -> Path | None:
    for name in ("genome.toml", "kb.toml"):
        f = cfg.root / name
        if f.is_file():
            return f
    return None


def _layout_audit(cfg: Cfg, entry: dict) -> None:
    """Append the allow audit row to XDG cache — runtime state, never
    repo-tracked; the durable audit is the `reason` inside genome.toml."""
    try:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
        adir = base / "genome" / "layout-audit"
        adir.mkdir(parents=True, exist_ok=True)
        prev = sh(cfg.root, "git", "rev-parse", "HEAD").strip() or "none"
        row = {"ts": time.time(), "repo": repo_id(cfg), "actor": "cli",
               "prev_sha": prev, **entry}
        with open(adir / f"{repo_id(cfg)}.jsonl", "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass  # audit is best-effort; the committed reason is the real trail


def cmd_layout(args) -> None:
    cfg = find_cfg()
    sub = getattr(args, "layout_cmd", None)
    if sub == "allow":
        return _layout_allow(cfg, args)
    if sub == "list":
        return _layout_list_cmd(cfg, args)
    if sub == "check":
        return _layout_check(cfg, args)
    die("genome layout needs a subcommand: allow | list | check", ERR)


def _layout_allow(cfg: Cfg, args) -> None:
    path = _norm_rel(str(getattr(args, "path", "") or ""))
    # `..` is rejected as a SEGMENT anywhere (`foo/../bar` escapes just as
    # surely as `../bar`); _norm_rel strips leading `./` and `/` but never
    # collapses dotdot, so the check must see every segment.
    if not path or ".." in path.split("/") or path.startswith("/"):
        die("layout allow needs a repo-relative path (posix, no `..` segments, no leading /)", ERR)
    kind = str(getattr(args, "kind", "") or "")
    if kind not in _ALLOW_KINDS:
        die(f"layout allow --kind must be one of {', '.join(_ALLOW_KINDS)}", ERR)
    reason = str(getattr(args, "reason", "") or "").strip()
    if not (1 <= len(reason) <= 200):
        die("layout allow --reason is required, non-empty, <= 200 chars "
            "(the reason IS the audit trail)", ERR)
    cfgfile = _layout_cfg_file(cfg)
    if cfgfile is None:
        die("no genome.toml/kb.toml at the repo root — run `genome init` first", ERR)
    text = read(cfgfile)
    try:
        doc = layout_loads(text)
    except LayoutTomlError as e:
        die(f"{cfgfile.name}: {e} — `layout allow` refuses to edit a file it cannot verify", ERR)
    lay = doc.get("layout") if isinstance(doc.get("layout"), dict) else {}
    entries = [dict(e) for e in (lay.get("allow") or []) if isinstance(e, dict)]
    new_entry = {"path": path, "kind": kind, "reason": reason}
    dup = next((e for e in entries
                if e.get("path") == path and e.get("kind") == kind), None)
    if dup is not None:
        if getattr(args, "json", False):
            jprint({"ok": True, "duplicate": True, "entry": dup})
        else:
            print(f"layout allow: `{path}` ({kind}) already allowed — no change")
            print(f"  reason: {dup.get('reason', '')}")
        return
    new_text = _layout_rewrite_allow(text, entries + [new_entry])
    if new_text is None:
        die("could not locate a rewritable `allow` array in [layout] — file unchanged", ERR)
    # verify-parse BEFORE touching disk: the result must parse AND contain the entry.
    try:
        check = layout_loads(new_text)
        got = [e for e in ((check.get("layout") or {}).get("allow") or [])
               if isinstance(e, dict)]
        ok = any(e.get("path") == path and e.get("kind") == kind for e in got)
    except LayoutTomlError:
        ok = False
    if not ok:
        die("verify-parse failed — genome.toml left unchanged", ERR)
    if getattr(args, "dry_run", False):
        old_span = _layout_find_section(text.splitlines(keepends=True))
        new_span = _layout_find_section(new_text.splitlines(keepends=True))
        old_sec = "".join(text.splitlines(keepends=True)[old_span[0]:old_span[1]]) \
            if old_span else "(no [layout] section)"
        new_sec = "".join(new_text.splitlines(keepends=True)[new_span[0]:new_span[1]]) \
            if new_span else "(no [layout] section)"
        if getattr(args, "json", False):
            jprint({"ok": True, "dry_run": True, "entry": new_entry,
                    "section_before": old_sec, "section_after": new_sec})
        else:
            import difflib
            print(f"layout allow (dry-run) — would add `{path}` ({kind}) to [layout].allow:")
            print("".join(difflib.unified_diff(
                old_sec.splitlines(keepends=True), new_sec.splitlines(keepends=True),
                fromfile="genome.toml [layout] (before)", tofile="genome.toml [layout] (after)")), end="")
        return
    atomic_write(cfgfile, new_text)
    _layout_audit(cfg, new_entry)
    if getattr(args, "json", False):
        jprint({"ok": True, "duplicate": False, "entry": new_entry,
                "file": cfg.rel(cfgfile)})
    else:
        print(f"layout allow: added `{path}` ({kind}) to [layout].allow in {cfg.rel(cfgfile)}")
        print(f"  reason: {reason}")


def _layout_list_cmd(cfg: Cfg, args) -> None:
    sec = _layout_raw_table(cfg)
    entries = _layout_allow_entries(cfg)
    rot = len(entries) > 25
    if getattr(args, "json", False):
        jprint({"count": len(entries), "rot": rot, "entries": entries,
                "enabled": _layout_table(cfg) is not None})
        return
    if not sec:
        print("layout: no [layout] section — layout checks are off")
        return
    print(f"layout allow-list: {len(entries)} entr{'y' if len(entries) == 1 else 'ies'}"
          + (" (rot advisory: >25 — review whether old entries still earn their place)" if rot else ""))
    for e in entries:
        print(f"  {e.get('path', '?')}  ({e.get('kind', '?')})  — {e.get('reason', '')}")


def _layout_check(cfg: Cfg, args) -> None:
    findings = lint_layout_topology(cfg)
    parts = [_lint_parts(f) for f in findings]
    if getattr(args, "json", False):
        jprint({"findings": [{"code": c, "severity": s, "text": t}
                             for c, s, t in parts],
                "errors": sum(1 for _, s, _ in parts if s == "error"),
                "warnings": sum(1 for _, s, _ in parts if s == "warning")})
    else:
        if not findings:
            print("layout check: clean" if _layout_table(cfg) is not None
                  else "layout check: no [layout] section — checks are off")
        else:
            for f in findings:
                print(f)
    if any(s == "error" for _, s, _ in parts):
        raise SystemExit(1)


# ---------------------------------------------------------------- guard step 5: managed-skill tiers (Contract A.6)
#
# `genome learn-queue tiers --write` (E21) generates
# ~/.agents/skills/skill-management/tiers.toml — the ONLY file genome reads.
# A write resolving under a `tier = "locked"` skill is an unconditional DENY
# E034, evaluated on the absolute path BEFORE repo binding. A missing or
# unparsable file no-ops: the guard never fails on absent telemetry.

def _guard_skill_tier_path() -> Path:
    # ADR-006 resolution, identical to 18h_learn::_tiers_path — one ladder for
    # every caller: GENOME_TIERS_PATH env -> canonical
    # ~/.config/genome/tiers.toml -> legacy skill-management tiers.toml as
    # read-fallback only (legacy stays readable forever; canonical wins once
    # it exists). `tiers --write` migrates legacy -> canonical on first write.
    env = os.environ.get("GENOME_TIERS_PATH")
    if env:
        return Path(env)
    canon = Path.home() / ".config" / "genome" / "tiers.toml"
    legacy = Path.home() / ".agents" / "skills" / "skill-management" / "tiers.toml"
    if canon.exists() or not legacy.exists():
        return canon
    return legacy


def tiers_toml_status() -> tuple[str, str]:
    """("missing"|"ok"|"corrupt", detail) for the tiers.toml the guard reads.
    Missing is normal (step 5 no-ops); corrupt silently disables every E034
    locked-skill denial because the guard's never-fail contract turns a parse
    failure into ALLOW — `genome doctor` is where that degradation surfaces."""
    try:
        tpath = _guard_skill_tier_path()
        if not tpath.exists():
            return ("missing", "")
        if not tpath.is_file():
            return ("corrupt", f"{tpath} is not a regular file")
        layout_load_toml(tpath)
    except Exception as e:
        return ("corrupt", f"{tpath}: {e}")
    return ("ok", "")


_LOCKED_ROOTS_MEMO: dict = {"key": None, "val": []}


def _locked_skill_roots() -> list[tuple[str, Path]]:
    """[(skill_name, install_root)] for every tier="locked" entry, or [] —
    missing/unparsable tiers.toml yields [] (step 5 no-ops).

    Memoized on the tiers file's (path, mtime, size): the guard calls this
    once per candidate path per tool call, and each call used to parse the
    TOML twice (status probe + load). Host state cannot change inside one
    `genome guard` invocation, so the stat key is the whole invalidation."""
    try:
        tp = _guard_skill_tier_path()
        st = tp.stat()
        key = (str(tp), st.st_mtime_ns, st.st_size)
    except OSError:
        key = (str(_guard_skill_tier_path()), None, None)
    if _LOCKED_ROOTS_MEMO["key"] == key:
        return _LOCKED_ROOTS_MEMO["val"]

    def _memo(out: list) -> list:
        _LOCKED_ROOTS_MEMO["key"], _LOCKED_ROOTS_MEMO["val"] = key, out
        return out

    # one parse, not two: tiers_toml_status()'s ok/corrupt/missing ladder all
    # collapse to [] here anyway, so probing it first only doubled the TOML
    # read on every cold guard call (kernel v2 F3).
    try:
        doc = layout_load_toml(_guard_skill_tier_path())
    except Exception:
        return _memo([])
    skills = doc.get("skills")
    if not isinstance(skills, dict):
        return _memo([])
    defaults = doc.get("defaults")
    defaults = defaults if isinstance(defaults, dict) else {}
    out = []
    for name, ent in skills.items():
        if not isinstance(ent, dict):
            continue
        tier = ent.get("tier", defaults.get("tier", "mutable"))
        if str(tier).strip().lower() == "locked":
            # The canonical home is ~/.agents/skills/<name>; an explicit
            # `root`/`path` key wins when the generator records a non-default
            # install location (skill-sync layouts differ per host).
            home = ent.get("root") or ent.get("path")
            if home:
                root = Path(str(home)).expanduser()
            else:
                sroot = os.environ.get("GENOME_SKILLS_ROOT")
                base = Path(sroot) if sroot else Path.home() / ".agents" / "skills"
                root = base / str(name)
            out.append((str(name), root))
    return _memo(out)


def skill_tier_verdict(raw_path, base=None) -> dict | None:
    """The E034 decision for a write target, or None. `raw_path` may be
    relative — resolved against `base` (the caller's repo root / cwd hint)
    when given, else the process cwd — so the guard's `_guard_rel` and this
    check resolve against the exact same root."""
    locked = _locked_skill_roots()
    if not locked:
        return None
    p = Path(str(raw_path)).expanduser()
    try:
        bp = Path(base) if base is not None else Path.cwd()
        rp = p.resolve() if p.is_absolute() else (bp / p).resolve()
    except OSError:
        return None
    for name, root in locked:
        try:
            rr = root.resolve()
        except OSError:
            continue
        if rp == rr or rr in rp.parents:
            code = "E034"  # guard-only by design (A.3): no lint emitter exists
            return {"decision": "DENY",
                    "reason": f"managed skill `{name}` is tier=locked — "
                              "genome never writes inside it (E034)",
                    "redirect_to": "", "code": code}
    return None


# ---------------------------------------------------------------- lint dispatch registration
#
# `run_lint` (09_lint_checks.py) dispatches CHECKS[mod] for every enabled
# module, and the dict is owned there — single-owner rule keeps this module
# from editing it, so the entries are registered here at concat time (this
# file always lands after 09_* in the build). `learn` gets a no-op until E21
# lands src/18h_learn.py and its real emitter.
CHECKS["layout"] = lint_layout_topology
CHECKS.setdefault("learn", lambda cfg: [])
