# Tier 4 — what an agent harness sees when the tree is mid-edit

**Measured 2026-11-22** by `mid_edit_probe.sh` (kept beside this note).

The context-pack round's lens L4 asked this and the pack answered **"not in evidence"**:
the unification was verified at rest, never under mutation. This closes it.

## The measurement

One uncommitted line appended to `scripts/genome` in the single real tree, then read from
each consumer:

| consumer | before | after |
|---|---|---|
| `<dev>/scripts/genome` | clean | **SEES EDIT** |
| `~/.agents/skills/project-genome/scripts/genome` | clean | **SEES EDIT** |
| `~/.local/bin/genome` | clean | **SEES EDIT** |

All three are the same inode (`614855589`), so they do not merely agree — they are the
same bytes. The unification does what it claims: a consumer cannot be at a different
version from another consumer.

## What it costs

**The CLI broke mid-edit.** `genome --version` during the probe:

```
  File "/home/ishanp/.local/bin/genome", line 9844
```

A half-written file is visible to every consumer at once, including `PATH`'s `genome`.
There is no window where one harness sees the old bytes and another the new: they all see
the torn file. Whether that is worse than seven independent copies is a judgement, and the
honest answer is: **it changes the failure from "one consumer is stale" to "every consumer
is broken for as long as the write takes".** A write that takes 200 ms breaks 200 ms of
every agent on the machine, instead of one agent's copy.

## What bounds it

- `scripts/build.py` writes `scripts/genome` in one `write_text` call, so the torn window
  is the duration of that write, not of an edit session. The window is small but not zero.
- `[core] gate` runs `build.py --check`, so a tree whose `src/` and `scripts/genome`
  disagree is caught at every `close` — the divergence this probe simulated is not one the
  repo can ship.
- The failure mode is *loud*: a Python traceback, not a silently different version.

## What does not happen

The scenario L4 hypothesised — "one harness reads edited bytes while another reads
stale ones" — does not occur. There is exactly one file. The scenario that does occur is
a brief, loud, machine-wide break during a build, which is the direct cost of removing
seven-way divergence and is the trade this round made deliberately.

## Recommendation

Leave it. The alternative (the reviewer's separate-clean-worktree proposal) reintroduces
the divergence this round exists to end, and the failure it would prevent — a half-written
CLI — is bounded by `build.py --check` and by the shortness of the write. Record the
trade here so the next reader knows the unification was not free.
## Tier 5 — can a genome-curator run name its target?

**No, and the reason is a runtime limit rather than a missing feature.**

The plan asked for a decision: a config key, a router-row field, or an argument. All three
need the same thing — a way to tell the child which directory to work in — and that thing
does not exist in the activation path this plugin uses.

- `lib/genome-tools.js`'s `cwdOf` already honours a `runCtx.cwd`
  (`runCtx?.cwd ?? runCtx?.agent?.session?.header?.cwd`), so the TOOL is ready.
- The child is created by `ctx.subagents.startActivation(...)` with a `request` carrying
  `prompt`, `parent`, `agentPreset`, `maxDepth` and optional `agentOptions`.
- The runtime package that defines it — `@deepseek-ai/dsh-subagent`, the layer that owns
  `startActivation` — **contains no occurrence of `cwd` at all** (measured:
  `grep -c cwd` over its `lib/types/index.js` → `0`). The activation request has no
  working-directory field.

So the child inherits the Host session's cwd and nothing can override it. Adding a config
key would be a key that silently does nothing — the exact failure this repo has spent two
days removing. The change belongs upstream, in `dsh-subagent`, and until it lands the
honest statement is: **a genome-curator run curates the repository the host session sits
in, and cannot be aimed.**

That also explains finding 4.2 of the previous plan, which recorded "all 14 sessions
inherited cwd from the host" as an observation. It was not a missing feature in this
plugin; it was the runtime's only behaviour.
