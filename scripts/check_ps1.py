#!/usr/bin/env python3
"""A structural check for install.ps1, for hosts with no PowerShell.

There is no pwsh here and no .NET SDK to get one (only the dotnet RUNTIME), so
the Windows installer cannot be executed or parsed on this machine. That is a
real limit and this file does not pretend to remove it: it only catches the class
of error that a missing `pwsh` otherwise hides — the unbalanced braces and orphaned
closers that a hand edit introduces, which is what happened while adding the
registry section (an orphan `}` and a duplicated line made the file unparseable,
and nothing on this host could have caught it).

Run: python3 scripts/check_ps1.py [path]   (stdlib only)
Exit 0 when the structure balances, 1 when it does not.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent / "install.ps1"


def strip_comment(line: str) -> str:
    """Remove a trailing # comment. Does not understand PowerShell heredocs or
    '# inside a string' precisely, but avoids the two common traps."""
    out, in_s = [], None
    i = 0
    while i < len(line):
        ch = line[i]
        if in_s:
            if ch == in_s:
                in_s = None
            out.append(ch)
        elif ch in "'\"":
            in_s = ch
            out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _span(text: str, start: str, end: str) -> str | None:
    """The text from `start` up to (not including) `end`, or None if either is absent."""
    i = text.find(start)
    if i < 0:
        return None
    j = text.find(end, i)
    if j < 0:
        return None
    return text[i:j]


def check_guard_shape(sh: str, ps1: str) -> list[str]:
    """Assert the SHAPE of the canonical-destination guard in both installers.

    The parity list below checks that a needle appears in each file. That is necessary
    and not sufficient: all three defects fixed on 2026-11-21 had the string
    `"not resetting it"` present in BOTH installers while one of them printed it and
    then reset anyway. A text-presence check cannot see a statement that is present and
    unreachable, or one that runs after the guard it appears to obey.

    So these three assertions are about ORDER and SCOPE, which is what actually decides
    the behaviour. No PowerShell is needed to check them: they are properties of the
    source, and each one was chosen because a measured defect violated it.
    """
    problems: list[str] = []
    pairs = [
        ("bash", sh, 'CANON_DEST="$SKILL_CANON_ROOT/$TARGET_NAME"',
         '[ -n "$GENOME_BIN" ]', 'if [ -L "$CANON_DEST" ]; then',
         'elif [ -d "$CANON_DEST/.git" ]; then',
         '$(git -C "$CANON_DEST" status --porcelain', 'git -C "$CANON_DEST" reset --hard'),
        ("PowerShell", ps1, '$canonDest = Join-Path $script:SkillCanonRoot $TargetName',
         'if ($genomeCmd) { reg_install \'skill\' $canonDest',
         'if ($canonIsLink) {', "elseif (Test-Path (Join-Path $canonDest '.git'))",
         '$dirty = & git -C $canonDest status --porcelain', 'git -C $canonDest reset --hard'),
    ]
    for platform, text, start, end, link_branch, git_test, dirty_probe, reset in pairs:
        block = _span(text, start, end)
        if block is None:
            problems.append(f"guard shape ({platform}): could not find the canonical-destination "
                            f"block between {start[:40]!r} and {end[:40]!r}")
            continue

        # 1. the link branch must come FIRST. Test-Path follows a link, so a `.git`
        #    test placed above the link branch cannot tell a link from a clone and will
        #    reset --hard a linked canonical destination - the developer's own tree.
        li, gi = block.find(link_branch), block.find(git_test)
        if li < 0:
            problems.append(f"guard shape ({platform}): no link branch at the canonical "
                            f"destination ({link_branch!r})")
        elif gi < 0:
            problems.append(f"guard shape ({platform}): no .git test found ({git_test!r})")
        elif li > gi:
            problems.append(f"guard shape ({platform}): the link branch is tested AFTER the "
                            f".git test, so Test-Path follows the link and the reset runs "
                            f"against the linked tree")

        # 2. the dirty check must cover the WHOLE tree. A single-path diff on
        #    scripts/genome leaves src/, SKILL.md and references/ unprotected while the
        #    one file it checks is clean.
        if dirty_probe not in block:
            problems.append(f"guard shape ({platform}): the dirty check does not use "
                            f"{dirty_probe!r} - a single-path diff guards one file while "
                            f"another takes the damage")

        # 3. the reset must be REACHABLE ONLY THROUGH the dirty branch. Textually: the
        #    span from the dirty probe to the reset (inclusive) must contain a branch
        #    keyword. The broken shape puts the warn inside `if (...) { ... }` and the
        #    reset on the next line at the same level - present, and unconditional.
        di, ri = block.find(dirty_probe), block.find(reset)
        if di < 0:
            problems.append(f"guard shape ({platform}): no dirty probe found ({dirty_probe!r})")
        elif ri < 0:
            problems.append(f"guard shape ({platform}): no reset found ({reset!r})")
        elif ri < di:
            problems.append(f"guard shape ({platform}): the reset precedes the dirty check")
        else:
            between = block[di:ri + len(reset)]
            if not re.search(r"\b(else|elif)\b", between):
                problems.append(
                    f"guard shape ({platform}): the reset is not inside a branch - it runs "
                    f"after the warning rather than in place of it, so the guard reports a "
                    f"refusal the tree has already ignored")
    return problems


def check(path: Path) -> int:
    text = path.read_text()
    lines = text.splitlines()
    problems = []
    # Track openers with their line and column, and pair each closer with the
    # opener it actually closes. A heuristic that inspects only the previous line
    # flags every legitimate `}` in the file (it did), so the pairing is real.
    stack: list[tuple[int, str]] = []
    for n, raw in enumerate(lines, 1):
        code = strip_comment(raw)
        for col, ch in enumerate(code, 1):
            if ch == "{":
                stack.append((n, code.strip()))
            elif ch == "}":
                if not stack:
                    problems.append(f"line {n}: a closing brace with no opener")
                else:
                    opener_line, opener = stack.pop()
                    # the opener statement must contain a block keyword
                    # `[ordered]@{` is the ordered-hashtable literal (install.ps1 writes
                    # the skills-lock JSON through it). It opens no block, but it does
                    # open a brace — without this alternative the checker reports every
                    # hashtable literal as a mis-nested block and, worse, the real
                    # brace counts go unverifiable again. The test is the shape of the
                    # opener (`<something> = [ordered]@{`), not its key names, because
                    # the JSON it builds is not fixed.
                    if not re.search(r"\(|\b(if|else|elseif|function|try|catch|finally|foreach|switch|param)\b", opener) \
                            and not re.search(r"=\s*\[ordered\]@\{", opener):
                        problems.append(
                            f"line {n}: closes a block opened at line {opener_line} by a statement "
                            f"that does not open one: {opener[:60]!r}"
                        )
    if stack:
        problems.append(f"unbalanced braces: {len(stack)} unclosed opener(s) at lines {[s[0] for s in stack[:5]]}")
    parens = strip_comment(text)
    if (parens.count("(") - parens.count(")")) != 0:
        problems.append(f"unbalanced parens: {parens.count('(') - parens.count(')')}")

    # the cross-installer parity this repo actually depends on: every guard present
    # in install.sh must also exist in install.ps1, or the Windows installer is not
    # the same installer.
    pair = path.parent / "install.sh"
    if pair.is_file():
        sh = pair.read_text()
        # ... and the shape, not only the presence. See check_guard_shape.
        problems += check_guard_shape(sh, text)
        # needle, the file it must appear in, the human-readable name.
        # 'both' means the guard must appear in BOTH installers, and the loop below
        # checks both directions - a pair that lives on only one platform is a real
        # asymmetry and must be named as one-sided explicitly, not left as a 'both'
        # that silently fails.
        guards = [
            ("externally-managed", "both", "externally-managed venv fallback"),
            ("--force-reinstall", "both", "force-reinstall on the venv rung"),
            ("not resetting it", "both", "vendored-copy reset guard"),
            ("needs git to fetch the bundle", "both", "--skill prerequisite at request time"),
            ("installs register", "both", "registry record of this install"),
            # Platform-native, so one-sided by construction: bash names the resolved
            # bin's directory with $BIN_DIR_FOUND, PowerShell with $script:VenvBinDir.
            # Comparing these across files would report a permanent parity gap, so
            # each is checked only in the file that owns the construct.
            ("BIN_DIR_FOUND", "sh", "verify checks the binary this run installed (bash)"),
            ("VenvBinDir", "ps1", "verify checks the binary this run installed (PowerShell)"),
            # The parity pairs added by the red-team round: each one closes a gap
            # that a mutation exposed. The skill-registration pair exists because
            # removing `reg_install 'skill'` from install.ps1 passed this checker
            # silently - the Windows installer recorded the bin but not the bundle,
            # so `genome installs verify` accused a knowingly-installed copy of drift.
            ("register_install skill", "sh", "skill bundle registered (bash)"),
            ("reg_install 'skill'", "ps1", "skill bundle registered (PowerShell)"),
            # The canonical-root convention: one real copy at ~/.agents/skills (the
            # only root a skills backup covers), a link in every other root. Adding
            # this pair because the four-clone loop it replaces was the measured
            # defect — four 4.8 MB copies of one skill, none of them the backup's.
            # The needle in each file is the constant, so a rename on one platform
            # alone is reported rather than silently diverging.
            ("SKILL_CANON_ROOT", "sh", "canonical skills root (bash)"),
            ("$script:SkillCanonRoot", "ps1", "canonical skills root (PowerShell)"),
            # The relative link target is computed per root depth (a fixed
            # `../.agents/skills/..` resolves to `~/.claude/.agents/skills/..`), and
            # that computation must exist on both platforms for the same reason.
            ("os.path.relpath", "sh", "computed relative link target (bash)"),
            ("GetRelativePath", "ps1", "computed relative link target (PowerShell)"),
            # The .skill-lock.json entry: without it `npx skills add` installs a second
            # copy beside ours and `npx skills update` never refreshes ours.
            (".skill-lock.json", "sh", "skills-lock entry written (bash)"),
            (".skill-lock.json", "ps1", "skills-lock entry written (PowerShell)"),
            # The pre-publication retry. Without this pair, one installer degrades to
            # the from-git path while the other reports a dead end, which is exactly
            # the defect that made the README one-liner exit 1 on a working machine.
            ("not on PyPI yet", "both", "pre-publication from-git retry"),
            # Update guidance: an installed user's next question has an answer on
            # both platforms or the installer has a platform-dependent hole.
            ("To update later", "both", "update guidance in the success summary"),
            # The worktrunk step is opt-in on both platforms (a user who wanted the
            # CLI must not receive a second binary they never asked for), and both
            # name the same cargo fallback so neither loses the non-native path.
            ("--with-worktrunk", "sh", "worktrunk install step is opt-in (bash)"),
            ("[switch]$Worktrunk", "ps1", "worktrunk install step is opt-in (PowerShell)"),
            ("cargo install worktrunk --locked", "both", "worktrunk cargo fallback one-liner"),
            # On Windows the binary is git-wt (wt.exe is Windows Terminal's own command);
            # the doctor's missing-wt check keys on the same two names.
            ("git-wt", "ps1", "worktrunk's Windows binary name is checked, not just wt"),
        ]
        for needle, where, label in guards:
            if where == "both":
                if needle not in text:
                    problems.append(f"parity gap — {label}: present in install.sh but missing from install.ps1")
                if needle not in sh:
                    problems.append(f"parity gap — {label}: present in install.ps1 but missing from install.sh")
            elif where == "sh":
                if needle not in sh:
                    problems.append(f"missing guard — {label} in install.sh")
            else:
                if needle not in text:
                    problems.append(f"missing guard — {label} in install.ps1")

    if problems:
        print(f"FAIL {path.name}:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"ok  {path.name}: structure balances, parities hold ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(check(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT))
