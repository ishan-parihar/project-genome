# genome-learning — harness support matrix

One bundle, eight harnesses. "Supported" means a native plugin/hook surface
exists and every piece in this repo targets it. "Degraded" means the harness
lacks an equivalent surface and the best available mechanism is shipped
instead — the gap is stated, not hidden.

| harness | mechanism | status | guard enforcement | learn capture |
|---|---|---|---|---|
| Claude Code | plugin (`claude-plugin/plugin.json` + `hooks/hooks.json`) | **SUPPORTED** | native — `permissionDecision: deny` on Write/Edit/MultiEdit via `genome guard --enforce --json`; exit 2 propagated | SessionStart wake digest; Stop → `learn-queue submit` |
| Codex | plugin (`.codex-plugin/plugin.json` + `hooks/hooks.json`, 5 events) | **SUPPORTED** (manual `/hooks` trust) | PreToolUse deny on sensitive-command reads; `trusted_hash` re-trust required after any hook-command edit | UserPromptSubmit markers; Stop → one staged proposal per session |
| OpenCode | plugin `index.ts` (dual V1 `server()` / V2 `setup(ctx)`) | **SUPPORTED** | **advisory only** — no PreToolUse sandbox; enforce with `GENOME_GUARD_ENFORCE=1` | `chat.message`/`session.hook("prompt")` + turn-end → `learn-queue submit` |
| jcode | bridge into `jcode-plugins/self-improve-plugin` | **DEGRADED→SUPPORTED** via `BRIDGE.md` + `dream-cap.patch` (separate repo edit) | none added (jcode has no PreToolUse) | CURATION parse → `learn-queue submit` when `genome.toml` upward; legacy `ledger.jsonl` kept for non-genome repos |
| omp | extension `omp/genome-learning.ts` → `~/.omp/agent/extensions/` | **DEGRADED** (extension API, no manifest) | none | `agent_end` digest → `learn-queue submit`; `before_agent_start` recall hint |
| pi | shared `omp/genome-learning.ts` → `~/.pi/agent/extensions/genome-learning/index.ts` | **DEGRADED** | none | same as omp |
| Cursor | `genome guard install --host cursor` snippet + session-end hook | **DEGRADED** — no PreToolUse hook surface | snippet staged for manual `hooks.json` wiring | session-end digest → `learn-queue submit` |
| Devin | session-end hook (herdr/orca-style config) | **DEGRADED** | none | session-end digest → `learn-queue submit` |
| agent-plugin | `agent-plugin/plugin.json` (agent-plugins.org 1.0.0) | **SUPPORTED** (spec-level manifest describing the above) | n/a — declarative | n/a |

## Install

```bash
# Claude Code — marketplace or direct plugin dir
claude plugin marketplace add <repo>/plugins/claude-code   # if published as marketplace
# or: ln -sfn <repo>/plugins/claude-code ~/.claude/plugins/genome-learning

# Codex — plugin dir under codex's plugin path, then /hooks -> trust
ln -sfn <repo>/plugins/codex ~/.codex/plugins/genome-learning
codex   # /hooks -> review genome-learning entries -> trust (trusted_hash!)

# OpenCode — directory plugin, auto-loaded
mkdir -p ~/.config/opencode/plugins/genome-learning
cp <repo>/plugins/opencode/index.ts ~/.config/opencode/plugins/genome-learning/index.ts

# jcode — apply inside the OTHER repo (never from this bundle)
cd ~/Documents/github/jcode-plugins/self-improve-plugin
patch -p1 < <repo>/plugins/jcode/dream-cap.patch
# + apply the self-improve.sh hunk specified in <repo>/plugins/jcode/BRIDGE.md

# omp
cp <repo>/plugins/omp/genome-learning.ts ~/.omp/agent/extensions/genome-learning.ts

# pi (same file as omp — the fork was comment-only, removed in WP-5)
mkdir -p ~/.pi/agent/extensions/genome-learning
cp <repo>/plugins/omp/genome-learning.ts ~/.pi/agent/extensions/genome-learning/index.ts

# Cursor (degraded)
genome guard install --host cursor            # prints the snippet; wire it into ~/.cursor/hooks.json manually
# session-end digest: add a stop hook running plugins/jcode/submit-lesson.sh --title ... --desc ... --body-stdin

# Devin (degraded)
# session-end hook only: same submit-lesson.sh invocation on session end.
```

## Rollback

```bash
# Claude Code
rm -f ~/.claude/plugins/genome-learning   # or: claude plugin uninstall genome-learning@genome

# Codex
rm -f ~/.codex/plugins/genome-learning    # hooks stop; trusted_hash entries age out harmlessly

# OpenCode
rm -rf ~/.config/opencode/plugins/genome-learning

# jcode
cd ~/Documents/github/jcode-plugins/self-improve-plugin
patch -R -p1 < <repo>/plugins/jcode/dream-cap.patch   # dream-cap only; revert the BRIDGE.md hunk by hand

# omp / pi
rm -f ~/.omp/agent/extensions/genome-learning.ts
rm -rf ~/.pi/agent/extensions/genome-learning

# Cursor / Devin
# remove the wired hook entries; `genome guard install --host cursor` output is additive-only
```

Nothing in this bundle edits harness configs in place — every install is a
new file under the harness's own plugin/extension directory, so rollback is
always a delete. `genome.toml`-less repos are untouched: every learn path
no-ops without a `genome.toml` ancestor.
