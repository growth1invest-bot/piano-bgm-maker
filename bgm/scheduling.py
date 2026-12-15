"""Shared publication windows and profile allocation for the dedicated channel."""

from datetime import datetime, timedelta

LIMITS = ((7, 5), (30, 20))
TARGETS = {"jazz": 12, "original-classical": 8}


def dated_records(records):
    return [(datetime.fromisoformat(row["publish_at"]), row) for row in records
            if row.get("publish_at") and row.get("stage") not in {"paused", "abandoned", "quality_rejected", "rights_held"}]


def fits(candidate, records):
    times = [when for when, _ in dated_records(records)]
    for days, limit in LIMITS:
        window = timedelta(days=days)
        # Check both the candidate's trailing window and future windows it would enter.
        for end in [candidate, *(time for time in times if candidate < time < candidate + window)]:
            if sum(end-window < time <= end for time in times) >= limit:
                return False
    return True


def allocation(records, profiles, candidate):
    start = candidate - timedelta(days=30)
    counts = dict.fromkeys(profiles, 0)
    for when, row in dated_records(records):
        key = row.get("classical_profile", "jazz")
        if key in counts and start < when <= candidate:
            counts[key] += 1
    return min(profiles, key=lambda key: (counts[key] / TARGETS[key], tuple(TARGETS).index(key)))
