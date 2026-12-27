# ---------------------------------------------------------------- tables

class Guarded:
    """flock-guarded read-modify-write: claims and appends race exactly when
    two agents act at once; the lock makes collisions impossible, not unlikely."""

    def __init__(self, path: Path):
        self.lock = path.with_name(path.name + ".genome-lock")  # never `*.lock`: Cargo.lock, uv.lock are real files

    def __enter__(self):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        if fcntl is None:  # no flock: create the lock file exclusively, retry for up to 30 s
            for _ in range(300):
                try:
                    self.fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_RDWR)
                    return self
                except FileExistsError:
                    time.sleep(0.1)
            die(f"could not take {self.lock} (a stale lock? delete it if no genome command is running)")
        self.fd = open(self.lock, "a+")
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if fcntl is None:
            os.close(self.fd)
            self.lock.unlink(missing_ok=True)
            return False
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        self.fd.close()
        return False


def cells(line: str) -> list[str]:
    """Split a table row on unescaped pipes; `\\|` inside a cell (code, regexes) stays in the cell."""
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def is_sep(line: str) -> bool:
    return line.lstrip().startswith("|") and set(line.strip()) <= set("|-: ")


def tables(path: Path) -> list[tuple[list[str], list[list[str]]]]:
    """(header cells, data rows) per markdown table in a file."""
    lines = read(path).splitlines()
    out: list[tuple[list[str], list[list[str]]]] = []
    for i, ln in enumerate(lines):
        if not ln.lstrip().startswith("|") or is_sep(ln):
            continue
        if i + 1 < len(lines) and is_sep(lines[i + 1]):
            out.append((cells(ln), []))  # header
        elif out and i and lines[i - 1].lstrip().startswith("|"):
            out[-1][1].append(cells(ln))
        else:
            out.append(([], [cells(ln)]))  # headerless fragment
    return out


def rows(path: Path) -> list[list[str]]:
    """Data rows of every markdown table in a file (header and separator skipped)."""
    return [r for _, rs in tables(path) for r in rs]


def register_table(path: Path, *needles: str) -> tuple[list[str], list[list[str]]] | None:
    """The one table in `path` whose header names all `needles`; (header, rows), or None.

    WHY THIS EXISTS (T88, addendum 7, 2026-11-23). `rows()` returns "every markdown table in a
    file", which was fine when a register file held one table. `docs/kb/ASKS.md` now holds two:
    the question register (six columns) and a round-16 triage table (three). `genome q` used
    `rows()`, so it printed the triage rows as questions and, worse, `genome q rule Q13`
    SUCCEEDED - Q13 exists only in the triage table, so a ruling rewrote a 3-column triage row
    into a 6-column question row, silently corrupting the table. Measured before the fix, and
    mutation-tested after: the probe rule reproduced the corruption and restoring the file
    cleared it.

    Why a HEADER test rather than "the first table". A first-table parser is correct today and
    wrong the next time a table is prepended - and the failure would be silent in exactly the
    way the one being fixed was. A column-count check catches it in every order, because it is
    a fact about the row rather than about the file's layout.
    """
    for head, rs in tables(path):
        if head and all(any(n in c.lower() for c in head) for n in needles):
            return head, rs
    return None


def ragged_rows(path: Path) -> list[str]:
    """Rows whose cell count differs from their own table's header - a defect, not a parse gap.

    A register file is a machine-readable surface: `next_id`, `find_row` and `replace_row` all
    assume column positions, so a row with the wrong count is silently mis-parsed. `cells()`
    cannot detect this, because it returns however many cells the line happens to hold. This
    check is what would have refused the ASKS.md triage rows the moment they were pasted, and
    it is the reason the fix here is a guard rather than only a narrower reader.
    """
    out = []
    for head, rs in tables(path):
        if not head:
            continue
        for n, r in enumerate(rs, 2):
            if len(r) != len(head):
                out.append(f"{path.name}:{n} has {len(r)} cells, its table header has {len(head)}")
    return out


def find_row(path: Path, rid: str) -> list[str] | None:
    return next((r for r in rows(path) if r and r[0] == rid), None)


def fmt_row(row: list[str]) -> str:
    """One table line: pipes escaped and newlines folded, so a cell can never split the row."""
    return "| " + " | ".join(re.sub(r"(?<!\\)\|", r"\|", " ".join(str(c).split("\n"))) for c in row) + " |"


def replace_row(path: Path, rid: str, new: list[str]) -> bool:
    """LOSSY: reformats the WHOLE row through fmt_row — cells the caller did not
    touch are rewritten (whitespace normalised, escaping re-applied). For register
    writes prefer replace_row_cells, which splices only the named cells (L10)."""
    lines = read(path).splitlines()
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("|") and not is_sep(ln) and cells(ln)[0] == rid:
            lines[i] = fmt_row(new)
            atomic_write(path, "\n".join(lines) + "\n")
            return True
    return False


def replace_row_cells(path: Path, rid: str, changes: dict[int, str]) -> bool:
    """Change ONLY the named cells, splicing the raw line so every other byte survives.

    This is the lossless path (pioneer-qf fork port, kernel wave-2 2026-12-23; L10).
    A register row is law; a write that silently deletes text from a cell the caller
    did not touch is the worst defect in the set, and reformatting the whole row to
    change one cell is how it happens.
    """
    lines = read(path).splitlines()
    for i, ln in enumerate(lines):
        if not (ln.lstrip().startswith("|") and not is_sep(ln)):
            continue
        # Split on UNESCAPED pipes only — a `\|` inside a cell (e.g. a question
        # written as "a | b") is content, and a naive split("|") shifts every
        # later index so the ruling lands in the wrong segment (redteam2 R3).
        parts = re.split(r"(?<!\\)\|", ln)
        if len(parts) < 3 or parts[1].strip() != rid:
            continue
        for idx, val in changes.items():
            k = idx + 1                      # parts[0] is the text before the first pipe
            if k >= len(parts) - 1:
                die(f"cell {idx} is outside row {rid} ({len(parts) - 2} cells)")
            # The WRITTEN cell gets fmt_row's per-cell normalisation — pipes escaped,
            # newlines folded — or a ruling like "yes\nno | maybe" splits the row it
            # is written into (redteam2 R3). Untouched cells keep every byte.
            parts[k] = " " + re.sub(r"(?<!\\)\|", r"\|", " ".join(str(val).split("\n"))) + " "
        lines[i] = "|".join(parts)
        atomic_write(path, "\n".join(lines) + "\n")
        return True
    return False


def next_id(path: Path, prefix: str) -> str:
    nums = [int(m.group(1)) for r in rows(path) if r and (m := re.fullmatch(re.escape(prefix) + r"(\d+)", r[0]))]
    return f"{prefix}{max(nums, default=0) + 1}"


def append_row(path: Path, row: list[list[str]] | list[str], header: str) -> None:
    """Add a row to the table whose header matches `header` (T88, 2026-11-23).

    WHY THIS CHANGED. It used to insert after the file's LAST table line, which is correct only
    while a file holds one table. `docs/kb/ASKS.md` gained a second one - the round-16 triage
    table - and from then on `genome q add` appended each new question to the END OF THE TRIAGE
    TABLE, which is exactly how Q13, Q14 and Q15 came to sit there with 6 and 9 cells against a
    3-column header. That is the cause of the T88 defect, one function away from where its
    symptom showed up: the reader was blamed for rows the writer put in the wrong place.

    A row is now appended to the table it belongs to, found by header. When no table matches, it
    falls back to the old behaviour (a new table, or the last line) so a fresh file still works.
    """
    one = [row] if row and isinstance(row[0], str) else row
    lines = read(path).splitlines() if path.exists() else header.splitlines()
    # The needle is the TEMPLATE's own first table header when the file does not exist yet (a
    # fresh file has no table to match against), else the caller's `header` argument. Callers
    # pass either a header line (`ASKS_TPL`) or a marker word (`"date"` for archive INDEX).
    # Matching on the template's header row is what lets the same call work in both cases.
    needle = next((ln.strip() for ln in header.splitlines() if ln.lstrip().startswith("|")), header)
    want = [w for w in (c.strip().lower() for c in needle.strip("|").split("|")) if w]
    target = None
    if want:  # a blank header names no table: keep the legacy last-line placement
        for i, ln in enumerate(lines):
            if not ln.lstrip().startswith("|") or is_sep(ln):
                continue
            if i + 1 >= len(lines) or not is_sep(lines[i + 1]):
                continue  # not a header
            got = [c.strip().lower() for c in cells(ln)]
            if all(w in got for w in want):
                target = i + 1
    if target is None:
        last = max((i for i, ln in enumerate(lines) if ln.lstrip().startswith("|")), default=None)
        target = last if last is not None else len(lines) - 1
    else:
        # Advance past the separator and every row already in that table.
        while target + 1 < len(lines) and lines[target + 1].lstrip().startswith("|"):
            target += 1
    for r in one:
        target += 1
        lines.insert(target, fmt_row(r))
    atomic_write(path, "\n".join(lines) + "\n")


class Register:
    """A register table: a whole file (`path`), or the first table under a heading (`path#heading`), so a repo's
    existing register (an assumption table inside a protocol doc) stays where it is and keeps its own columns.
    Columns are found by header name: the first is the id; `status`, `text`, `evidence` and `reopen` by keyword."""
    COLS = {"status": ("status",), "text": ("hypothes", "assumption", "claim", "question"),
            "evidence": ("verdict", "evidence"), "reopen": ("reopen", "re-open")}

    def __init__(self, cfg: "Cfg", role: str):
        self.path = cfg.path(role)
        self.heading = cfg.paths[role].partition("#")[2]
        self.load()

    def load(self) -> None:
        self.lines = read(self.path).splitlines() if self.path.exists() else []
        lo, hi = 0, len(self.lines)
        if self.heading:
            hs = headings(self.lines)
            hit = next(((k, lv) for k, lv in hs if self.heading.lower() in self.lines[k].lower()), None)
            if hit is None:
                die(f"{self.path.name}: no heading containing `{self.heading}` for the register")
            lo = hit[0]
            hi = heading_end(hs, lo, hit[1], len(self.lines))
        self.header, self.at = [], []  # header cells; line numbers of the data rows
        for i in range(lo, hi):
            ln = self.lines[i]
            if not ln.lstrip().startswith("|"):
                if self.header and (self.at or i > self.hdr + 1):
                    break  # the first table under the heading ends here
                continue
            if is_sep(ln):
                continue
            if not self.header and i + 1 < hi and is_sep(self.lines[i + 1]):
                self.header, self.hdr = cells(ln), i
            elif self.header:
                self.at.append(i)

    @property
    def rows(self) -> list[list[str]]:
        return [cells(self.lines[i]) for i in self.at]

    def col(self, name: str) -> int | None:
        if name == "id":
            return 0
        return next((k for k, h in enumerate(self.header) if any(w in h.lower() for w in self.COLS[name])), None)

    def get(self, row: list[str], name: str) -> str:
        k = self.col(name)
        return row[k] if k is not None and k < len(row) else ""

    def find(self, rid: str) -> tuple[int, list[str]] | None:
        return next(((i, cells(self.lines[i])) for i in self.at if cells(self.lines[i])[0] == rid), None)

    def write(self, i: int | None, row: list[str]) -> None:
        """Replace line i, or (i None) insert after the register's last row."""
        row = row + ["—"] * (len(self.header) - len(row))
        if i is None:
            self.lines.insert((self.at[-1] if self.at else self.hdr + 1) + 1, fmt_row(row))
        else:
            self.lines[i] = fmt_row(row)
        atomic_write(self.path, "\n".join(self.lines) + "\n")
        self.load()

    def next_id(self, prefix: str) -> str:
        nums = [int(m.group(1)) for r in self.rows if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", r[0]))]
        return f"{prefix}{max(nums, default=0) + 1}"


def claim_holder(cell: str) -> str | None:
    """Who holds the claim noted in a notes cell, or None."""
    # The id charset must be the one `agent_identity` can produce: a checkout
    # DISAMBIGUATED agent id carries an `@<checkout>` suffix, and the old
    # charset stopped at the `@`, so the holder of a claim was read as the
    # bare agent name while the identity was the suffixed one. Every
    # checkout-disambiguated agent (every worktree agent in this fleet) could
    # therefore CLAIM an item and never finish it -- `genome done` refused its
    # own claim as somebody else's (2026-11-12, iter-2198).
    m = re.search(r"claimed-by `?([A-Za-z0-9_.@-]+)", cell)
    return m.group(1) if m else None


def claim_age_min(cell: str) -> float | None:
    """Minutes since the claim in `cell` was taken, or None when it names no timestamp.

    A crashed agent's claim is indistinguishable from a working agent's until the age is
    known, so the age is read from the SAME `claim_text` stamp that records the holder.
    """
    m = re.search(r"since (\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(:\d{2})?)", cell)
    if not m:
        return None
    stamp_txt = f"{m.group(1)} {m.group(2)}"
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return (dt.datetime.now() - dt.datetime.strptime(stamp_txt, fmt)).total_seconds() / 60.0
        except ValueError:
            continue
    return None


def claim_text(agent: str) -> str:
    return f"claimed-by `{agent}` since {now()}"


def register_rows(cfg: Cfg) -> list[list[str]] | None:
    """Data rows of the register: the whole file, or only the table under `path#heading`. None: the heading is missing."""
    if "#" not in cfg.paths["register"]:
        return rows(cfg.path("register"))
    try:
        return Register(cfg, "register").rows
    except SystemExit:
        return None


def register_find(cfg: Cfg, rid: str) -> list[str] | None:
    if "#" not in cfg.paths["register"]:
        return find_row(cfg.path("register"), rid)
    hit = Register(cfg, "register").find(rid)
    return hit[1] if hit else None


def register_replace(cfg: Cfg, rid: str, row: list[str]) -> None:
    if "#" not in cfg.paths["register"]:
        replace_row(cfg.path("register"), rid, row)
        return
    reg = Register(cfg, "register")
    reg.write(reg.find(rid)[0], row)


def status_word(cell: str) -> str:
    """`rejected (ruling 12)` → `rejected`: a register may qualify a status in prose after its first word."""
    m = re.match(r"[a-z-]+", cell.strip().lower())
    return m.group(0) if m else ""


def evidence_refs(cfg: "Cfg", cell: str) -> tuple[list[str], list[str]]:
    """(resolving, missing) evidence in a verdict cell: backticked repo paths, and `worklog NNNN` citations
    (numbered worklogs carry the readings). Backticked commands or symbols are neither."""
    ok, bad = [], []
    for t in re.findall(r"`([^`\s]+)`", cell):
        if "/" in t or re.search(r"\.(json|jsonl|md|csv|parquet|txt|py|log)$", t):
            p = t.split("#")[0].split("::")[0]
            hit = (cfg.root / p).exists() or ("/" not in p and cfg.has("evidence")
                                                and next(cfg.path("evidence").rglob(p), None) is not None)
            (ok if hit else bad).append(t)
    if cfg.form("worklog")[0] == "file" and cfg.path("worklog").is_dir():
        for n in re.findall(r"worklogs? (\d{3,5}[a-z]?)", cell):
            (ok if next(cfg.path("worklog").glob(f"{n}-*"), None) else bad).append(f"worklog {n}")
    return ok, bad


