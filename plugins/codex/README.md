# genome-learning — Codex plugin

Codex lifecycle hooks that capture learning signals and stage them into
`genome learn-queue` — the human-gated proposal queue from project-genome
Contract C — for any repo that carries a `genome.toml`. Ported from
`New-dev0/hermes-codex-learning` (MIT, see `../NOTICE`); the Hermes inbox is
replaced by the genome learn-queue plus a local JSONL event log under
`~/.local/state/genome/codex-learning/`.

## What the hooks do

| event | script | behavior |
|---|---|---|
| SessionStart | `hooks/session_start.py` | logs the event; injects context naming `genome learn-queue submit` when a `genome.toml` ancestor and the `genome` binary both exist |
| UserPromptSubmit | `hooks/user_prompt_submit.py` | detects correction/preference markers; adds context suggesting `learn-queue submit` |
| PreToolUse | `hooks/pre_tool_use_policy.py` | **denies** commands that read sensitive credential material (`.env`, `auth.json`, `id_rsa`, cookies, keychain fragments); redacts secret patterns from everything it logs; warns on `~/.genome`/`genome.toml` writes |
| PostToolUse | `hooks/post_tool_use_review.py` | logs failure markers (traceback/error/permission denied/…) for the Stop summary |
| Stop | `hooks/stop_export_summary.py` | writes `runs/<session>.summary.json`; stages ONE learn-queue proposal (`kind=failure` or `lesson`, `applicability=conditional`) when markers were seen and a `genome.toml` ancestor exists |

Nothing is ever auto-applied: `learn-queue` proposals stay `pending` until
`genome learn-queue approve <id>`.

## Install

```bash
# plugin dir -> codex plugin marketplace/install flow, or symlink:
ln -sfn <repo>/plugins/codex ~/.codex/plugins/genome-learning
```

Then in the Codex TUI: `/hooks` → review the `genome-learning` entries →
trust them (see below).

## Coexistence with `codex-rsi@agentic-utility-plugins`

This plugin uses a **distinct plugin id** (`genome-learning`) and distinct
hook command strings, so it is additive with `codex-rsi`: no config key
collisions, `config.toml` is untouched — hooks live in this plugin's
`hooks/hooks.json`. Both plugins' hooks run; if both deny the same call the
strictest decision wins. To disable this plugin without touching rsi, remove
its marketplace entry — rsi is unaffected.

## `trusted_hash` re-trust — REQUIRED, manual

Codex pins a hash of each hook command string at trust time
(`trusted_hash` in the hooks store). Consequences:

1. **First install:** open `codex`, run `/hooks`, review the five
   `genome-learning` entries, and trust them. There is no headless bypass —
   `--dangerously-bypass-hook-trust` is deliberately not used.
2. **Any edit to a hook command string** (including this plugin's upgrades)
   invalidates its hash: hooks silently stop running until re-trusted.
   Plugin upgrades MUST bump `version` in `.codex-plugin/plugin.json` so
   Codex surfaces the change.
3. The hook scripts themselves (`hooks/*.py`) are invoked by path; editing
   their *contents* does not change the trusted command string and does not
   require re-trust — but treat script edits with the same care as command
   edits and re-verify behavior.

## Headless fallback

```bash
python3 run_codex_with_learning.py -- <codex exec args...>
# e.g. python3 run_codex_with_learning.py -- --full-auto "fix the tests"
```

Wraps `codex exec`, prints its output unchanged, and stages a learn-queue
proposal afterward when the transcript shows failure/learning markers and the
cwd has a `genome.toml` ancestor. Exits with codex's own return code; exits
127 when `codex` is not on PATH.

## Event log

`~/.local/state/genome/codex-learning/events/<session>.jsonl` and
`runs/<session>.summary.json` — redacted (`common.redact` strips
key/token/secret/password/cookie-looking fields and values), append-only,
never contains raw secrets.
