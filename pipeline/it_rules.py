"""Rules shared by the Italian pipeline steps and the evaluations, so that every
step reads "short", "rationed" and "withdrawn for good" the same way.
"""
import bisect
import re

# Two snapshots further apart than this never count as consecutive: an episode
# is not stretched across a hole in the archive (e.g. Jan-Aug 2026).
MAX_GAP = 35

# Reasons that mean some stock still reaches pharmacies: rationed supply
# ("contingentamento"), intermittent supply ("forniture discontinue") and
# reduced availability ("ridotta disponibilita'"). A blackout in which no pack
# has one of these reasons is in the strict tier ("none even rationed").
SOFT_RE = re.compile(r"contingentat|discontinu|ridotta disp", re.I)

# Withdrawn for good: "cessata commercializzazione definitiva", "permanente".
PERM_RE = re.compile(r"definitiv|permanent", re.I)


def started(row):
    """A row counts as short on its snapshot only if the shortage has started.
    AIFA also lists shortages announced for a later date (start after the
    snapshot); those packs are still on the shelf. A blank start counts as started."""
    return not row["start"] or row["start"] <= row["snapshot"]


def list_for(list_dates, snapshot):
    """The equivalence list in force on a snapshot: the latest one dated on or
    before it. Older snapshots use the first list and are flagged (approx=True)."""
    i = bisect.bisect_right(list_dates, snapshot) - 1
    return (list_dates[0], True) if i < 0 else (list_dates[i], False)
