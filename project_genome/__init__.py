"""project-genome — the packaged entry point.

The CLI itself is one file (`scripts/genome`, built from `src/`). This module is
the thin wrapper that makes it installable:

  * `python -m project_genome` runs the CLI
  * the `genome` console script (declared in pyproject.toml) calls `main()`

Why a wrapper instead of shipping the file as a module directly: the file is
executed, not imported as `__main__`, and it reads its own `__file__` to decide
what it is (cmd_upgrade compares the running script against a skill copy;
doctor's drift check does the same; the blueprint self-check re-invokes the
script). In the installed package `_genome.py` IS a real file inside the
package, so `main()` imports it as a module — CPython's bytecode cache then
serves `__pycache__/_genome.*.pyc` instead of `runpy` recompiling ~21k lines on
every call (measured ~600 ms -> ~110 ms per invocation, 2026-12-26). The
source-checkout fallback (`scripts/genome`, no `.py` suffix, outside the
package) still goes through `runpy`, so `__file__` keeps pointing at the real
file in both modes — a pip-installed genome and a vendored genome are the same
bytes with the same behaviour.

The CLI is stdlib only, so this module is too.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

_CLI = Path(__file__).with_name("_genome.py")
_SOURCE_CLI = Path(__file__).resolve().parent.parent / "scripts" / "genome"


def _cli_path() -> Path:
    """The CLI file to run: the packaged one, or the repo's own build when this
    wrapper was picked up from the source tree.

    A checkout of this repo has `project_genome/` but no `_genome.py` — that file
    is force-included into the package by the build, never committed. Running
    `python -m project_genome` from the repo root therefore imported this wrapper
    from the cwd ahead of site-packages and failed with "the CLI file is missing
    ... Reinstall: pip install --force-reinstall", which is nonsense advice on a
    machine whose install is fine. Resolve to the source build in that case so a
    repo-local run behaves like `python3 scripts/genome`.
    """
    if _CLI.is_file():
        return _CLI
    if _SOURCE_CLI.is_file():
        return _SOURCE_CLI
    raise SystemExit(
        "project-genome: the CLI file is missing from the installed package "
        f"(expected {_CLI}). Reinstall: pip install --force-reinstall project-genome"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the CLI with the given arguments (defaults to sys.argv[1:])."""
    cli = _cli_path()
    if argv is None:
        argv = sys.argv[1:]
    # Both paths execute the file exactly as `python genome` would, so __file__,
    # __name__ and the `if __name__ == "__main__"` guard all behave the way they
    # do for a vendored copy.
    sys.argv = [str(cli), *argv]
    try:
        if cli == _CLI:
            # Installed package: import _genome.py as a real submodule so the
            # standard bytecode cache applies. The module's own
            # `if __name__ == "__main__"` guard stays dormant (its name is
            # project_genome._genome); we call main() ourselves, which is the
            # same entry the runpy path reached via run_name="__main__".
            import importlib
            mod = importlib.import_module("project_genome._genome")
            mod.main()
        else:
            # Source checkout: scripts/genome has no .py suffix and lives
            # outside the package, so runpy remains the honest executor —
            # __file__, __name__ and the __main__ guard behave exactly as
            # `python genome` does for a vendored copy.
            runpy.run_path(str(cli), run_name="__main__")
    except SystemExit as e:
        # The CLI exits with its own codes (0 ok, 1 usage, 2 lint/gate failure).
        # Let them through unchanged; argparse's own exits land here too.
        code = e.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
