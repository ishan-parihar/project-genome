#!/usr/bin/env python3
"""Does SKILL.md's command map name the same commands the CLI registers?

The command map is the only place an agent learns what it can run. When a command
is added to `src/19_main.py` and not to the map, the CLI has it and nothing tells
an agent; when a row names a command that was renamed or removed, the map sends an
agent to run something that exits with `invalid choice`. Neither direction was
checked, and both happened:

  * `remediate` shipped and ran while SKILL.md's map did not name it.
  * `seed` shipped and ran while SKILL.md named it NOWHERE.
  * the published copy went further and documented `remediate` while its bundled
    CLI had no such command, so the copy an agent reads promised a command it
    could not run.

So this check compares the two lists and fails on either direction. It reads the
map's first word per backticked token, because the map writes subcommands
(`rec recon <kw>`) and the top-level name is what the CLI registers.

Usage: python3 scripts/check_command_map.py   (exit 1 on any divergence)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "src" / "19_main.py"
SKILL = ROOT / "SKILL.md"

# `add("name", ...)` and `s = add("name", ...)` — the only two forms the CLI uses.
_REG = re.compile(r'add\(\s*"([a-z][a-z0-9-]*)"')
# a backticked token inside the command-map table, e.g. `rec recon <kw…>`
_TOK = re.compile(r"`([^`]+)`")


def registered() -> list[str]:
    if not MAIN.exists():
        sys.exit(f"missing {MAIN}")
    return sorted(set(_REG.findall(MAIN.read_text(errors="replace"))))


def documented() -> list[str]:
    if not SKILL.exists():
        sys.exit(f"missing {SKILL}")
    body = SKILL.read_text(errors="replace")
    # the command map is one section; stop at the next heading so later prose
    # that happens to quote a command cannot smuggle a name in
    m = re.search(r"^## Command map\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    if not m:
        sys.exit("SKILL.md has no '## Command map' section")
    out: set[str] = set()
    for line in m.group(1).splitlines():
        if not line.startswith("|"):
            continue
        # The table escapes a literal pipe inside a cell as `\|` (`rec new ad\|rg "…"`),
        # so split on UNESCAPED pipes only — splitting on every `|` cuts those cells in
        # half and the commands after the escape vanish from the comparison.
        cells = [c.strip().replace("\\|", "|")
                 for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) < 2 or set(cells[0]) <= {"-", ":"}:
            continue          # the header separator row
        for tok in _TOK.findall(cells[1]):
            word = tok.split()[0] if tok.split() else ""
            if word and not word.startswith("-"):
                out.add(word)
    return sorted(out)


def main() -> None:
    reg, doc = registered(), documented()
    undocumented = [c for c in reg if c not in doc]
    phantom = [c for c in doc if c not in reg]

    # A command the map names but the CLI does not register is the worse of the two:
    # an agent following the map runs it and gets `invalid choice`.
    for c in phantom:
        print(f"PHANTOM  SKILL.md names `{c}`, the CLI does not register it")
    for c in undocumented:
        print(f"DOCUMENT  the CLI registers `{c}`, SKILL.md's command map does not name it")

    print(f"check_command_map: {len(reg)} registered, {len(doc)} documented, "
          f"{len(phantom)} phantom, {len(undocumented)} undocumented")
    sys.exit(1 if (phantom or undocumented) else 0)


if __name__ == "__main__":
    main()