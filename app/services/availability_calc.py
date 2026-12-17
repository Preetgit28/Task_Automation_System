"""Pure calculation of productive hours. Times are minutes from midnight. No database here.

Office hours: 10:00-14:00 and 15:00-19:00 (the 14:00-15:00 break is not productive) = 8 hours.
Every unavailable period is turned into time intervals and merged, so overlapping periods are counted once.
"""
from datetime import timedelta

OFFICE = ((600, 840), (900, 1140))
OFFICE_MINUTES = 480
PARTS = {"Full Day": OFFICE, "First Half": ((600, 840),), "Second Half": ((900, 1140),)}


def to_minutes(t):
    """Accepts datetime.time or the timedelta that MySQL returns for TIME columns."""
    if isinstance(t, timedelta):
        return int(t.total_seconds() // 60)
    return t.hour * 60 + t.minute


def fmt(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def merge(intervals):
    out = []
    for s, e in sorted(i for i in intervals if i[1] > i[0]):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def clip_to_office(intervals):
    clipped = []
    for s, e in intervals:
        for os_, oe in OFFICE:
            a, b = max(s, os_), min(e, oe)
            if b > a:
                clipped.append((a, b))
    return merge(clipped)


def length(intervals):
    return sum(e - s for s, e in intervals)


def overlap_minutes(a, b):
    return length(merge([(max(x[0], y[0]), min(x[1], y[1])) for x in a for y in b]))


def rest_intervals(hours):
    """Rest is taken from the start of the working day (the employee joins later); the break is skipped."""
    remaining, out = int(round(float(hours) * 60)), []
    for s, e in OFFICE:
        if remaining <= 0:
            break
        take = min(remaining, e - s)
        out.append((s, s + take))
        remaining -= take
    return out


def leave_item(r):
    return f"Leave ({r['leave_type']})", PARTS[r["leave_type"]]


def comp_off_item(r):
    return f"Comp-off ({r['taken_part']})", PARTS[r["taken_part"]]


def support_item(r):
    s, e = to_minutes(r["start_time"]), to_minutes(r["end_time"])
    return f"Support duty {fmt(s)}-{fmt(e)}", ((s, e),)


def rest_item(r):
    return f"Rest ({float(r['rest_hours']):g} h)", tuple(rest_intervals(r["rest_hours"]))


def day_result(items):
    """items: list of (label, intervals). Returns lost/remaining minutes, and whether the whole day is off."""
    merged = clip_to_office([iv for _, ivs in items for iv in ivs])
    lost = length(merged)
    return {"lost": lost, "remaining": OFFICE_MINUTES - lost, "full_off": lost >= OFFICE_MINUTES,
            "reasons": [label for label, _ in items]}
