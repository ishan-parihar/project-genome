---
id: "RG-2026-12-25-guard-hook-cli-skew"
state: "mitigated-local-upstream-pending"
---

# Regression / incident: `genome guard --json` hook blocks every tool call when the installed CLI lacks `guard` (2026-12-25)

**Audience:** project-genome orchestrator architect
**Status:** local machine repaired (fail-open wrapper); upstream fix outstanding on `main`
**Severity:** P0 — total tool-call outage for every harness that imports `~/.claude/settings.json`

---

## 1. What happened

All Devin CLI tool calls on the owner's host failed with:

```
todo_write failed: Tool rejected: usage: genome [-h] [--version]
  {init,modules,lint,...,feed} ...
genome: error: argument cmd: invalid choice: 'guard' (choose from 'init', 'modules', ...)
Hook block: /home/ishanp/.local/bin/genome guard --json (pre_tool) · Failed
```

`read`, `search`, `todo_write` — every tool in the session was rejected. The same rejection log appeared for Claude Code, because Devin imports Claude Code hooks from `~/.claude/settings.json`.

## 2. Root cause (five links in one chain)

1. **The hook was installed by genome itself.** `genome guard install --host claude-code --apply` merges a raw command entry into `~/.claude/settings.json`:
   - `src/16g_guard.py:753-755` (`_guard_claude_merge`): `{"type":"command","command":"genome guard --json"}`
   - No wrapper script, no existence check, no fail-open path.
2. **Devin imports Claude Code hooks.** Devin CLI 3000.18.2 docs (`share/devin/docs/extensibility/hooks/overview.mdx:203-213`) list `~/.claude/settings.json` `"hooks"` (Claude Code format) as a loaded hook source. `~/.config/devin/config.json` holds only herdr/orca hooks; the genome entry arrives via import.
3. **The installed CLI was downgraded to a build without `guard`.** The hook worked against a local guard-capable build; the binary was then replaced by the `main` release:
   - `~/.local/bin/genome` → `~/.local/share/uv/tools/project-genome/bin/genome` (uv tool installed from `git https://github.com/ishan-parihar/project-genome.git`, i.e. default branch `main`).
   - Installed version: `genome 2026.12.20-6` — matches the last entry in `main`'s `scripts/releases.txt`.
   - `main` does **not** contain `src/16g_guard.py`. `guard` first appears on wave3 at `2026.12.23-7`; `wave5/release` is at `2026.12.25-3` and registers `guard` at `src/19_main.py:139`. `main` is 4+ releases behind and has no `mcp`, `serve`, or `hooks` either.
   - `install.sh` installs `git+$REPO` (lines ~123, 232), which resolves to `main` — so a reinstall silently replaces a newer wave build with the frozen main release.
   - The skill-vendored build `~/.agents/skills/project-genome/scripts/genome` (`2026.12.23-8`) still had `guard`; the owner's fresh reinstall (symlink recreated 2026-12-25 04:25) lost it.
4. **argparse turns the missing subcommand into exit code 2.** `src/19_main.py:419-431` catches `SystemExit` only to emit a JSON error under `--json`, then re-raises. Unknown `cmd` → `parser.error()` → **exit 2**, before any guard code or never-fail contract can run.
5. **Exit 2 means "block" to the harness.** Devin hook docs: exit `2` = *Block — action is denied*; other non-zero = logged error, no block (same semantics in Claude Code). So an advisory hook that is merely *unavailable* becomes a universal deny. `genome guard`'s own contract (`src/16g_guard.py:658-663`) says "never exits non-zero except `--enforce`", but that contract is bypassed by argument parsing.

### Secondary defect in wave5's shipped adapter

`plugins/claude-code/scripts/guard-adapter.sh` has the same poison:
- It runs `genome guard --enforce --json` and treats **any** exit 2 as a hard block, propagating exit 2 with stderr (lines ~33-43).
- argparse's "invalid choice: 'guard'" also exits 2, so the adapter cannot distinguish "guard denied" from "guard subcommand does not exist in this build". On a downgraded CLI it re-creates the exact outage even through the plugin.

## 3. Evidence / reproduction

```sh
# 1. installed binary has no guard (zero matches for "guard" in bundled module)
genome --version                                  # genome 2026.12.20-6
echo '{}' | genome guard --json; echo "EXIT=$?"
# stderr: genome: error: argument cmd: invalid choice: 'guard' (...)
# stdout: {"error": "argument error: guard --json", "exit_code": 2}
# EXIT=2

# 2. hook lives in Claude Code settings
sed -n '42,62p' ~/.claude/settings.json
# "command": "/home/ishanp/.local/bin/genome guard --json"   (was line 60)

# 3. devin imports claude hooks
grep -n 'settings.json' ~/.local/share/devin/cli/_versions/3000.18.2/share/devin/docs/extensibility/hooks/overview.mdx
# 212: | `~/.claude/settings.json` | `"hooks"` key (Claude Code format) |

# 4. wave5 adapter's exit-2 ambiguity
sed -n '33,43p' ~/wt-wave5-release/plugins/claude-code/scripts/guard-adapter.sh

# 5. main vs wave5
git -C ~/Documents/github/agentic-systems/project-genome show main:src/19_main.py | grep '"guard"'   # (none)
git -C ~/Documents/github/agentic-systems/project-genome log --all --oneline --diff-filter=A -- src/16g_guard.py
# 6554d03 feat(wave3): L2 guard/mcp/serve/hooks + L4 Graphify integration (2026.12.23-7)
```

## 4. Local remediation applied (host ishanp)

- **New fail-open adapter:** `~/.local/bin/genome-hook` (bash).
  - Never exits non-zero. Buffers stdin once, then tries candidates in order:
    `$GENOME_HOOK_BIN` → `genome` on PATH → `~/.agents/skills/project-genome/scripts/genome` → `~/.local/share/uv/tools/project-genome/bin/genome`.
  - Accepts a candidate only when `guard --json` exits 0 and returns a JSON object with a `decision` key.
  - **Advisory by default** (no block output). `GENOME_GUARD_ENFORCE=1` opts into emitting Claude-style `permissionDecision: deny` JSON (exit 0, harness-native) for `SEAL`/`DENY`.
  - Logs degradation/skew once per state change to `~/.local/state/genome/hook.log` (bounded); `genome-hook doctor` prints version + `guard=` per candidate.
- **Rewired the live hook:** `~/.claude/settings.json:60` now runs `/home/ishanp/.local/bin/genome-hook guard` instead of raw `genome guard --json`. Since Devin imports this file, devin is repaired too. No other harness config on the host referenced a genome command.
- Verified: `genome-hook doctor` reports `2026.12.20-6 guard=NO` for the uv/PATH binaries and `2026.12.23-8 guard=yes` for the vendored build; `genome-hook guard` exits 0 for `{}`, for a `Write` payload, with a bogus `GENOME_HOOK_BIN`, and with `PATH=/usr/bin:/bin`; settings JSON validates.

## 5. Required upstream fixes (so this cannot recur)

### F1 — Fail-open at the CLI boundary (P0)
Unknown subcommand / argparse error must not be able to block a harness hook.
- Either: `src/19_main.py:419-431` — for invocation shaped like a hook adapter (or whenever exit would be 2 due to argument parsing), emit a machine-readable error and exit **0**; keep non-zero exits only for deliberate `--enforce` blocks and interactive use.
- Or (minimum): every installed hook command goes through a wrapper that converts all failures (including argparse exit 2) to exit 0 and logs. Raw `genome guard --json` must never be written into any harness config.

### F2 — `guard install` must install the fail-open wrapper (P0)
`src/16g_guard.py:_guard_claude_merge` (line ~754) currently merges `"command": "genome guard --json"`. Change it to:
1. Resolve the absolute `genome` path at install time.
2. Install a small wrapper (e.g. `~/.config/genome/guard/claude-pretool.sh`) that: probes `genome guard` availability; on any failure exits 0 and logs once; only emits harness-native deny JSON when explicitly enforcing.
3. Merge the wrapper command, not the raw CLI.
4. Also update `_GUARD_SNIPPET` (line ~697) used for cursor/codex/opencode/pi.
5. Make `guard install` idempotent-repair: re-running replaces a stale raw entry.

### F3 — Fix the plugin adapter's exit-2 ambiguity (P0)
`plugins/claude-code/scripts/guard-adapter.sh`:
- Distinguish "guard exited 2 with a decision document (SEAL/deny code)" from "CLI failed before producing a decision" — require a parseable JSON `decision` before treating exit 2 as a block.
- Detect unsupported subcommand (`invalid choice`) / usage output and fail open exit 0, logging a skew warning.
- Same change in any codex/opencode/pi adapter that mirrors this pattern.

### F4 — Release/main skew is a correctness bug (P1)
- `main` lacks `guard`, `mcp`, `serve`, `hooks`, and wave5 features while `install.sh` installs from `main` (`git+$REPO`). Merge `wave5/release` (or pin `install.sh` to a release tag) so "install latest" cannot move backwards across the guard/mcp surface.
- Add a release gate: the published tag's `genome --help` must include every subcommand any shipped installer/adapter/plugin can call; fail the release if `guard install` writes a command the same binary rejects.
- `install.sh` selecting `main` should print the resolved version and refuse to downgrade without `--force-downgrade` (or at least warn).

### F5 — Regression test (P1)
Add a test (pytest or shell) that asserts the failure mode:
1. Build a fake/old `genome` whose `guard` subcommand is absent (or returns argparse exit 2).
2. Point the hook adapter at it, feed a `PreToolUse` payload, assert **exit 0** (no block) and a logged skew entry.
3. Assert `_guard_claude_merge` writes a wrapper command, never raw `genome guard --json`.
4. CI check: every `PreToolUse` command genome writes must succeed (exit 0) against the *current* released binary and against a deliberately broken one.

### F6 — Operability (P2)
- Ship `genome guard doctor` (or extend `genome doctor`) to report: hook command found in each harness config, resolved binary version, and whether that binary supports `guard`. The local wrapper's `doctor` is a reference implementation.
- Document in `references/runtime.md` that hook exit code 2 is reserved for deliberate enforcement and that "command not found / bad arg" must map to allow.

## 6. Invariants to keep

- A hook that is advisory must degrade to **allow**, never to block.
- Exit 2 from a `PreToolUse` hook is a security decision; it must require a parsed decision, never an incidental CLI error.
- "Install latest" must be monotonic for the command surface hooks depend on; the installed version and the hook's required subcommands must be checked together.
- One host's hook config (`~/.claude/settings.json`) is inherited by other harnesses (Devin, etc.). Changes there have multi-harness blast radius.

## 7. Local artifacts for debugging

| Path | Purpose |
|---|---|
| `~/.local/bin/genome-hook` | fail-open adapter (`guard` / `doctor`) |
| `~/.local/state/genome/hook.log` | degradation + skew breadcrumbs |
| `~/.claude/settings.json:60` | rewired PreToolUse command |
| `~/.agents/skills/project-genome/scripts/genome` | guard-capable vendored build (2026.12.23-8) used as fallback |
