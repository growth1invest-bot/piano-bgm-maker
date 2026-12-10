"""Bilingual packaging and planning from first-party measurements."""

import random
from datetime import date, timedelta

THEMES = {
    "focus": ("集中作業", "Deep Focus Piano", "集中作業用BGM", ("focus music", "deep focus", "study music")),
    "morning": ("朝活", "Morning Piano", "朝活ピアノBGM", ("morning piano", "morning music", "morning routine")),
    "reading": ("読書", "Quiet Reading Piano", "読書用ピアノBGM", ("reading music", "reading piano", "quiet piano")),
    "lofi": ("作業・勉強", "Lo-Fi Study Keys", "勉強用Lo-Fi BGM", ("lofi study", "lo-fi piano", "study with me")),
}
NAMES = {
    "ridge": ("Hillside", "Juniper Ridge", "After the Fog", "High Meadow", "Stone Path", "First Light"),
    "water": ("Still Water", "Silver Inlet", "Quiet Harbour", "Blue Tide", "Far Shore", "Open Lake"),
    "city": ("Window Seat", "Empty Avenue", "Night Tram", "After Hours", "Corner Lights", "City Windows"),
}
COLORS = ("Ember", "Jade", "Lilac", "Amber", "Indigo", "Rose")
CHAPTERS = ("First Notes", "Slow Current", "Open Air", "Passing Light", "Quiet Steps",
            "Blue Distance", "Paper Lantern", "Late Rain", "Still Point", "Homeward")


def choose_theme(records, rows, today):
    """Explore until each theme has enough comparable first-14-day data."""
    stats = {key: [] for key in THEMES}
    for record in records:
        scheduled = record.get("publish_at")
        if scheduled and date.fromisoformat(scheduled[:10]) <= today-timedelta(days=18):
            result = rows.get(record.get("video_id"))
            if result and result["views"] >= 30:
                stats[record["theme"]].append(result["watch_minutes"] / result["views"])
    counts = {key: sum(r["theme"] == key for r in records) for key in THEMES}
    if any(len(v) < 3 for v in stats.values()) or sum(counts.values()) % 4 == 0:
        return min(THEMES, key=counts.get)
    return max(THEMES, key=lambda theme: sorted(stats[theme])[len(stats[theme])//2])


def choose_duration(records, rows, theme):
    candidates = (30, 40, 50)
    stats = {minutes: [] for minutes in candidates}
    counts = dict.fromkeys(candidates, 0)
    for record in records:
        if record["theme"] != theme:
            continue
        minutes = record["plan"]["minutes"]
        if minutes not in stats:
            continue
        counts[minutes] += 1
        result = rows.get(record.get("video_id"))
        if result and result["views"] >= 30:
            stats[minutes].append(result["watch_minutes"] / result["views"])
    if any(len(v) < 3 for v in stats.values()) or sum(counts.values()) % 4 == 0:
        return min(candidates, key=counts.get)
    return max(candidates, key=lambda minutes: sorted(stats[minutes])[len(stats[minutes])//2])


def plan(identifier, theme, minutes, used_titles=(), search_terms=()):
    rng = random.Random(identifier)
    scene = rng.choice(tuple(NAMES))
    palette = rng.randrange(len(COLORS))
    jp, english, keyword, terms = THEMES[theme]
    # Use measured search traffic only to select among curated relevant phrases.
    measured = next((term for term in terms if any(term in s.lower() for s in search_terms)), None)
    intent = measured.title() if measured else english
    candidates = [(title, color) for names in NAMES.values() for title in names for color in COLORS]
    rng.shuffle(candidates)
    candidates.sort(key=lambda item: item[0] not in NAMES[scene])
    for title, color in candidates:
        title = f"{intent} | {color} {title} · {minutes} Min {keyword}"
        if title not in used_titles:
            break
    else:
        raise ValueError("No unused title in the packaging catalogue")
    count = max(4, min(10, minutes//8))
    order = rng.sample(CHAPTERS, count)
    seconds = minutes*60
    chapters = [{"start": i*seconds//count, "end": (i+1)*seconds//count, "title": name}
                for i, name in enumerate(order)]
    timestamps = []
    for chapter in chapters:
        hours, remainder = divmod(chapter["start"], 3600)
        minute, second = divmod(remainder, 60)
        display = f"{hours}:{minute:02d}:{second:02d}" if hours else f"{minute:02d}:{second:02d}"
        timestamps.append(f"{display} {chapter['title']}")
    lines = [
        f"{jp}に向けた、{minutes}分のオリジナルBGMです。",
        "音楽はアルゴリズムで作曲し、ピアノ音源などで演奏を合成しています。背景はプログラムで描画しています。",
        "",
        f"An original {minutes}-minute {english.lower()} session from 5AM STUDIO.",
        "The music is algorithmically composed and synthesized. The artwork is procedurally generated.",
        "Piano samples: FreePats Upright Piano KW (CC0 1.0).",
        "", *timestamps, "", f"Production ID: {identifier}",
    ]
    return {"identifier": identifier, "theme": theme, "minutes": minutes, "motif": scene,
            "palette": palette, "title": title, "thumbnail_label": english,
            "description": "\n".join(lines), "tags": [english, keyword, "5AM STUDIO", *terms],
            "chapters": chapters}
