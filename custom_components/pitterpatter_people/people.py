"""The people rules: which GPS tracker may speak for a person, when to ask a phone where it is, the arrivals, departures
and room changes told as events, and the night's tally. Where a person is, is persons.py.

Pure, and nothing of the core's is imported here, so that an add-on can hold the same file."""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

GPS_STALE_SECS = 7200.0            # a tracker that has not reported for this long is ignored
_DEAD = (None, "", "unknown", "unavailable")
STATIONARY_ZONE_PREFIX = "zone.ic3_stationary_"   # iCloud3's zone.ic3_stationary_1, _2, ...
_STATIONARY_NAME = re.compile(r"StatZon\d*")       # its default friendly name, StatZon#
SLEEP_MAX_STEP_S = 300.0   # a longer gap between cycles (a restart) counts no more than this


def valid_time(t):
    """``t`` as a float epoch second, or None: a number (not a bool), finite,
    and one datetime can represent, so nothing downstream ever raises on it.
    Everything happens inside the try: even math.isfinite raises on an int
    too big for a float."""
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        return None
    try:
        f = float(t)
        if not math.isfinite(f) or f <= 0:
            return None
        datetime.fromtimestamp(f, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return f


def gps_sources(layout, person) -> list[str]:
    """The person's GPS trackers, in the order they are to be tried."""
    raw = layout.get("person_trackers") if isinstance(layout, dict) else None
    lst = raw.get(person) if isinstance(raw, dict) else None
    return [x for x in lst if isinstance(x, str) and x.startswith("device_tracker.")] if isinstance(lst, list) else []


def tracker_seen(attrs):
    """A tracker's own ``last_seen`` attribute (Life360, Google Maps) as epoch
    seconds, or None: missing, unparseable, or without a time zone."""
    seen = (attrs or {}).get("last_seen")
    if isinstance(seen, str):
        try:
            seen = datetime.fromisoformat(seen)
        except ValueError:
            return None
    if not isinstance(seen, datetime) or seen.tzinfo is None:
        return None
    return valid_time(seen.timestamp())


def stationary_zone(zone, attrs=None) -> bool:
    """Whether a tracker's zone is an iCloud3 Stationary Zone: the 100 m
    circle iCloud3 draws round a phone that has stopped somewhere away from
    home, so it can poll it less often. It is a polling device, not a place -
    nobody wants "StatZon1" as their location - so PitterPatter reads it as
    not_home and keeps the coordinates. Known by the zone's entity id in the
    tracker's ``in_zones`` (whatever it has been renamed to), or by iCloud3's
    default name when the tracker carries no list."""
    zones = (attrs or {}).get("in_zones")
    if isinstance(zones, (list, tuple)) and any(str(z).startswith(STATIONARY_ZONE_PREFIX) for z in zones):
        return True
    return bool(_STATIONARY_NAME.fullmatch(str(zone or "")))


def judge_source(entity_id, state, now, stale_secs=GPS_STALE_SECS):
    """Whether one tracker is usable right now: ``(ok, reason, info)``.

    Broken (no entity, unknown/unavailable) and stale (no report within
    stale_secs - a Companion app that has lost its location permission sits
    on its last fix for days) are both disregarded, and the reason is kept so
    the Things page can say why. A tracker with a zone but no coordinates
    (some router-style ones) still tells the zone.
    """
    if state is None:
        return False, "not found", None
    st = getattr(state, "state", None)
    if st in _DEAD:
        return False, str(st or "empty"), None
    attrs = getattr(state, "attributes", None) or {}
    stamps = [t for t in (getattr(state, "last_reported", None), getattr(state, "last_updated", None)) if t is not None]
    reported = max((t.timestamp() if hasattr(t, "timestamp") else float(t)) for t in stamps) if stamps else None
    # A polled tracker (Life360, Google Maps) may be written again with every poll; its own
    # last_seen says when the phone last sent a fix. Only ever makes the fix older: a fast clock is no news.
    seen = tracker_seen(attrs)
    if seen is not None and (reported is None or seen < reported):
        reported = seen
    if reported is not None and now - reported > stale_secs:
        return False, f"no report for {(now - reported) / 3600:.1f} h", None
    lat, lon = attrs.get("latitude"), attrs.get("longitude")
    # On the globe: anything else (an infinity, a NaN) would raise in the distance sum.
    coords = (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
              and -90 <= lat <= 90 and -180 <= lon <= 180)
    stationary = stationary_zone(st, attrs)
    accuracy, updated = (attrs.get("gps_accuracy") if coords else None), getattr(state, "last_updated", None)
    try:
        # An int no float can hold would raise in the distance guard (gps_left), a NaN or an
        # infinity where the tracker entity rounds it: each would stop everyone's update.
        if not math.isfinite(float(accuracy)):
            accuracy = None
    except (TypeError, ValueError, OverflowError):
        accuracy = None
    return True, None, {
        "entity": entity_id, "zone": "not_home" if stationary else st, "stationary": stationary,
        "latitude": float(lat) if coords else None, "longitude": float(lon) if coords else None,
        "accuracy": accuracy, "reported": reported,
        "updated": updated.timestamp() if hasattr(updated, "timestamp") else None,   # the last write (usable_gps)
    }


def usable_gps(get_state, layout, person, now, stale_secs=GPS_STALE_SECS, fixes=None):
    """The person's usable GPS sources in their order, and the ones passed over.

    ``fixes`` (entity -> (place, when, the fix), kept by the caller from cycle
    to cycle) does two things. It times each fix: a source gets ``fix_at``,
    when its zone or coordinates last changed while PitterPatter was watching, None
    for the fix it started with. Home Assistant's own times will not do for
    telling which of two sources has the newer word (choose_gps): a restart
    stamps every state as new, a battery level moves last_updated, and a
    tracker back from unavailable has a new last_changed with the fix it had
    before. And it keeps a source's last fix while the source is out
    (unavailable, unknown, not found), until that fix is as old as any stale
    one: a tracker dropping out is no word about where the person is, so a
    departure it saw still stands, and a fix it had corrected stays corrected.
    Such a fix is marked ``out`` (the reason), and the source is still named as
    passed over: it counts only if it was made since the person was last heard
    (choose_gps). It is kept for stale_secs after the source's last report,
    and then the sources that are left speak again. Coordinates left out of a
    write, the zone unchanged, are the same place: the fix keeps them, and the
    time they were reported at.

    shortcut: the time is that of the write the cycle first sees the new place
    in, so another write in between (a battery level) dates it up to a cycle
    late, and a tracker back from an outage in a new place is dated at its
    return. Listen for the state changes instead if a departure is ever read
    from a fix made before the last sighting.
    """
    usable, ignored = [], []
    for eid in gps_sources(layout, person):
        ok, reason, info = judge_source(eid, get_state(eid), now, stale_secs)
        kept = (fixes or {}).get(eid)
        if not ok:
            if kept and now - (kept[2]["reported"] or 0.0) <= stale_secs:
                usable.append({**kept[2], "out": reason})
                reason += "; last fix kept"
            ignored.append({"entity": eid, "reason": reason})
            continue
        if fixes is not None:
            place = (info["zone"], info["latitude"], info["longitude"])
            # Not into an iCloud3 stationary zone (each is a new place under one name), and not
            # coordinates older than a stale tracker's.
            same_zone = (kept and kept[0][0] == place[0] and not (kept[2]["stationary"] or info["stationary"])
                         and now - (kept[2]["reported"] or 0.0) <= stale_secs)
            if same_zone and place[1] is None and kept[0][1] is not None:
                # The fix it had, coordinates and their time: without them a road fix would stop
                # showing them gone, and with a new time it would show them gone after a later sighting.
                place = kept[0]
                info.update({k: kept[2][k] for k in ("latitude", "longitude", "accuracy", "reported")})
            # A new place is timed from its write, or from the tracker's own last_seen when that is
            # older (judge_source): a zone redrawn round an old fix is no new fix.
            new_at = min(t for t in (info["updated"], info["reported"]) if t is not None) if info["updated"] is not None else None
            info["fix_at"] = None if kept is None else kept[1] if kept[0] == place else new_at
            fixes[eid] = (place, info["fix_at"], info)
        usable.append(info)
    return usable, ignored


def should_ask_gps(presence, placed, last_heard, asked_for) -> bool:
    """Whether to ask the person's phone for a location update now: they
    have just gone quiet (not placed, presence "quiet", which is already
    stale_after_secs since they were last heard) and have not been asked
    for this quiet spell.

    asked_for is the last_heard value of the last ask; a new last_heard means
    they were heard again and went quiet again, a new spell. Never twice in
    one: iOS throttles these silent pushes.
    """
    return (not placed and presence == "quiet" and valid_time(last_heard) is not None
            and asked_for != last_heard)


def visit_attrs(v) -> dict:
    """``arrived_at`` / ``departed_at`` as ISO 8601 UTC, for the tracker."""
    def iso(t):
        t = valid_time(t)
        return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds") if t else None
    v = v if isinstance(v, dict) else {}
    return {"arrived_at": iso(v.get("arrived")), "departed_at": iso(v.get("departed"))}


def visit_events(before, after, pets=()) -> list:
    """The bus events one cycle's visits make: ``[(event_type, data)]``.

    ``pitterpatter_person_arrived`` / ``pitterpatter_person_left`` when a person's
    tracker changes side, ``pitterpatter_first_arrived`` when that fills an empty
    house and ``pitterpatter_everyone_left`` when it empties it. "Everyone" is
    whoever was home: someone away for the term never holds it up. A person
    with no visit before (new, or a first start) makes no event, so nothing
    fires for the state PitterPatter merely found. Pets never count.
    """
    def is_home(v):
        return isinstance(v, dict) and valid_time(v.get("arrived")) is not None

    people = sorted(p for p in after if p not in pets)
    home_before = {p for p in people if is_home(before.get(p))}
    home_now = [p for p in people if is_home(after[p])]
    arrived = [p for p in home_now if p in before and p not in home_before]
    left = [p for p in people if p in home_before and not is_home(after[p])]
    out = []
    for p in arrived:
        out.append(("pitterpatter_person_arrived", {"person": p, "source": after[p].get("via"),
                                               "time": visit_attrs(after[p])["arrived_at"], "people_home": home_now}))
    for p in left:
        out.append(("pitterpatter_person_left", {"person": p, "source": before[p].get("via"),
                                            "time": visit_attrs(after[p])["departed_at"], "people_home": home_now}))
    if arrived and not home_before:
        first = min(arrived, key=lambda p: after[p]["arrived"])
        out.append(("pitterpatter_first_arrived", {"person": first, "source": after[first].get("via"),
                                              "time": visit_attrs(after[first])["arrived_at"]}))
    if left and not home_now:
        last = max(left, key=lambda p: valid_time(after[p].get("departed")) or 0.0)
        out.append(("pitterpatter_everyone_left", {"person": last, "source": before[last].get("via"),
                                              "time": visit_attrs(after[last])["departed_at"]}))
    return out


def early_arrivals(before, after, since, sources=("ble", "gps")):
    """``before`` with the arrivals in ``after`` that BLE or GPS carries and
    that are dated at or after ``since`` (the start): what may fire while the
    events settle, so a reload mid-drive does not hold the garage for five
    minutes. A BLE visit is dated by its sighting, so a restored one from
    before the start (quiet, with GPS not loaded yet to say they left) waits.
    A router keeps a client "home" for minutes and the Wi-Fi gate is off
    then, so a Wi-Fi arrival, and every departure, still waits for the end."""
    def is_home(v):
        return isinstance(v, dict) and valid_time(v.get("arrived")) is not None

    out = dict(before)
    for p, v in after.items():
        if (p in before and is_home(v) and not is_home(before[p]) and v.get("via") in sources
                and v["arrived"] >= since):
            out[p] = v
    return out


def room_changes(baseline, pending, now, pets=()):
    """``(baseline, pending, events)`` for ``pitterpatter_person_room_changed``.

    ``now`` maps a person to ``(room, floor)`` while a sensor puts them in a
    room (None otherwise). A new place must read the same on two cycles in a
    row before it counts, so one stray fix makes nothing; the event fires only
    for a move from one place to another (arriving and leaving have their own
    events), and a person new to the map just sets their baseline. People no
    longer in ``now`` drop out of both maps."""
    base, pend, out = {}, {}, []
    for p in sorted(now):
        place = now[p]
        if p in pets:
            continue
        old = baseline.get(p)
        if p not in baseline or place == old:
            base[p] = place if p not in baseline else old
        elif pending.get(p) == place:
            base[p] = place
            if old and place:
                out.append(("pitterpatter_person_room_changed", {"person": p, "from_room": old[0], "from_floor": old[1],
                                                             "room": place[0], "floor": place[1]}))
        else:
            base[p], pend[p] = old, place
    return base, pend, out


def sleep_tally(tally, place, now, tz, start_h, end_h):
    """The night's time in each room, for the "slept in" sensor.

    ``tally`` is ``{"night", "rooms": {"Room (Floor)": secs}, "places": {key: [room, floor]}, "place", "at"}``
    or None; ``place`` is (room, floor) or None (out, no room). Each interval counts for the place
    seen at its start. The night is the local ``start_h`` to ``end_h`` window (equal hours: off),
    named for the date it starts on. Outside the window the last night's tally stands; the first
    cycle of a new night starts a fresh one.
    """
    lt = datetime.fromtimestamp(now, tz)
    h = lt.hour + lt.minute / 60.0
    inside = (start_h <= h < end_h) if start_h < end_h else (h >= start_h or h < end_h) if start_h > end_h else False
    night = ((lt - timedelta(days=1)) if start_h > end_h and h < end_h else lt).date().isoformat()
    if inside and (not tally or tally.get("night") != night):
        tally = {"night": night, "rooms": {}, "places": {}, "place": None, "at": None}
    if not tally:
        return tally
    rooms, places = dict(tally["rooms"]), dict(tally["places"])
    prev = tally.get("place")
    if prev and tally.get("at"):
        key = f"{prev[0]} ({prev[1]})"
        rooms[key] = rooms.get(key, 0.0) + min(max(0.0, now - tally["at"]), SLEEP_MAX_STEP_S)
        places[key] = list(prev)
    if not inside:
        return {**tally, "rooms": rooms, "places": places, "place": None, "at": None}
    return {"night": night, "rooms": rooms, "places": places, "place": list(place) if place else None, "at": now}


def sleep_state(tally):
    """(state, attributes) for the "slept in" sensor: the room with the most of the night."""
    tally = tally or {}
    rooms, tonight = tally.get("rooms") or {}, tally.get("at") is not None
    if not rooms:
        return "unknown", {"night": tally.get("night"), "floor": None, "tonight": tonight, "minutes": {}}
    key = max(rooms, key=rooms.get)
    room, floor = tally["places"][key]
    return room, {"night": tally["night"], "floor": floor, "tonight": tonight,
                  "minutes": {k: round(v / 60.0) for k, v in sorted(rooms.items(), key=lambda kv: -kv[1])}}
