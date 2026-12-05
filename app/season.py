"""Monsoon clock: one real day (UTC) is one game day; a season is 30 days. Needs no extra tables."""
from datetime import date, datetime, timezone

from . import config

LENGTH = 30
# last day, name, weather weights (clear, light rain, heavy rain, storm, fog), price shift, story hint
PHASES = [
    (10, "Early Rain", [20, 35, 25, 10, 10], 0.00, "Light rain, good trade, easy rumors."),
    (20, "Heavy Rain", [10, 20, 40, 20, 10], 0.15,
     "Storms, delayed ships, high prices. People stay indoors and talk."),
    (25, "The Big Storm", [0, 5, 35, 55, 5], 0.25,
     "A great storm. Ships are in danger and the locked warehouse door rattles."),
    (30, "Clearing", [45, 30, 10, 0, 15], -0.05,
     "The storm has passed. Things wash up and people piece together what happened."),
]
_offset = 0  # GM testing only; a restart clears it


def _elapsed():
    today = datetime.now(timezone.utc).date()
    return max(0, (today - date.fromisoformat(config.SEASON_START)).days)


def now():
    total = _elapsed() + _offset
    day = total % LENGTH + 1
    _, name, weights, shift, hint = next(p for p in PHASES if day <= p[0])
    return {"season": total // LENGTH + 1, "day": day, "phase": name,
            "weights": weights, "shift": shift, "hint": hint}


def set_day(day):
    global _offset
    _offset = (day - 1 - _elapsed()) % LENGTH


def price(item_id, base, tide, weather, shift):
    """Backend price rule, kept within -20% to +30% of base."""
    change = shift
    if tide == "high" and item_id in ("salt", "fish"):
        change -= 0.15
    if tide == "flood":
        change += 0.10
    if weather == "storm":
        change += {"fish": 0.20, "salt": 0.10}.get(item_id, 0)
    return max(round(base * 0.8), min(round(base * 1.3), round(base * (1 + change))))
