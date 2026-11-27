"""Behavioural profile of the device user: routines, key contacts and frequent places."""
from __future__ import annotations

from collections import Counter

from ..common import Event


def build_profile(events: list[Event]) -> dict:
    live = [e for e in events if not e.noise]
    hourly = Counter(e.ts.hour for e in live)
    weekday = Counter(e.ts.strftime("%a") for e in live)
    contacts = Counter(e.counterparty for e in live if e.counterparty and e.kind in ("message", "call"))
    domains = Counter(e.counterparty for e in live if e.kind == "visit" and e.counterparty)
    places = Counter((round(e.meta["lat"], 3), round(e.meta["lon"], 3)) for e in live if e.kind == "location" and "lat" in e.meta)
    night = sum(v for h, v in hourly.items() if h >= 23 or h < 5)
    total = sum(hourly.values()) or 1
    return {
        "event_count": len(live),
        "first_activity": min((e.ts for e in live), default=None) and min(e.ts for e in live).isoformat(),
        "last_activity": max((e.ts for e in live), default=None) and max(e.ts for e in live).isoformat(),
        "hourly_activity": [hourly.get(h, 0) for h in range(24)],
        "weekday_activity": dict(weekday),
        "peak_hours": [h for h, _ in hourly.most_common(3)],
        "night_activity_ratio": round(night / total, 3),
        "top_contacts": contacts.most_common(10),
        "top_domains": domains.most_common(10),
        "frequent_places": [{"lat": k[0], "lon": k[1], "visits": v} for k, v in places.most_common(5)],
        "deleted_event_count": sum(1 for e in live if e.deleted),
    }
