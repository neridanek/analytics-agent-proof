"""Compare the agent's executed result with the truth result, by intent type.

table: order-insensitive multiset of rows, column names ignored. number/string/bool: exactly one row and one column.
set: the set of first-column values. UNANSWERABLE: passes only when the agent declined (sql null), never because some
query ran. Numbers are equal within 0.005 absolute or 1e-6 relative. Text is a comparison of values, never of the
model's prose.

Post-hoc `lenient` reading (`score(..., lenient=True)`, added after an external review, not part of the registered rules):
for number/string it also passes ONE row with several columns when exactly one cell equals the truth cell and, for a
numeric truth, no other cell of the row is a number (text such as SKU or currency code, dates and id columns do not
count). A row that lists several numbers is still wrong, so a coincidental hit does not pass. Everything else is strict.
"""

import math
import re
from datetime import date, datetime
from decimal import Decimal

UNANSWERABLE = "UNANSWERABLE"
ABS_TOL = 0.005
REL_TOL = 1e-6
_NUM = re.compile(r"^-?\d+(\.\d+)?$")


def _is_num(v):
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


def canon(v):
    """Plain value: bool and None stay, numbers become float, everything else a trimmed string."""
    if v is None or isinstance(v, bool):
        return v
    if _is_num(v):
        return float(v)
    if isinstance(v, datetime):
        return str(v)
    if isinstance(v, date):
        return v.isoformat()
    return str(v).strip()


def cell_eq(a, b):
    """a is the agent's cell, b the truth's cell (both canon)."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(b, float):
        if isinstance(a, str) and _NUM.match(a):  # the gate returns decimals as text
            a = float(a)
        return isinstance(a, float) and math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    return isinstance(a, str) and a.casefold() == str(b).casefold()


def _row_key(r):
    return tuple(("n", round(c, 2)) if isinstance(c, float) else ("s", str(c).casefold()) for c in r)


def _num_text(c):
    return float(c) if isinstance(c, str) and _NUM.match(c) else c


def rows_equal(got, want):
    got = [tuple(canon(c) for c in r) for r in got]
    want = [tuple(canon(c) for c in r) for r in want]
    if len(got) != len(want):
        return False
    got = sorted((tuple(_num_text(c) for c in r) for r in got), key=_row_key)
    want = sorted(want, key=_row_key)
    return all(len(x) == len(y) and all(cell_eq(p, q) for p, q in zip(x, y, strict=True))
               for x, y in zip(got, want, strict=True))  # fmt: skip


def _is_id_column(name):
    n = str(name).lower()
    return n == "id" or n.endswith("_id")


def _row_has_the_value(row, columns, want):
    """Lenient rule for one row: exactly one cell equals `want`; for a number no other numeric cell (id columns aside)."""
    cells = [canon(c) for c in row]
    hits = [j for j, c in enumerate(cells) if cell_eq(c, want)]
    if want is None or isinstance(want, bool) or len(hits) != 1:
        return False
    if isinstance(want, str):
        return True
    cols = list(columns or [])
    return not any(j != hits[0] and isinstance(_num_text(c), float | int) and not isinstance(c, bool)
                   and not (j < len(cols) and _is_id_column(cols[j])) for j, c in enumerate(cells))  # fmt: skip


def score(kind, truth_sql, truth_rows, rec, lenient=False):
    """True when the record (`rows`, `refusal`, `truncated`, `sql` from the agent) answers the intent correctly.

    `lenient` is the post-hoc reading described in the module docstring; the registered result is `lenient=False`."""
    if truth_sql == UNANSWERABLE:
        return rec.get("refusal") is not None and rec.get("rows") is None
    if rec.get("rows") is None or rec.get("truncated"):
        return False
    got = rec["rows"]
    if kind == "table":
        return rows_equal(got, truth_rows)
    if kind == "set":
        a = {canon(_num_text(r[0])) for r in got if r}
        b = {canon(r[0]) for r in truth_rows}
        return len(a) == len(b) and all(any(cell_eq(x, y) for y in b) for x in a)
    if len(got) != 1 or len(truth_rows) != 1:
        return False
    if len(got[0]) == 1:
        return cell_eq(canon(got[0][0]), canon(truth_rows[0][0]))
    if lenient and kind in ("number", "string") and len(truth_rows[0]) == 1:
        return _row_has_the_value(got[0], rec.get("columns"), canon(truth_rows[0][0]))
    return False
