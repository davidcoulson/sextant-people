"""The night for a "Slept In" sensor: the time in each room, what the sensor says of it, and the sensors' registry entries.

The same file in PitterPatter: People, for the people, and PitterPatter: Pets, for the pets: neither needs the other."""
import logging
from datetime import datetime, timedelta

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, PARENT, SLEEP

_LOGGER = logging.getLogger(__name__)

SLEEP_MAX_STEP_S = 300.0   # a longer gap between cycles (a restart) counts no more than this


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


@callback
def registered(hass, platform: str) -> list:
    """This integration's entries of the sensors, whatever the user renamed them to."""
    return [entry for entry in er.async_get(hass).entities.values()
            if entry.platform == platform and isinstance(entry.unique_id, str) and entry.unique_id.startswith(f"{SLEEP}_")]


@callback
def move(hass, entries, new: str, entry_id: str) -> None:
    """Each is tried; then the first error is raised."""
    error = None
    for entry in entries:
        try:
            er.async_get(hass).async_update_entity_platform(entry.entity_id, new, new_config_entry_id=entry_id)
        except Exception as err:  # noqa: BLE001 - raised below
            error = error or err
    if error is not None:
        raise error


async def give_back(hass) -> None:
    """Before this add-on's config entry goes: make them PitterPatter's again, where they wait for who makes them next."""
    # Home Assistant removes the entry whatever its unload said, and the registry does not move a loaded entity.
    # A step that fails must not skip the hand-back: Home Assistant deletes what is still this entry's afterwards.
    for sensor in list((hass.data.pop(f"{DOMAIN}_sensors", None) or {}).values()):
        try:
            if sensor.hass is not None:   # one disabled was never added
                await sensor.async_remove()
        except Exception:
            _LOGGER.exception("Could not remove a Slept In sensor cleanly")
    # Without a PitterPatter entry they stay, and Home Assistant deletes them with this one's.
    for parent in hass.config_entries.async_entries(PARENT)[:1]:
        move(hass, registered(hass, DOMAIN), PARENT, parent.entry_id)
