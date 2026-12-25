# genome-learning — Claude Code plugin

Session learning hooks + the `genome guard` PreToolUse adapter for Claude Code.

## Enable exactly ONE guard surface

The plugin's `hooks.json` PreToolUse entry and `genome guard install --host
claude-code --apply` (which merges into `~/.claude/settings.json`) install the
**same** guard. Enable only one of them — with both active every guarded tool
call runs the guard twice. If `~/.claude/settings.json` already carries the
`genome-hook` entry, do not also enable this plugin's guard; if you install the
plugin, remove the settings.json entry (`genome guard install` converges to one
entry either way, but the plugin copy is a second, independent firing).
