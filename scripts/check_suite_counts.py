#!/usr/bin/env python3
"""scripts/check_suite_counts.py — AGENTS.md's count claims must match the code.

This exists because of a MEASURED defect, not a hypothetical one.

The AGENTS.md suite table said "52/52 cases" for scripts/test_genome.py.
Measured on 2026-11-05, the file held 54. The count had been corrected once
already (44/44 -> 52/52), and then went stale again a few days later,
because correcting a table by hand is not a fix — it is a repair with no
guard. It went stale a THIRD time (52 -> 54 -> 55) while this file was
being written, and the mutation count went stale too (7/7 claimed, 10 then
11 in the code). A document that reads green while its numbers are wrong is
the same failure mode this whole project is about, one level down: the
summary that is supposed to be the honest one is the one no check read.

So this check reads AGENTS.md's OWN claims and compares each to the file it
describes:

  | `scripts/test_genome.py` | 55/55 cases ... |   -> the file's @case count
  python3 scripts/mutation_check.py    # 11/11    -> len(MUTATIONS)

Every count in AGENTS.md must be DERIVED from the files it describes, or it
is a claim with no evidence behind it. This script derives it.

EVERY DOC SURFACE, NOT JUST AGENTS.md. The same claim shape appears in
README.md ("38 independent cases"), docs/PUBLISHING.md, docs/RUNBOOK.md and
the research context packs; AGENTS.md was only the surface the first drift
happened on. A claim that lives in one file and is checked in another is
the same defect one file over, so each surface is scanned for the same
patterns and every one is compared against the code.

THE SUITES ARE DISCOVERED, NOT HARDCODED: every `scripts/*.py` row in the
table is checked, so a suite added to the table is covered the moment it is
listed — the failure mode where a new suite's count is never checked cannot
happen here.

BOTH NUMBERS ARE CHECKED. A row claiming `9/10` is claiming a suite that
does not pass every case. That claim is the one a reader is most likely to
trust, and it must never be false.

Run:  python3 scripts/check_suite_counts.py     (stdlib only; exit 1 on drift)
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
AGENTS = REPO / "AGENTS.md"

# Every document that carries a suite-count claim. AGENTS.md is the entry
# contract and the first surface measured, but a count in README.md or
# docs/PUBLISHING.md is the same claim with the same authority to a reader,
# so it gets the same check. research/ packs are EXCLUDED: they are dated
# context packs of what was true when they were sent, and re-deriving a
# past snapshot's counts from today's code would report drift forever.
SURFACES = [
    "AGENTS.md",
    "README.md",
    "SKILL.md",
    "docs/PUBLISHING.md",
    "docs/RUNBOOK.md",
    "docs/ARCHITECTURE.md",
    "docs/kb/WORKLOG.md",
]

# docs/plans/*.md is the eighth place count claims live — the densest one, and the
# one this check could not see until 2026-12-04 (Gap D of the post-wave audit). A
# plan is a DATED document by nature, so the surface is scanned with an exemption
# the fixed surfaces do not need: a plan file that declares itself dated — the
# prose forms "dated-frozen" or "dated snapshot" — is a record of what was true on
# its date, and re-deriving its numbers from today's code reports drift forever.
# A plan file that does NOT declare itself dated is held to the same standard as
# AGENTS.md: its count claims must match the code.
PLANS_DIR = "docs/plans"
PLAN_DATED_RE = re.compile(r"dated[- ](?:frozen|snapshot)", re.IGNORECASE)

# A table row that names a script and carries a count claim:
#   | `scripts/test_genome.py` | 55/55 cases: ... | 2026-11-05 |
ROW_RE = re.compile(r"^\|\s*`(scripts/[^`]+\.py)`\s*\|([^|]*)\|")
# The two code blocks that repeat a count outside the table.
HEADLINE_RE = re.compile(r"python3\s+(scripts/test_genome\.py)\s*#\s*(\d+)/(\d+)")
MUTATION_RE = re.compile(r"python3\s+(scripts/mutation_check\.py)\s*#\s*(\d+)/(\d+)")

# Every suite the table is EXPECTED to name. The table is the source of
# truth for what to check, but it must not be the source of truth for
# WHICH suites exist: a row deleted from the table would otherwise take
# its own check with it, and the deletion would be silent. So the expected
# set is asserted here, and the table must still name every one of them.
EXPECTED_SUITES = {
    "scripts/test_genome.py",
    "scripts/test_v2_spine.py",
    "scripts/test_v2_contract_structure.py",
    "scripts/test_v2_admit_trust.py",
    "scripts/test_v2_wake_skill_memory.py",
    "scripts/test_v2_domains_debloat.py",
    "scripts/test_package.py",
    "scripts/test_package_modes.py",
    "scripts/check_docs_lint.py",
}

# A prose count claim about a suite's cases: "runs 38 independent cases",
# "38 independent cases, scratch-copy isolated", "70/70 suites". These are
# how README.md states the claim, and they are the shape that drifted there
# (38 claimed, 73 in the code) while AGENTS.md's own table stayed correct.
PROSE_RE = re.compile(r"(\d+)\s*(?:/\s*(\d+)\s*)?(?:independent\s+)?cases?\b")

# A lead paragraph of a dated WORKLOG entry is a historical record: it
# reports the counts that were true when the entry was written. Re-deriving
# those from today's code would flag every completed entry forever, which is
# noise that trains a reader to ignore the check. WORKLOG entries are dated
# with `- **YYYY-MM-DDThh:mm** — ...` at column 0; a count claim that sits in
# one of those paragraphs is a record, not a current claim. So the check
# ignores a count claim on a line whose own entry opens with a dated marker
# AND a second one following it (the marker-then-another-marker pair), which
# is the shape of the ledger's history.
DATED_ENTRY_RE = re.compile(r"^\s*-\s+\*\*\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\*\*")

# A WORKLOG SECTION heading, in the `## YYYY-MM-DD — title` form. The exemption
# above tests the LINE, so it cannot reach the ledger's older entries: those
# predate the `- **YYYY-MM-DDThh:mm**` marker convention and are dated only by
# their section heading, so a claim inside one (2026-10-30's "the live catalogue
# is 14 E-codes and 10 W-codes") is a dated historical record no marker test can
# ever reach, and the gate flags it once per run forever. Measured 2026-12-03:
# EVERY `##` section in docs/kb/WORKLOG.md carries a date in its heading, so a
# claim under a section heading there is history, not a claim about today's code.
SECTION_RE = re.compile(r"^##\s+\*{0,2}\d{4}-\d{2}-\d{2}")
WORKLOG = "docs/kb/WORKLOG.md"


def is_dated_record(rel: str, line: str, in_dated_section: bool,
                    before_marker_era: bool) -> bool:
    """Is this line a dated historical record rather than a claim about today's code?

    A WORKLOG line is history when its own entry opens with a `- **date**` marker.
    The ledger's OLDEST entries predate that marker convention and are dated only
    by their `## YYYY-MM-DD` section heading, so without a second test the gate
    reports them forever (measured 2026-12-03: docs/kb/WORKLOG.md:85, "the live
    catalogue is 14 E-codes and 10 W-codes", under `## 2026-10-30` at line 55).

    The section half is bounded by `before_marker_era`: it holds only for the
    sections that appear BEFORE the file's first `- **date**` marker. Without
    that bound the exemption swallows CURRENT claims too — a paragraph written
    today in an undated tail block sits under a dated heading and would be
    silently exempted (measured 2026-12-03 with a negative control: an undated
    "44 E-codes and 21 W-codes" appended after the last marker was swallowed;
    with the bound it is flagged). Every other surface states current claims,
    so only WORKLOG gets the section half of the rule.
    """
    if DATED_ENTRY_RE.search(line):
        return True
    return rel == WORKLOG and in_dated_section and before_marker_era


def marker_era_start(text: str) -> int:
    """The 1-based line of this WORKLOG's first `- **date**` marker.

    Returns a line number past the end of the file when no marker exists, which
    makes every section pre-era: a ledger that never adopted the convention is
    dated by its headings alone, whole file.
    """
    for n, line in enumerate(text.splitlines(), 1):
        if DATED_ENTRY_RE.match(line):
            return n
    return len(text.splitlines()) + 1


# ---- the module-, artifact- and blueprint-count claims (W1-1) ----
#
# The suite counts above were the shape that drifted first, so the check began
# there. The SAME failure was then measured on every other derived number the
# docs state: AGENTS.md "27 source modules" while src/ held 31, "6,749 lines"
# while the built artifact held 10,301, "10 manuals" while references/ held 14
# top-level ones. Each is the identical defect — a hand-corrected summary no
# check reads — so each gets the identical treatment: DERIVE it from the files
# it describes, and compare.
#
# The claim shape is `N source modules` / `N lines` / `N manuals` / `N
# ready-made KB shapes`, matched against the directory or file it names.
MODULES_RE = re.compile(r"(\d+)\s+source modules")
BUILT_LINES_RE = re.compile(r"\bscripts/genome\b[^\n]*?\((\d[\d,]*)\s+lines\)")
MANUALS_RE = re.compile(r"(\d+)\s+manuals\b")
BLUEPRINTS_RE = re.compile(r"(\d+)\s+(?:ready-made KB shapes|blueprints)\b")
# A catalogue-size claim ("N E-codes and M W-codes", "max E0NN") is the one class
# of count that has NO owner but the reader: minting a lint code rewrites it, and
# nothing derived it, so it rotted three times before this regex existed. The two
# numbers below are read out of src/ the same way `check_code_frontier.py` reads
# them, so the claim and the frontier check cannot disagree.
CODES_RE = re.compile(r"(\d+)\s+E-codes and (\d+)\s+W-codes")
MAX_FLAT_RE = re.compile(r"\(max \*\*(E|W)(\d+)\*\*; free")


def plan_surfaces() -> list[str]:
    """The plan files held to the count-claim standard: every *.md under the plans
    dir that does not declare itself dated. A missing dir yields no surfaces, not an
    error — a repo that never wrote a plan has nothing to check.

    GENOME_PLANS_DIR overrides the directory (absolute or repo-relative): the gate's
    own test points it at a scratch dir, because the cases run in parallel and a
    fixture written into the live docs/plans would race the sibling counts case."""
    override = os.environ.get("GENOME_PLANS_DIR")
    pdir = (Path(override).expanduser() if Path(override).expanduser().is_absolute()
            else REPO / override) if override else REPO / PLANS_DIR
    if not pdir.is_dir():
        return []
    out = []
    for p in sorted(pdir.glob("*.md")):
        if not p.is_file():
            continue
        if PLAN_DATED_RE.search(p.read_text(errors="replace")):
            continue
        try:
            out.append(p.relative_to(REPO).as_posix())
        except ValueError:
            out.append(str(p))
    return out


def case_count(rel: str) -> int:
    """How many cases a suite holds, or None if it has no case decorator.

    A suite is a file whose cases are decorated with @case. A script with
    no @case decorators is NOT a suite with a countable set of cases — it is
    a check that either passes or fails — so it has no `n/n` claim to
    verify, and AGENTS.md's row for it correctly carries no count.
    """
    text = (REPO / rel).read_text()
    n = len(re.findall(r"^@case", text, re.M))
    return n if n else None


def mutation_count() -> int:
    """How many mutations mutation_check.py declares, from its own list."""
    text = (REPO / "scripts" / "mutation_check.py").read_text()
    i = text.index("MUTATIONS = [")
    body = text[i:text.index("\n]\n", i)]
    # each entry is a 4-space-indented parenthesized tuple whose first item
    # is the mutation's name
    return len(re.findall(r"^\s{4}\(\"", body, re.M))


def src_modules() -> int:
    """How many modules `src/NN_*.py` actually holds."""
    return len([p for p in (REPO / "src").glob("*.py") if p.name[0].isdigit()])


def built_lines() -> int:
    """How many lines the built artifact `scripts/genome` actually holds."""
    return len((REPO / "scripts" / "genome").read_text().splitlines())


def manuals() -> int:
    """How many manuals live at the top of `references/` (not its subdirs)."""
    return len([p for p in (REPO / "references").glob("*.md") if p.is_file()])


def blueprints() -> int:
    """How many blueprints `blueprints/*.toml` actually holds."""
    return len(list((REPO / "blueprints").glob("*.toml")))


def _flat_codes(sev: str | None = None) -> set[str]:
    """The lint codes `src/` actually emits, optionally filtered to one severity.

    The scan matches `scripts/check_code_frontier.py`'s `emitted()` exactly — the
    f-string form, the bare-append form and the `code = "E..."` form — so a catalogue
    claim and the frontier gate read the same truth. The scan was widened with the
    frontier on 2026-12-23 — the ternary `else` arm and the `_v3_findings` param
    form are emissions too, and without them W030 read as nonexistent here while
    `check_code_frontier.py` (once fixed) saw it live. Family codes (E1xx, E2xx,
    E3xx, E5xx, E6xx, OB0xx, PR0xx) are excluded: they are named ranges, never the
    flat allocation a catalogue claim is about, and including them would make the
    claim unmatchable.
    """
    src = REPO / "src"
    out: set[str] = set()
    for f in sorted(src.glob("*.py")):
        text = f.read_text(errors="replace")
        for m in re.finditer(r'(?:append|extend|out \+=)\s*\(?\s*"([A-Z]{1,3}\d{3})\b', text):
            out.add(m.group(1))
        for m in re.finditer(r'f"([A-Z]{1,3}\d{3})\b', text):
            out.add(m.group(1))
        for m in re.finditer(r'=\s*"([A-Z]{1,3}\d{3})"', text):
            out.add(m.group(1))
        for m in re.finditer(r'else\s+"([A-Z]{1,3}\d{3})"', text):
            out.add(m.group(1))
        for m in re.finditer(r'_v3_findings\([^)]*?"([A-Z]{1,3}\d{3})"', text):
            out.add(m.group(1))
    return {c for c in out if (sev is None or c[0] == sev) and c[1] == "0" and len(c) == 4}


def flat_codes() -> tuple[int, int]:
    """(E-codes, W-codes) in the flat E0xx/W0xx allocation."""
    return len(_flat_codes("E")), len(_flat_codes("W"))


def flat_codes_range(sev: str) -> list[int]:
    """Every flat number this severity emits, as ints: `[1, 2, 3, ..., 22]`."""
    return sorted(int(c[1:]) for c in _flat_codes(sev))


def check_claim(rel: str, numerator: int, denominator: int, where: str,
                actual: int, drift: list) -> None:
    """Check one `n/n` claim against the count the code actually has."""
    if numerator != denominator:
        drift.append(
            f"{where}: claims {numerator}/{denominator} — a suite that does not "
            f"pass every case is not green")
    if denominator != actual:
        drift.append(f"{where}: says {denominator}, the code has {actual}")


def main() -> int:
    drift = []
    checked = 0

    # 0. the surfaces themselves must exist; a renamed or deleted surface
    # would otherwise take its claims with it and be silent.
    for rel in SURFACES:
        if not (REPO / rel).is_file():
            drift.append(f"{rel}: a checked surface does not exist")
    if not AGENTS.is_file():
        print(f"no AGENTS.md at {AGENTS}", file=sys.stderr)
        return 1
    agents = AGENTS.read_text()

    # 1. table rows: only AGENTS.md has the suite table, and the expectation
    # set belongs to it.
    named = set()
    for line in agents.splitlines():
        m = ROW_RE.match(line)
        if not m:
            continue
        rel, cell = m.group(1), m.group(2)
        named.add(rel)
        path = REPO / rel
        if not path.is_file():
            drift.append(f"{rel}: the table names it, but the file does not exist")
            continue
        cm = re.search(r"(\d+)\s*/\s*(\d+)", cell)
        actual = case_count(rel)
        if not cm:
            # A row with no count is only correct if the file has no
            # countable cases. If it DOES have cases and the row is silent,
            # the table is hiding a count that could be wrong.
            if actual is not None:
                drift.append(
                    f"{rel}: the table row carries no `n/n` count, but the file "
                    f"has {actual} cases")
            continue
        if actual is None:
            drift.append(
                f"{rel}: the table row claims {cm.group(0)}, but the file has no "
                f"@case cases to count")
            continue
        checked += 1
        check_claim(rel, int(cm.group(1)), int(cm.group(2)),
                    f"{rel} (the AGENTS.md table row)", actual, drift)

    # 2. every suite the table is expected to name, but does not
    for rel in sorted(EXPECTED_SUITES - named):
        drift.append(f"{rel}: no table row in AGENTS.md names it at all")

    # 3. prose and headline claims on EVERY surface — the fixed list plus the
    # plan files that did not declare themselves dated. A line naming a suite
    # file and then a count is compared to that file's own case count, so a
    # README claim cannot rot while the AGENTS table stays correct.
    extra = plan_surfaces()
    for rel in SURFACES + extra:
        path = REPO / rel
        if not path.is_file():
            continue
        text = path.read_text()
        section_dated = False
        era = marker_era_start(text) if rel == WORKLOG else 0
        for n, line in enumerate(text.splitlines(), 1):
            where = f"{rel}:{n}"
            if rel == WORKLOG and line.startswith("## "):
                section_dated = SECTION_RE.match(line) is not None
            if is_dated_record(rel, line, section_dated, n < era):
                continue
            # the code-block forms: `python3 scripts/x.py  # 70/70 ...`
            for hm in (HEADLINE_RE, MUTATION_RE):
                h = hm.search(line)
                if not h:
                    continue
                checked += 1
                # the mutation claim counts MUTATIONS, not @case cases
                actual = (mutation_count() if h.group(1) == "scripts/mutation_check.py"
                          else case_count(h.group(1)))
                if actual is None:
                    drift.append(f"{where}: claims {h.group(2)}/{h.group(3)} about a file with no @case cases")
                    continue
                check_claim(h.group(1), int(h.group(2)), int(h.group(3)),
                            where, actual, drift)
            # the prose form: a suite name and a case count on one line
            for sm in re.finditer(r"(scripts/[\w./-]+\.py)", line):
                suite = sm.group(1)
                if not (REPO / suite).is_file():
                    continue
                pm = PROSE_RE.search(line)
                if not pm:
                    continue
                # a dated WORKLOG entry's own text is history, not a claim
                # about today's code — see is_dated_record.
                if is_dated_record(rel, line, section_dated, n < era):
                    continue
                actual = case_count(suite)
                if actual is None:
                    continue
                claimed = int(pm.group(2) or pm.group(1))
                checked += 1
                check_claim(suite, claimed, claimed, where, actual, drift)

    # 4. the derived numbers: modules, built-artifact lines, manuals, blueprints.
    #    Each claim is matched per LINE, so a surface that states two of them
    #    (AGENTS.md does) is checked on both, and a surface that states none
    #    states no claim to drift.
    for rel in SURFACES + extra:
        path = REPO / rel
        if not path.is_file():
            continue
        path_text = path.read_text()
        section_dated = False
        era = marker_era_start(path_text) if rel == WORKLOG else 0
        for n, line in enumerate(path_text.splitlines(), 1):
            where = f"{rel}:{n}"
            if rel == WORKLOG and line.startswith("## "):
                section_dated = SECTION_RE.match(line) is not None
            if is_dated_record(rel, line, section_dated, n < era):
                continue   # a worklog entry's own history
            m = MODULES_RE.search(line)
            if m:
                checked += 1
                if int(m.group(1)) != src_modules():
                    drift.append(f"{where}: says {m.group(1)} source modules, src/ has {src_modules()}")
            m = BUILT_LINES_RE.search(line)
            if m:
                checked += 1
                n_claimed = int(m.group(1).replace(",", ""))
                if n_claimed != built_lines():
                    drift.append(f"{where}: says {m.group(1)} lines in scripts/genome, "
                                 f"the artifact has {built_lines()}")
            m = MANUALS_RE.search(line)
            if m:
                checked += 1
                if int(m.group(1)) != manuals():
                    drift.append(f"{where}: says {m.group(1)} manuals, references/ has {manuals()}")
            m = BLUEPRINTS_RE.search(line)
            if m:
                checked += 1
                if int(m.group(1)) != blueprints():
                    drift.append(f"{where}: says {m.group(1)} blueprints, blueprints/ has {blueprints()}")
            m = CODES_RE.search(line)
            if m:
                checked += 1
                n_e, n_w = flat_codes()
                if (int(m.group(1)), int(m.group(2))) != (n_e, n_w):
                    drift.append(f"{where}: says {m.group(1)} E-codes and {m.group(2)} W-codes, "
                                 f"src/ emits {n_e} and {n_w}")
            m = MAX_FLAT_RE.search(line)
            if m:
                checked += 1
                hi = max(flat_codes_range(m.group(1)))
                if int(m.group(2)) != hi:
                    drift.append(f"{where}: says the max flat {m.group(1)} code is {m.group(2)}, "
                                 f"src/ emits up to {hi:03d}")

    if drift:
        print("AGENTS.md and the other doc surfaces' count claims have drifted from the code:")
        for d in drift:
            print("  " + d)
        print(f"\n{len(drift)} drifted claim(s). Correct AGENTS.md, or add the")
        print("missing cases, and re-run. A stale count is a summary that lies.")
        return 1
    print(f"check_suite_counts: {checked} count claims across "
          f"{len(SURFACES) + len(extra)} doc surfaces all match the code")
    return 0


if __name__ == "__main__":
    sys.exit(main())
