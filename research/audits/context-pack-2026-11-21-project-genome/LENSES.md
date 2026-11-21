# G-LENSES — the instruments this round must satisfy

Each lens is a required output shape. A reply that does not answer one has not answered
the round; a lens answered "not in evidence" has been answered correctly.

## L1 — The inode test

State whether the unification achieves its stated goal, and name the evidence you used.

- **Sound** only if you can point at a line in `E-MEASURED` and the line in
  `measure_round.py` that would produce it, and they agree.
- **Unsound** if the figure is wrong, or if the mechanism does not actually prevent the
  divergence it claims to prevent.
- **Not in evidence** if the pack lacks what you would need — and then say what is missing.

The claim is one inode across seven paths. The script reports `1`.

## L2 — The exemption test

`WATCHED_KINDS` is the list of kinds whose working tree the registry watches. `KINDS` is
every kind. The difference is the set of rows that are exempt.

Name every exempt kind and say, for each, whether a row of that kind can hold uncommitted
work. If the answer is "no, because of X" then X is the thing that must stay true — say
whether the pack shows X holding.

## L3 — The refusal-ordering test

A guard that fires after the write reports a refusal the tree has already ignored. Find
every guard in the pack that has this shape, not only the one that was fixed.

`F3` quotes `scripts/build.py`. `F4` quotes `install.sh`. Both are guards about writes.
Read them for ordering, not for intent.

## L4 — The mutation test

The unification was verified at rest. The pack contains no measurement of the tree under
edit.

Describe one mutation of the real directory that would make the unified setup misbehave,
and say what an agent harness would see. Do not propose a fix unless the mutation is real;
"it would break" is not an answer, "it would break in this specific way, and here is the
line that lets it" is.

## L5 — The blind-spot test

One class of problem the design makes harder to notice than before. Not a defect in the
implementation — a structural consequence.

If your answer is that there is none, say so and name the property of the design that
rules the class out. That is a stronger answer than a manufactured finding.