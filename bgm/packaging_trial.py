"""Staged packaging trials. No API calls; all analytics remain in encrypted state."""
from statistics import median

TITLE_CONTROL = "title-control"
TITLE_READING = "title-reading"
THUMB_CONTROL = "thumb-control"
THUMB_READING = "thumb-reading"
ARMS = (TITLE_CONTROL, TITLE_READING, THUMB_CONTROL, THUMB_READING)
EXCLUDED = {"paused", "abandoned", "quality_rejected", "rights_held"}
MIN_VIDEOS = 3
MIN_VIEWS = 30

def trial_rows(records):
    return [r for r in records if r.get("classical_profile") == "original-classical"
            and r.get("mode") == "produce" and r.get("stage") not in EXCLUDED
            and r.get("plan", {}).get("packaging_arm") in ARMS]

def group_metrics(records, metrics):
    groups = {}
    for arm in ARMS:
        members = [r for r in trial_rows(records) if r["plan"]["packaging_arm"] == arm
                   and r.get("public_confirmed_at")]
        rows = [metrics[r["video_id"]] for r in members if r.get("video_id") in metrics
                and metrics[r["video_id"]].get("views") is not None
                and metrics[r["video_id"]].get("watch_minutes") is not None]
        groups[arm] = {
            "published": len(members), "measured": len(rows),
            "views": sum(r["views"] for r in rows) if rows else None,
            "median_watch_minutes": median(r["watch_minutes"] for r in rows) if rows else None,
            "median_views": median(r["views"] for r in rows) if rows else None,
            "reach_measured": sum(r.get("impressions") is not None and r.get("ctr") is not None for r in rows),
            "median_ctr": median([r["ctr"] for r in rows if r.get("ctr") is not None])
                if any(r.get("ctr") is not None for r in rows) else None,
            "subscribers_gained": sum(r["subscribers_gained"] for r in rows)
                if rows and all(r.get("subscribers_gained") is not None for r in rows) else None,
        }
    return groups

def title_winner(records, metrics):
    groups = group_metrics(records, metrics)
    a, b = (groups[k] for k in (TITLE_CONTROL, TITLE_READING))
    if any(g["measured"] < MIN_VIDEOS or g["views"] < MIN_VIEWS for g in (a, b)):
        return None
    # An exploratory decision, not statistical significance. Keep control if
    # improvement is uncertain, and never move on while outcomes are sparse.
    if b["median_watch_minutes"] > a["median_watch_minutes"] * 1.2 and b["median_views"] >= a["median_views"]:
        return TITLE_READING
    if a["median_watch_minutes"] > b["median_watch_minutes"] * 1.2 and a["median_views"] >= b["median_views"]:
        return TITLE_CONTROL
    return None

def assign(records, metrics):
    rows = trial_rows(records)
    existing = next((r["plan"]["title_arm"] for r in rows
                     if r["plan"]["packaging_arm"] in (THUMB_CONTROL, THUMB_READING)), None)
    winner = existing or title_winner(records, metrics)
    choices = (THUMB_CONTROL, THUMB_READING) if winner else (TITLE_CONTROL, TITLE_READING)
    counts = {k: sum(r["plan"]["packaging_arm"] == k for r in rows) for k in choices}
    arm = min(choices, key=counts.get)
    return {"packaging_arm": arm, "title_arm": winner or arm}

def title(identifier, proof, plan):
    base = "Morning Studies | 30 min · Original Classical Piano"
    if proof:
        return base
    if plan.get("title_arm") == TITLE_READING:
        base = "Classical Piano for Reading | Morning Studies · 30 Min 読書用ピアノBGM"
    return f"{base} · {identifier[-10:]}"

def thumbnail_label(plan):
    return "READING PIANO" if plan.get("packaging_arm") == THUMB_READING else "Morning Studies"

def intent_comparison(records, metrics):
    result = {}
    for r in records:
        if not r.get("public_confirmed_at") or r.get("video_id") not in metrics:
            continue
        key = r.get("classical_profile") or r.get("theme")
        row = metrics[r["video_id"]]
        if key and row.get("views") is not None and row.get("watch_minutes") is not None:
            result.setdefault(key, []).append(row)
    return {key: {"videos": len(rows), "median_views": median(r["views"] for r in rows),
                  "median_watch_minutes": median(r["watch_minutes"] for r in rows)}
            for key, rows in result.items()}

INTENT_LABELS = {"reading":"READING PIANO", "morning":"MORNING PIANO",
                 "focus":"DEEP FOCUS", "lofi":"LO-FI STUDY"}

def assign_jazz_thumbnail(records, metrics, theme):
    # Start thumbnail tests only after the classical title pilot has enough evidence.
    if not (any(r["plan"]["packaging_arm"] in (THUMB_CONTROL, THUMB_READING)
                for r in trial_rows(records)) or title_winner(records, metrics)):
        return {}
    choices = ("intent-control", "intent-treatment")
    counts = {arm: sum(r.get("theme") == theme and not r.get("classical_profile")
                      and r.get("stage") not in EXCLUDED
                      and r.get("plan", {}).get("intent_thumbnail_arm") == arm for r in records)
              for arm in choices}
    return {"intent_thumbnail_arm": min(choices, key=counts.get)}

def jazz_thumbnail_comparison(records, metrics):
    groups = {}
    for r in records:
        arm = r.get("plan", {}).get("intent_thumbnail_arm")
        row = metrics.get(r.get("video_id"))
        if not r.get("public_confirmed_at") or not arm or not row or row.get("watch_minutes") is None:
            continue
        groups.setdefault(r["theme"], {}).setdefault(arm, []).append(row)
    return {theme: {arm: {"measured": len(rows), "median_watch_minutes": median(r["watch_minutes"] for r in rows),
                          "median_views": median(r["views"] for r in rows) if all(r.get("views") is not None for r in rows) else None}
                    for arm, rows in arms.items()} for theme, arms in groups.items()}
