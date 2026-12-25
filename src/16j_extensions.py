# ---------------------------------------------------------------- extensions seam
#
# `[extensions] lint_module` / `wake_module` name a repo-relative `.py` file that
# may contribute findings the kernel does not own (a domain gate, a bespoke
# register check). The seam exists so a repo does not have to fork `bin/genome`
# for three checks — pioneer-qf carried exactly that fork for rg092/E210, the
# prereg rho_max gate and the wake frontier fields.
#
# THE SECURITY INVARIANT: declaring a module NEVER executes it. Code runs only
# when ALL of these hold:
#   * `GENOME_ALLOW_EXTENSIONS=1` is in the environment (explicit per-invocation
#     opt-in — a committed config alone can never turn it on), and
#   * the path is repo-relative, ends in `.py`, resolves inside the repo root,
#     and no symlink along the way escapes it.
# Without the env flag the lint emits ONE W021 naming what was skipped; wake
# adds nothing. A trusted module that fails to load, raises, or breaks the
# return contract is ONE E023 — never a crash, never a silent pass.
#
# Contract (documented in references/core.md § extensions):
#   lint(ctx) -> iterable of finding strings, each starting `X### ` (any code —
#       extension codes are the repo's own; they need no lint-rules row here).
#   wake(ctx) -> dict, merged into the wake document under `extensions.<name>`.
#   ctx = {"root": str, "repo": str, "version": str, "config_get": callable}
#   ctx is read-only by contract: the module reads the repo, it does not write
#   through genome. There is no timeout — an extension must be fast.

import importlib.util

_EXT_CACHE: dict[str, object] = {}
_EXT_TRUST_ENV = "GENOME_ALLOW_EXTENSIONS"
_FINDING_RE = re.compile(r"^[A-Z]{1,3}\d{3}\b")


def _ext_declared(cfg: Cfg) -> dict[str, str]:
    """{kind: repo-relative path} for each declared extension module."""
    out = {}
    for kind in ("lint_module", "wake_module"):
        v = cfg.get("extensions", kind)
        if isinstance(v, str) and v.strip():
            out[kind] = v.strip()
    return out


def _ext_resolve(cfg: Cfg, rel: str) -> Path | str:
    """The safe absolute path for a declared module, or a reason string.

    Pure path math — safe to run whether or not the extension is trusted, so a
    hostile declaration is named even while execution stays off.
    """
    if rel.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", rel):
        return "absolute paths are not allowed"
    parts = Path(rel).parts
    if ".." in parts:
        return "`..` may not leave the repo root"
    if not rel.endswith(".py"):
        return "the module must be a `.py` file"
    root = cfg.root.resolve()
    cand = (root / rel)
    try:
        real = cand.resolve()
    except OSError as e:
        return f"unresolvable path ({e})"
    if not str(real).startswith(str(root) + "/") and real != root:
        return "resolves outside the repo root"
    return real


def _ext_load(cfg: Cfg, kind: str, rel: str):
    """Import the declared module once per process; (module, error)."""
    resolved = _ext_resolve(cfg, rel)
    if isinstance(resolved, str):
        return None, resolved
    key = str(resolved)
    if key in _EXT_CACHE:
        return _EXT_CACHE[key], None
    if not resolved.is_file():
        return None, "file does not exist"
    try:
        spec = importlib.util.spec_from_file_location(f"genome_ext_{abs(hash(key))}", resolved)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:  # an extension must never take the CLI down with it
        _EXT_CACHE[key] = None
        return None, f"{type(e).__name__}: {e}"
    _EXT_CACHE[key] = mod
    return mod, None


def _ext_ctx(cfg: Cfg) -> dict:
    """The read-only context handed to extension `lint(ctx)`/`wake(ctx)`.

    `config_get` is `cfg.get` itself — a READ-ONLY accessor by contract:
    `config_get(section, key)` returns the configured value (or the section
    default). It is the live config object, so a trusted module COULD mutate
    through it; the contract forbids that — extensions read the repo, they do
    not write through genome (same rule as the rest of ctx)."""
    return {"root": str(cfg.root.resolve()), "repo": cfg.root.name,
            "version": VERSION, "config_get": cfg.get}


def _ext_trusted() -> bool:
    return os.environ.get(_EXT_TRUST_ENV) == "1"


def lint_extensions(cfg: Cfg) -> list[str]:
    """Run trusted `lint_module`s and collect their findings; W021 when skipped."""
    decl = _ext_declared(cfg)
    if not decl:
        return []
    if not _ext_trusted():
        # Per-kind wording: a lint_module's findings are dormant until lint
        # runs trusted; a wake_module's doc is dormant until `genome wake`
        # runs trusted. One flat "not executed" misreads a wake-only decl.
        parts = []
        if "lint_module" in decl:
            parts.append(f"lint_module={decl['lint_module']} dormant (lint findings only under {_EXT_TRUST_ENV}=1)")
        if "wake_module" in decl:
            parts.append(f"wake_module={decl['wake_module']} contributes only on `genome wake` under {_EXT_TRUST_ENV}=1")
        return [f"W021 [extensions] declared but not executed ({'; '.join(parts)}) — "
                f"set {_EXT_TRUST_ENV}=1 to trust repo-local code"]
    out = []
    seen_paths = set()
    for kind, rel in sorted(decl.items()):
        if kind != "lint_module":
            continue
        resolved = _ext_resolve(cfg, rel)
        if isinstance(resolved, str):
            out.append(f"E023 [extensions] lint_module `{rel}` rejected: {resolved}")
            continue
        if str(resolved) in seen_paths:
            continue
        seen_paths.add(str(resolved))
        mod, err = _ext_load(cfg, kind, rel)
        fn = getattr(mod, "lint", None) if mod else None
        if err or not callable(fn):
            why = err or "no callable `lint(ctx)`"
            out.append(f"E023 [extensions] lint_module `{rel}` failed: {why}")
            continue
        try:
            findings = fn(_ext_ctx(cfg))
        except Exception as e:
            out.append(f"E023 [extensions] lint_module `{rel}` raised {type(e).__name__}: {e}")
            continue
        if isinstance(findings, str) or not hasattr(findings, "__iter__"):
            out.append(f"E023 [extensions] lint_module `{rel}` must return an iterable of finding strings")
            continue
        for f in findings:
            if not isinstance(f, str) or not f.strip():
                out.append(f"E023 [extensions] lint_module `{rel}` returned a non-string finding")
                break
            if not _FINDING_RE.match(f.strip()):
                out.append(f"E023 [extensions] lint_module `{rel}` finding lacks a `X### ` code prefix: {f[:60]!r}")
                break
            out.append(f.strip())
    return out


def wake_extensions(cfg: Cfg) -> dict[str, dict]:
    """Trusted `wake_module`s' `wake(ctx)` dicts, keyed by module path.

    Failures land in the document as `{"error": ...}` — wake is the resuming
    agent's first read and must never crash on a repo-local module.
    """
    decl = _ext_declared(cfg)
    if not decl or not _ext_trusted():
        return {}
    out = {}
    seen_paths = set()
    for kind, rel in sorted(decl.items()):
        if kind != "wake_module":
            continue
        resolved = _ext_resolve(cfg, rel)
        if isinstance(resolved, str):
            out[rel] = {"error": f"rejected: {resolved}"}
            continue
        if str(resolved) in seen_paths:
            continue
        seen_paths.add(str(resolved))
        mod, err = _ext_load(cfg, kind, rel)
        fn = getattr(mod, "wake", None) if mod else None
        if err or not callable(fn):
            out[rel] = {"error": err or "no callable `wake(ctx)`"}
            continue
        try:
            doc = fn(_ext_ctx(cfg))
        except Exception as e:
            out[rel] = {"error": f"{type(e).__name__}: {e}"}
            continue
        out[rel] = doc if isinstance(doc, dict) else {"value": doc}
    return out
