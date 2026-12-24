# genome-learning — OpenCode plugin

Single-file plugin for OpenCode's plugin directory
(`~/.config/opencode/plugins/genome-learning/index.ts`, or project-local
`.opencode/plugins/`). It stages session digests into `genome learn-queue`
and can enforce `genome guard` decisions on tool calls.

## Install

```bash
mkdir -p ~/.config/opencode/plugins/genome-learning
cp index.ts ~/.config/opencode/plugins/genome-learning/index.ts
# opencode loads directory plugins automatically; restart the session.
```

## API shape — V1 and V2

The file default-exports `{ id, setup, server }` so it loads on both plugin
generations:

- **V1 (opencode 1.x):** `server()` returns the hook map. Tool hooks receive
  `(input, output)`; the **mutated args are read from `output.args`, never
  `input.args`** — this is the Contract D.4 mandate. `input` only carries
  `{sessionID, messageID, tool, callID}`.
- **V2 (opencode ≥ 2.x):** `setup(ctx)` registers `ctx.tool.hook(
  "execute.before"/"execute.after")`, `ctx.session.hook("prompt")`, and
  `ctx.event.subscribe(...)`. V2's execute events carry the call on
  `event.input` and there is no `output.args` mutation channel — the
  equivalent mutable surface is `event.result` on `execute.after`.

The installed opencode on this machine is **v2.6.x**; the V2 path is the one
that runs here. Both paths are exercised by the same helpers
(`guardCheck`, `learnSubmit`, `digest`) so behavior stays identical.

## Guard is advisory by default — read this

OpenCode has **no PreToolUse sandbox equivalent**. `genome guard` is invoked
as `genome guard --enforce --json` on each tool call, but its DENY/SEAL
decision is only enforced when the operator sets:

```bash
export GENOME_GUARD_ENFORCE=1   # in the opencode server environment
```

With the variable unset the decision is computed and discarded (fail-open);
with it set a hard block throws inside the tool hook, which fails the tool
call — a softer guarantee than Claude Code's `permissionDecision: deny`
because it cannot distinguish "policy deny" from "hook crash" to the model.
A missing or crashed `genome` binary always fails open.

## Learn capture

- V1: `chat.message` records the user text; `event` on `session.idle` /
  `session.end` submits one `learn-queue` proposal per session.
- V2: `session.hook("prompt")` records the user text;
  `session.execution.succeeded` (the event that actually fires under
  `opencode run`, per the memory-wire v2 port's live measurement) submits
  the proposal.

Submissions only succeed inside a repo carrying `genome.toml` (the
learn-queue staging dir is per-repo); elsewhere the call is a silent no-op.
Proposals are `kind=lesson`, `applicability=conditional`, and stay `pending`
until `genome learn-queue approve`.
