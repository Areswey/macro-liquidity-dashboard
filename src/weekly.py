from __future__ import annotations

from datetime import date, timedelta


def to_weekly_eop(points: list[tuple[str, float]]) -> list[tuple[str, float]]:
    if not points:
        return []
    pts = [(date.fromisoformat(d), float(v)) for (d, v) in points]
    pts.sort(key=lambda x: x[0])

    buckets: dict[date, tuple[date, float]] = {}
    for d, v in pts:
        week_start = d - timedelta(days=d.weekday())
        prev = buckets.get(week_start)
        if prev is None or d > prev[0]:
            buckets[week_start] = (d, v)

    out = [
        (last_d.isoformat(), float(v))
        for (_ws, (last_d, v)) in sorted(buckets.items(), key=lambda x: x[0])
    ]
    return out
