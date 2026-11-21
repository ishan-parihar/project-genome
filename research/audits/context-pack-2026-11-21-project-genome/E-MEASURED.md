# E-MEASURED — the figures this round packs, and how each is re-derived

Generated 2026-11-21 21:09 IST by `measure_round.py --fast` in this directory. Every line names the
command that produced it. `--fast` skips `genome installs verify`, which walks the whole
estate (~2 min); the full run's figures are quoted separately below.

The script's own source is packed as section **H-MEASURE** — a figure whose producer is
not in the pack is a claim, not a measurement.

| figure | value | how it is produced |
|---|---|---|
| distinct inodes across all entry points | `1` | CLI file per path: a directory target -> <target>/scripts/genome, a file target -> itself; os.stat(...).st_ino, over 7 paths |
| inode 614509052 held by 7 path(s) | `.agents/skills/project-genome, .zcode/skills/project-genome, .codegpt/skills/project-genome, .claude/skills/project-genome, .codex/skills/project-genome, .config/opencode/skills/project-genome, .local/bin/genome` | same file |
| VERSION: src/ vs scripts/genome | `2026.11.21-2` | grep '^VERSION' in src/01_constants.py and scripts/genome |
| build.py on a same-version change | `exit 1` | python3 scripts/build.py in a copy with VERSION forced back |
|   refusal message | `refusing: <VERSION> was released as <64-hex sha256> (see H-MEASURE)` | its first line |
|   artifact unchanged after refusal | `YES` | md5(scripts/genome) before vs after the refused build |
| command map | `check_command_map: 53 registered, 53 documented, 0 phantom, 0 undocumented` | python3 scripts/check_command_map.py |
| registry rows naming project-genome | `7` | /home/ishanp/.config/genome/installs.json |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=skill project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |
|   row kind=dev project-genome | `claimed 2026.11.21-1 / measured 2026.11.21-2` | installs.json vs the file on disk |

## The load-bearing figure

**One inode, seven paths.** Six harness skill roots and the executable on `PATH` are the
same file, so they cannot be at different versions. The script counts distinct `st_ino`
over the CLI file each path resolves to.

The first version of the script printed `2`: it compared the *directory* six roots link to
against the *file* `~/.local/bin/genome` links to. Wrong in the direction that would have
made the central claim look false. The corrected rule is in the table above and in H-MEASURE.

## Estate-wide, full run only (`--fast` omits this)

`genome installs verify --against-shipped`: **78 BEHIND**, **58 UNPUSHED**, **0 rows
naming project-genome**. The zero is the point — before the unification it named three
published copies as BEHIND. Re-derive by running the script without `--fast`.

