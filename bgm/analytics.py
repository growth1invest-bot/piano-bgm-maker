"""Collect first-party metrics. Missing and suppressed data stay unavailable."""

import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .youtube import ANALYTICS, REPORTING, APIError, allowed_url, call

METRICS = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost"
KEYS = ("views", "watch_minutes", "average_view_seconds", "subscribers_gained", "subscribers_lost")
PACIFIC = ZoneInfo("America/Los_Angeles")


def query(yt, start, end, metrics, **params):
    response = call(yt.session, "GET", ANALYTICS, operation="analytics reports",
                    params={"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(),
                            "metrics": metrics, **params})
    return response.json().get("rows", [])


def reporting(yt, method, path, **kwargs):
    return call(yt.session, method, REPORTING+path, operation="reporting API",
                expected=(200, 201), **kwargs).json()


def reach(yt, start, end, video_ids):
    """Use the official Reach Basic report, preferring the latest backfill."""
    list_type = "channel_reach_basic_a1"
    params = {"pageSize": 100}
    while True:
        page = reporting(yt, "GET", "/jobs", params=params)
        found = next((job for job in page.get("jobs", []) if job["reportTypeId"] == list_type), None)
        if found or not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]
    if not found:
        reporting(yt, "POST", "/jobs", retry=False, json={"name": "5AM Studio Reach", "reportTypeId": list_type})
        return {}, "awaiting_reports"
    params = {"pageSize": 100, "startTimeAtOrAfter": start.isoformat()+"T00:00:00Z",
              "startTimeBefore": (end+timedelta(days=1)).isoformat()+"T00:00:00Z"}
    reports = {}
    while True:
        page = reporting(yt, "GET", f"/jobs/{found['id']}/reports", params=params)
        for report in page.get("reports", []):
            period = report["startTime"]
            if period not in reports or reports[period]["createTime"] < report["createTime"]:
                reports[period] = report
        if not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]
    daily = defaultdict(dict)
    for report in reports.values():
        url = allowed_url(report["downloadUrl"], {"youtubereporting.googleapis.com", "www.googleapis.com"})
        response = call(yt.session, "GET", url, operation="reach download")
        for row in csv.DictReader(io.StringIO(response.text.lstrip("\ufeff"))):
            if row["channel_id"] == yt.expected and row["video_id"] in video_ids:
                impressions = int(row["video_thumbnail_impressions"])
                ctr = row.get("video_thumbnail_impressions_ctr", "")
                daily[row["video_id"]][row["date"]] = {"impressions": impressions,
                                                       "ctr": float(ctr) if ctr else None}
    return dict(daily), "available" if daily else "awaiting_reports"


def collect(yt, records, now, previous):
    today = now.astimezone(PACIFIC).date()
    end = today-timedelta(days=3)
    start = end-timedelta(days=6)
    managed = {row["video_id"]: row for row in records}
    current = {}
    for video_id, record in managed.items():
        if not record.get("publish_at"):
            continue
        publish = datetime.fromisoformat(record["publish_at"]).astimezone(PACIFIC).date()
        if publish > end:
            continue
        start14, end14 = publish, publish+timedelta(days=13)
        if end14 > end:
            continue
        if video_id in previous and end14 < end-timedelta(days=7):
            current[video_id] = previous[video_id]
            continue
        values = query(yt, start14, end14, METRICS, filters=f"video=={video_id}")
        if values:
            current[video_id] = dict(zip(KEYS, values[0]))
    data = query(yt, start, end, METRICS)
    weekly = query(yt, start, end, METRICS, dimensions="video", sort="-estimatedMinutesWatched",
                   maxResults=200)
    traffic = query(yt, start, end, "views,estimatedMinutesWatched",
                    dimensions="insightTrafficSourceType", sort="-estimatedMinutesWatched")
    terms = query(yt, start, end, "views,estimatedMinutesWatched", dimensions="insightTrafficSourceDetail",
                  filters="insightTrafficSourceType==YT_SEARCH", sort="-estimatedMinutesWatched", maxResults=25)
    try:
        ctr, reach_status = reach(yt, start, end, managed)
    except (APIError, ValueError, KeyError) as error:
        ctr, reach_status = {}, f"unavailable ({type(error).__name__})"
    year = query(yt, end-timedelta(days=364), end, "estimatedMinutesWatched")
    subscribers = yt.channel.get("statistics", {}).get("subscriberCount")
    return {"from": start.isoformat(), "to": end.isoformat(),
            "channel": dict(zip(KEYS, data[0])) if data else None,
            "videos": {row[0]: dict(zip(KEYS, row[1:])) for row in weekly if row[0] in managed},
            "traffic_sources": [{"source": row[0], "views": row[1], "watch_minutes": row[2]} for row in traffic],
            "search_terms": [row[0] for row in terms], "daily_reach": ctr, "reach_status": reach_status,
            "returning_viewers": None, "qualified_public_watch_hours": None,
            "subscriber_count": int(subscribers) if subscribers is not None else None,
            "annual_analytics_watch_minutes": year[0][0] if year else None,
            "first_14_days": current}
