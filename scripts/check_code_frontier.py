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
# The v3 objective/process codes (OB001-OB009, PR001-PR007) live in their own
# manual; the frontier reads every rules surface, not just the first one.
V3_RULES = ROOT / "references" / "v3.md"
DOCS = (RULES, V3_RULES)

# A code literal in source: the quoted form (`"E651"`), or the message-prefix form
# (`f"E651 [app] ..."`). Requiring the quote or the f-string prefix keeps prose in comments
# from being read as an emitter.
_LITERAL = re.compile(r'(?:"([A-Z]{1,3}\d{3})")|(?:f"([A-Z]{1,3}\d{3})\b)')
# A row in the rules table: `| E651 | ... |`
_ROW = re.compile(r'^\|\s*`?([A-Z]{1,3}\d{3}(?:\s*/\s*[A-Z]{1,3}\d{3})*|`?[A-Z]{1,3}\d{3}\s*[–-]\s*`?[A-Z]{0,3}\d{3}`?|[A-Z]+)`?\s*\|')
_RESERVED = re.compile(r'reserved', re.I)
# A range row: `| E501–E511, W501–W502, W506–W507 | ... |` — one row documenting whole
# families, with per-code detail deferred to another reference (`references/kinds.md`).
# The first version read only single-code rows and reported all 13 codes of the E5xx family
# as undocumented; the table does document them, one row for the family. The second read
# exactly two ranges and missed the third on this row. A row may name as many as it likes:
# split on commas, and each part is either one code or a `LO–HI` range.
_RANGE_PART = re.compile(r'^`?([A-Z]{1,3})(\d{3})\s*[–-]\s*`?[A-Z]{0,3}(\d{3})`?$')
_SLASH = re.compile(r'([A-Z]{1,3}\d{3})')
_RANGE_ONE = re.compile(r'^`?([A-Z]{1,3}\d{3})`?$')


# Any severity letter, not just E/W/M. Measured 2026-12-02: `references/lint-rules.md`
# documents I651 (the toolchain-probe info line), `src/09b_integrity.py` emits it as
# `f"I651 ..."`, and the E/W/M-scoped detectors could not see either side — the row
# read as a phantom while the code was live. The one gate that asks "is this code
# documented" must read every letter a finding can start with, and I is one: it is a
# severity in this CLI's own vocabulary (SEVERITY, src/01_constants.py).
_CODE = re.compile(r'^[A-Z]{1,3}\d{3}$')


def _prefix_letters(text: str, pre: str) -> list[str]:
    """The severity letters a computed prefix variable can hold.

    `err = "E" if state == "seeded" else "W"` is the shape that defeats a literal scan,
    so the letters are read from the assignment rather than guessed: every quoted
    `"E"`/`"W"`/`"M"` on the file's assignment lines for that name is a value it can
    carry. A name that is never assigned (a parameter, a closure free variable) falls
    back to both E and W, which is the honest superset for a severity prefix.
    """
    found = re.findall(rf'\b{re.escape(pre)}\s*=\s*["\']([EWM])["\']', text)
    found += re.findall(rf'\b{re.escape(pre)}\s*=\s*["\'][EWM]["\']\s+if\b', text)
    # the ternary shape: `err = "E" if cond else "W"` — grab the second arm too.
    for m in re.finditer(rf'\b{re.escape(pre)}\s*=\s*["\']([EWM])["\']\s+if\s+.*?else\s*["\']([EWM])["\']', text):
        found += [g for g in m.groups() if g]
    out = sorted({x for x in found if isinstance(x, str) and x in "EWM"} or {"E", "W"})
    return out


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
        for m in re.finditer(r'f"([A-Z]{1,3}\d{3})\b', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the plain-string form, where the code is the whole payload
        # (`out.append("W000 no agent contract ...")`)
        for m in re.finditer(r'(?:append|extend|out \+=)\s*\(?\s*"([A-Z]{1,3}\d{3})\b', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the `code = "E..."` form where the code IS the payload
        for m in re.finditer(r'=\s*"([A-Z]{1,3}\d{3})"', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the ternary's second arm: `code = "E030" if mode == "error" else "W030"`.
        # The `=` pattern above sees only the first arm, so the warn-mode sibling
        # was invisible — measured 2026-12-23: W030 and W603 were live on every
        # lint run and undocumented to this gate in both directions.
        for m in re.finditer(r'else\s+"([A-Z]{1,3}\d{3})"', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the helper-param form: `_v3_findings(cfg, out, "OB001", ...)` passes the
        # code as an argument rather than embedding it in an output string, so no
        # pattern above sees it. OB001-OB009 and PR001-PR007 are live on every
        # schema_version=3 repo and were likewise invisible until 2026-12-23.
        for m in re.finditer(r'_v3_findings\([^)]*?"([A-Z]{1,3}\d{3})"', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the die-refusal form: `die("E405 ...")` — a coded refusal dies with the
        # code as the message head, the same output-string role an `out.append`
        # plays. Measured 2026-12-27 on the WP-2..WP-5 merge: E045, E405 and the
        # admit-add E333 refusals were live and documented, yet this scan could
        # not see them, so the frontier reported all three PHANTOM. (`die(f"...`
        # is already covered by the f-string form above.)
        for m in re.finditer(r'die\("([A-Z]{1,3}\d{3})\b', text):
            out.setdefault(m.group(1), []).append(f.name)
        # the runtime-prefix form: `f"{err}659 {path} ..."` and `f"{err}660 ..."`.
        # A check whose severity depends on repo state computes the prefix from a variable,
        # so a literal-only scan reads it as emitting nothing at all. Measured 2026-12-02:
        # `lint_seed` emits E659/W659/E660/W660 this way and the frontier check passed it
        # clean — the four codes were live, emitted on every unseeded contract repo, and
        # invisible to the one gate that asks "is this code documented".
        for m in re.finditer(r'f"\{([\w.]+)\}(\d{3})\b', text):
            pre, code = m.group(1), m.group(2)
            for sev in _prefix_letters(text, pre):
                out.setdefault(sev + code, []).append(f.name)
        # `_prefix_letters` matches the ternary text itself when a variable is named
        # after its own value (`err = "E" if ...`); that fragment can never be a
        # severity followed by a code, so drop it before it reaches the frontier.
        out = {c: fs for c, fs in out.items() if _CODE.match(c)}
    return out


def _expand(first_cell: str) -> list[str]:
    """Every code one table cell covers: `E501–E511, W501–W502, W506–W507`."""
    out: list[str] = []
    for part in re.split(r'[,;/|]', first_cell):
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
    out: dict[str, bool] = {}
    for rules in DOCS:
        if not rules.exists():
            sys.exit(f"missing {rules}")
        _documented_file(rules, out)
    return out


def _documented_file(rules: Path, out: dict[str, bool]) -> None:
    for line in rules.read_text(errors="replace").splitlines():
        m = _ROW.match(line)
        if m:
            # the first cell may name several codes (`| W401 / E401 | …`) or a
            # family range (`| W511–W512 | …`); each is its own documented code.
            reserved = bool(_RESERVED.search(line))
            for code in _expand(m.group(1)) or [m.group(1)]:
                out.setdefault(code, reserved)
            continue
        # a table row whose FIRST cell is a code/range list: `| E501–E511, … | ... |`
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells:
            continue
        first = cells[0].strip("` ")
        # `^[A-Z]{1,3}\d{3}` not `^[EWM]`: a row whose code uses any other severity
        # letter — or a multi-letter family prefix like OB/PR — reaches no branch at
        # all and silently passes, the same hole W656 left open.
        if not re.match(r'^[A-Z]{1,3}\d{3}', first):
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
    # a declared reservation is documented, so it is not a phantom — the count line
    # said "1 phantom" and exited 0 on a repo whose only doc-only code was reserved,
    # which reads like a failure that did not happen. Measured 2026-12-03 on W656.
    phantoms = [c for c in sorted(set(doc) - set(emit)) if not doc[c]]
    print(f"check_code_frontier: {len(emit)} emitted, {len(doc)} documented, "
          f"{len(phantoms)} phantom, {len(set(emit) - set(doc))} undocumented")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()