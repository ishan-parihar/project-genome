## Installer guard parity — what is checked, and what is not

The two installers implement ONE decision: *given a canonical destination, may this run
modify it?* The decision has two inputs — is it a link, is its tree dirty — and three
outcomes: leave it alone (link), refuse (dirty clone), proceed (clean clone or absent).

`install.sh` and `install.ps1` each compute those inputs themselves, because the platform
primitives differ (`-L` vs `LinkType`, `git status --porcelain` in both). What must NOT
differ is the **order** and the **scope**: the link test before the `.git` test, and the
whole tree before the reset. `scripts/check_ps1.py` asserts exactly those two properties
for both files, because they are what decided the three defects fixed on 2026-11-21:

- the reset ran outside the branch that warned (scope)
- the dirty check read `scripts/genome` alone (scope)
- the link branch came after `Test-Path` (order)

What the check CANNOT prove, and says so: that `install.ps1` parses under `pwsh`. No
PowerShell is installed on the host this was measured on (`scripts/check_ps1.py` is a
structural check, not a runtime one). It proves the SHAPE that decides behaviour; it does
not prove the script runs. That limit is declared here so a later reader does not read a
green check as a green installer.

Adding a guard to one installer and not the other is the failure this section exists to
stop. If you add one, add it to `check_guard_shape`'s pairs (or to the needle list) in
the same change.
