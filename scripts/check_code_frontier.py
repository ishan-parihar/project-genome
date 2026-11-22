#!/usr/bin/env python3
"""Does every lint code the CLI can emit have exactly one documented row — and vice versa?

A lint code is a promise: the number names a check, the row in `references/lint-rules.md`
tells a reader what to do about it. The two are written in different files by different
hands, so they drift, and the drift is silent in both directions:

  * a code emitted with no row — an agent reads the number, looks it up, finds nothing;
  * a row with no emitter — a reader trusts a check that no longer exists.

Measured 2026-11-22: E019 was reserved by a plan for the KB-management protocol's
unregistered-plan check and then spent on a tombstone check, so the repo briefly had a
number whose row and whose meaning came from two different intentions. Nothing in the tree
could have caught that, because both files were internally consistent.

So this compares the two lists and fails on either direction. A code may also be declared
`(reserved)` in its row — a reservation names a number nothing emits yet, and it is honest
only while it says so.

Usage: python3 scripts/check_code_frontier.py   (stdlib only; exit 1 on any divergence)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
RULES = ROOT / "references" / "lint-rules.md"

# A code literal in source: the quoted form (`"E651"`), or the message-prefix form
# (`f"E651 [app] ..."`). Requiring the quote or the f-string prefix keeps prose in comments
# from being read as an emitter.
_LITERAL = re.compile(r'(?:"([EWM]\d{3})")|(?:f"([EWM]\d{3})\b)')
# A row in the rules table: `| E651 | ... |`
_ROW = re.compile(r'^\|\s*`?([EWM]\d{3})`?\s*\|')
_RESERVED = re.compile(r'\(reserved\)', re.I)
# A range row: `| E501–E511, W501–W502, W506–W507 | ... |` — one row documenting whole
# families, with per-code detail deferred to another reference (`references/kinds.md`).
# The first version read only single-code rows and reported all 13 codes of the E5xx family
# as undocumented; the table does document them, one row for the family. The second read
# exactly two ranges and missed the third on this row. A row may name as many as it likes:
# split on commas, and each part is either one code or a `LO–HI` range.
_RANGE_PART = re.compile(r'^`?([EWM])(\d{3})\s*[–-]\s*`?[EWM]?(\d{3})`?$')
_RANGE_ONE = re.compile(r'^`?([EWM]\d{3})`?$')


def emitted() -> dict[str, list[str]]:
    """code -> the src files that EMIT it.

    A code literal is not an emission. Measured on this repo: `src/09c_remediation.py` is
    the remediation class table — every code it lists is quoted as a dict key mapping to a
    class, not emitted there — and `src/18a_kinds.py` names codes in prose comments about
    what the linter does. Reading every quoted literal counts all 66 of them as emitters,
    which produced 21 false "undocumented" rows on the first run.

    An emission is a code in an *output string*: the f-string form
    (`f"E501 {role} ..."`), or a quoted string that is the message itself
    (`"E501"` on its own is never one). The class table's keys and prose comments mention
    codes without emitting them, which is exactly the distinction this check depends on —
    otherwise it cannot tell a reservation from a hole.
    """
    out: dict[str, list[str]] = {}
    for f in sorted(SRC.glob("*.py")):
        text = f.read_text(errors="replace")
        # f-string form, wherever it sits (`out.append(f"E501 ...")` and
        # `out += [f"W507 ..." for k in ...]` are both emissions)
        for m in re.finditer(r'f"([EWM]\d{3})\b', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the plain-string form, where the code is the whole payload
        # (`out.append("W000 no agent contract ...")`)
        for m in re.finditer(r'(?:append|extend|out \+=)\s*\(?\s*"([EWM]\d{3})\b', text):
            out.setdefault(m.group(1), []).append(f.name)
        # and the `code = "E..."` form where the code IS the payload
        for m in re.finditer(r'=\s*"([EWM]\d{3})"', text):
            out.setdefault(m.group(1), []).append(f.name)
    return out


def _expand(first_cell: str) -> list[str]:
    """Every code one table cell covers: `E501–E511, W501–W502, W506–W507`."""
    out: list[str] = []
    for part in first_cell.split(","):
        part = part.strip()
        if not part:
            continue
        r = _RANGE_PART.match(part)
        if r:
            pre, lo, hi = r.group(1), int(r.group(2)), int(r.group(3))
            out.extend(f"{pre}{n:03d}" for n in range(lo, hi + 1))
            continue
        one = _RANGE_ONE.match(part)
        if one:
            out.append(one.group(1))
    return out


def documented() -> dict[str, bool]:
    """code -> whether its row says (reserved)."""
    if not RULES.exists():
        sys.exit(f"missing {RULES}")
    out: dict[str, bool] = {}
    for line in RULES.read_text(errors="replace").splitlines():
        m = _ROW.match(line)
        if m:
            out[m.group(1)] = bool(_RESERVED.search(line))
            continue
        # a table row whose FIRST cell is a code/range list: `| E501–E511, … | ... |`
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells:
            continue
        first = cells[0].strip("` ")
        if not re.match(r'^[EWM]', first):
            continue
        reserved = bool(_RESERVED.search(line))
        for code in _expand(cells[0]):
            out.setdefault(code, reserved)
    return out


def main() -> None:
    emit, doc = emitted(), documented()
    problems: list[str] = []

    for code in sorted(set(doc) - set(emit)):
        if doc[code]:
            continue    # a declared reservation: honest while it says so
        problems.append(f"PHANTOM  {code} has a row in lint-rules.md but nothing emits it")

    for code in sorted(set(emit) - set(doc)):
        files = ", ".join(sorted(set(emit[code])))
        problems.append(f"DOCUMENT {code} is emitted in {files} but has no row in lint-rules.md")

    for code in sorted(set(emit) & set(doc)):
        if doc[code]:
            problems.append(f"RESERVED {code} is emitted in {sorted(set(emit[code]))} "
                            f"but its row still says (reserved) — either mint it or free the number")

    for p in problems:
        print(p)
    print(f"check_code_frontier: {len(emit)} emitted, {len(doc)} documented, "
          f"{len(set(doc) - set(emit))} phantom, {len(set(emit) - set(doc))} undocumented")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()