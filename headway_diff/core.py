"""Deterministic metrics. All times refer to a single service day."""

import re
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable
from itertools import pairwise


def seconds(value: str) -> int:
    """Parse service time without wrapping midnight."""
    if not re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]:[0-5][0-9]", value):
        raise ValueError(f"expected H:MM:SS or HH:MM:SS, got {value!r}")
    h, m, s = map(int, value.split(":"))
    return h * 3600 + m * 60 + s


def clock(t: int) -> str:
    return f"{t // 3600:02}:{t // 60 % 60:02}:{t % 60:02}"


def _summary(times: list[int]) -> dict:
    gaps = [b - a for a, b in pairwise(times)]
    span = sum(gaps)
    return {
        "count": len(times),
        "first": clock(times[0]) if times else None,
        "last": clock(times[-1]) if times else None,
        "max_gap_s": max(gaps, default=None),
        "mean_wait_s": round(sum(g * g for g in gaps) / (2 * span), 2) if span else None,
        "departures": [clock(t) for t in times],
    }


def _long_gaps(old: list[int], new: list[int], limit: int) -> list[dict]:
    records = []
    for a, b in pairwise(new):
        if b - a <= limit:
            continue
        # Interior counts exclude both endpoints, even when times repeat.
        lo, hi = bisect_right(old, a), bisect_left(old, b)
        overlap = old[max(0, lo - 1):hi + 1]
        previous = max((y - x for x, y in pairwise(overlap) if y > x), default=None)
        records.append({
            "start": clock(a),
            "end": clock(b),
            "duration_s": b - a,
            "prior_max_s": previous,
            "prior_inside": hi - lo,
            "worsened": hi > lo and previous is not None and b - a > previous,
        })
    return records


def compare(before: Iterable[int], after: Iterable[int], limit_s: int = 900) -> dict:
    """Compare seconds since service-day start. Preserve duplicate departures."""
    if type(limit_s) is not int or limit_s <= 0:
        raise ValueError("the gap limit must be a positive integer in seconds")
    old, new = list(before), list(after)
    if any(type(t) is not int or not 0 <= t < 360000 for t in old + new):
        raise ValueError("departures must be integer seconds in [0, 360000)")
    old.sort()
    new.sort()
    if not old and not new:
        raise ValueError("no departures on either side, check the date and filters")

    base, plan = Counter(old), Counter(new)
    gaps = _long_gaps(old, new, limit_s)
    duplicates = [clock(t) for t in plan if plan[t] > max(1, base[t])]
    flags = []
    if not new:
        flags.append("service_removed")
    elif old:
        if new[0] > old[0]:
            flags.append("later_start")
        if new[-1] < old[-1]:
            flags.append("earlier_end")
        if len(new) < len(old):
            flags.append("fewer_departures")
        if any(g["worsened"] for g in gaps):
            flags.append("longer_gap")
    if duplicates:
        flags.append("new_coincidences")

    return {
        "schema_version": 1,
        "limit_s": limit_s,
        "before": _summary(old),
        "after": _summary(new),
        "removed": [clock(t) for t in (base - plan).elements()],
        "added": [clock(t) for t in (plan - base).elements()],
        "new_coincidences": duplicates,
        "long_gaps": gaps,
        "flags": flags,
    }
