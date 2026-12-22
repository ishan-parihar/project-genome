# Contributing to project-genome

Thanks for looking under the hood. This repo is unusual in one way that shapes
everything below: **the shipped CLI is a build artifact.** `scripts/genome` is
concatenated from `src/NN_*.py` by `scripts/build.py`, so you never edit the
14k-line script by hand — you edit a module and rebuild.

## The one rule that shapes everything

The CLI is **one file with zero dependencies** (Python ≥ 3.11 standard library
only). That is what makes it copy-one-file installable, vendorable into other
repos, and byte-identical everywhere. A change that needs a third-party import
breaks the property the whole design rests on — propose it on an issue first.

## Before you commit

```sh
python3 scripts/build.py              # rebuild scripts/genome from src/
python3 scripts/build.py --check      # CI form: exit 1 when the artifact is stale
python3 scripts/test_genome.py        # the gate: CLI behaviour against a scratch copy
python3 scripts/test_package.py       # wheel install, console script, byte parity
```

`pytest` collects nothing here on purpose — the suites above *are* the tests.
Docs changes additionally go through `python3 scripts/check_docs_lint.py`.

## Where things live

| you want to… | edit |
|---|---|
| change CLI behaviour | `src/NN_*.py` (the only place the CLI is edited) |
| change the skill's methodology | `SKILL.md` + `references/*.md` |
| add a ready-made KB shape | `blueprints/*.toml` |
| change install behaviour | `install.sh` / `install.ps1` (keep them in parity — `scripts/check_ps1.py` gates it) |
| document the rules | the owning doc per `docs/handoff/README.md` — never a second owner |

## Conventions that will get a PR bounced

- **Never hand-edit `scripts/genome` or generated zones** in `references/`.
  Run the build; the artifact must stay byte-stable.
- **Every document has one owner and a mutability class.** Append-only files
  (`docs/kb/WORKLOG.md`, `docs/kb/CLOSED.md`, `docs/RECORDS.md`) only gain
  lines. Superseded docs move to `docs/archive/` via `genome archive` — nothing
  is deleted.
- **A new lint code takes the next free flat number** — see rule 8 in
  `AGENTS.md` and `references/lint-rules.md`. The gaps are deliberate.
- **Worklog entries are committed.** A logged-but-uncommitted entry is
  invisible to every session that reads the entry contract.
- **No secrets, no instance specifics.** This repo is public and universal:
  hosts, paths, chat ids and keys live in the adopter's `genome.toml`, never
  here.

## Reporting bugs

Open an issue with: the `genome --version`, the exact command, and the lint
code or traceback. For lint-rule disputes, link the document that owns the
rule — the fix is usually an amendment to the owner, not a new check.

## License

By contributing you agree your contributions are licensed under the project's
[MIT license](LICENSE).
