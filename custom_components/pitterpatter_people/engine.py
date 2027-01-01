"""The people part of the engine: the GPS evidence, asking a phone where it is, the arrivals, departures and room changes
told on the bus, and the people's nights (the rules are in people.py and sleep.py). Where a person is stays the core's.

_event_visits, _settles, _event_places and _place_pending are rebound here."""
import functools
import logging
import types

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from . import link
from . import people
from . import sleep

_LOGGER = logging.getLogger(__name__)


# How long after a start the core holds the events back (its EVENTS_SETTLE_S).
EVENTS_SETTLE_S = 300.0
# What the "Slept In" sensors are told through (sensor.py), while there are any.
nights = None

# The settings, as api.register_tuning takes them. The steps of zone_agree_secs and floor_companion_secs are the
# core's (_room_agree, _companion_holds_floor), and off while nobody declares the setting.
TUNING = [
    ("Rooms", "zone_clear_inset_m", {
        # Phones and watches: fix and nearest proxy name the same room; 0 = off.
        "zone_agree_secs": ((4.0, float, 0.0, 600.0), "Agreed move after (s)", "a phone or watch changes room once its fix and its nearest proxy have both been in the new room this long; 0 turns it off"),
    }),
    ("Floors", "floor_tenure_full_secs", {
        # A phone or watch still this long keeps its floor against a lead under the margin
        # while its owner's other phone or watch sits on that floor unchallenged
        # (_companion_holds_floor). 0 = off.
        "floor_companion_secs": ((0.0, float, 0.0, 3600.0), "Still beside the other device", "a phone or watch still this long keeps its floor against a small lead while its owner's other phone or watch stays there; 0 = off"),
    }),
    ("People", "", {
        # A person's GPS tracker that has not reported for this long is disregarded
        # (see people.judge_source): a Companion app that lost its location
        # permission sat on "home" for six days.
        "gps_stale_secs": ((7200.0, float, 60.0, 604800.0), "GPS source stale after (s)", "a person's GPS tracker that has not reported for this long is passed over for the next one"),
        # A person whose things have gone quiet is held in their last room until
        # away_after_secs runs out - unless a GPS fix made since the last sighting
        # puts them outside the home zone and at least this far from home (past
        # its own accuracy), when they are away now (persons.gps_left). Far enough
        # that a fix wandering about the property line never counts. 0 = off.
        "gps_leave_m": ((200.0, float, 0.0, 100000.0), "GPS ends the hold beyond (m)", "a person gone quiet is held in their last room until Away after runs out, unless a GPS fix made since the last sighting puts them outside the home zone and at least this far from home; 0 = off"),
    }),
    ("Occupancy", "room_force_max_secs", {
        # The night the "slept in" sensor counts: local hours, from start to end (may wrap midnight; equal = off).
        "sleep_start_hour": ((22.0, float, 0.0, 24.0), "Slept In: night starts (hour)", "the local hour the night starts that the Slept In sensors count; it may wrap past midnight"),
        "sleep_end_hour": ((6.0, float, 0.0, 24.0), "Slept In: night ends (hour)", "the local hour that night ends; the same as the start = Slept In off"),
    }),
]


# person -> the last_heard a location request was sent for (people.should_ask_gps).
_gps_asked = {}
# tracker -> (its place, when that fix was made, the fix) (people.usable_gps). Not kept over a
# restart; it holds one entry for each tracker listed since the start.
_gps_fixes = {}
# The visits the events were last told from (people.visit_events), and when telling starts, as begin() was given it.
_event_visits = {}
_settles = None
# person -> (room, floor) as the events last saw it, and a change that has not lasted yet (people.room_changes).
_event_places = {}
_place_pending = {}
# person -> the night's time in each room (sleep.sleep_tally), kept over a restart.
_person_sleep = {}


def reset() -> None:
    global _settles
    _settles = None
    for table in (_gps_asked, _gps_fixes, _event_visits, _event_places, _place_pending, _person_sleep):
        table.clear()


def begin(hass, layout, by_person, visits, settles) -> None:
    global _event_visits, _settles
    for person in [p for p in _person_sleep if p not in by_person]:
        del _person_sleep[person]
    if settles != _settles:
        _event_visits, _settles = dict(visits), settles
    if nights is not None:
        nights.owners(by_person)


def evidence(hass, layout, person, now) -> dict:
    sources, ignored = people.usable_gps(
        functools.partial(link.state, hass), layout, person, now, link.tuning(layout, "gps_stale_secs"), _gps_fixes)
    return {"sources": sources, "ignored": ignored, "leave_m": link.tuning(layout, "gps_leave_m"),
            "networks": _phone_ssids(hass, layout, person)}


def ask(hass, layout, person, presence, placed, last_heard) -> bool:
    if (link.tuning(layout, "gps_leave_m") > 0 and people.should_ask_gps(presence, placed, last_heard, _gps_asked.get(person))
            and _ask_phones_for_location(hass, layout, person)):
        _gps_asked[person] = last_heard
        return True
    return False


def rest(hass, layout, person, place, is_pet, now) -> None:
    if is_pet:
        return   # an older PitterPatter asks; theirs is PitterPatter: Pets'
    _person_sleep[person] = sleep.sleep_tally(_person_sleep.get(person), place, now, dt_util.get_default_time_zone(),
                                              link.tuning(layout, "sleep_start_hour"), link.tuning(layout, "sleep_end_hour"))
    if nights is not None:
        nights.show(person, *sleep.sleep_state(_person_sleep[person]))


def events(hass, visits, places, pets, now) -> None:
    global _event_visits, _event_places, _place_pending
    if nights is not None:
        nights.leave(pets)
    if now >= _settles:
        for event, data in people.visit_events(_event_visits, visits, pets):
            hass.bus.async_fire(event, data)
        _event_visits = visits
        _event_places, _place_pending, moves = people.room_changes(_event_places, _place_pending, places, pets)
        for event, data in moves:
            hass.bus.async_fire(event, data)
    else:
        # Settling after a start: BLE and GPS arrivals fire now (the garage), the rest when it ends.
        early = people.early_arrivals(_event_visits, visits, _settles - EVENTS_SETTLE_S)
        for event, data in people.visit_events(_event_visits, early, pets):
            hass.bus.async_fire(event, data)
        _event_visits = early


def state() -> dict:
    return {"sleep": dict(_person_sleep), "asked": dict(_gps_asked)}


def restore(saved) -> None:
    """This serves from now on: what it told and saw before, if it did, is not what was told last."""
    reset()
    _person_sleep.update(saved.get("sleep") or {})
    _gps_asked.update(saved.get("asked") or {})


@link.reads("registry.entities", plain=lambda registry: None)
def _entity_registry(hass):
    """The entity registry. A replay has none: there the readers it is handed to answer from the recording."""
    return er.async_get(hass)


@link.reads("entries.mobile_app")
def _phone_notifier(asked, eid):
    """The notify action that reaches this tracker's companion-app phone, or None when there is none or it is not up yet."""
    hass, ent_reg = asked
    entry = ent_reg.async_get(eid)
    if not entry or entry.platform != "mobile_app" or not entry.config_entry_id:
        return None
    cfg = hass.config_entries.async_get_entry(entry.config_entry_id)
    name = "mobile_app_" + slugify(str((cfg.data if cfg else {}).get("device_name") or ""))
    return name if hass.services.has_service("notify", name) else None


def _ask_phones_for_location(hass, layout, person):
    """Fire a request_location_update push at each of the person's companion-app
    phones. False when none was sent (no phone, or its notify service is not
    up yet), so the caller asks again next cycle."""
    ent_reg = _entity_registry(hass)
    sent = False
    for eid in people.gps_sources(layout, person):
        try:
            name = _phone_notifier((hass, ent_reg), eid)
            if name is not None:
                hass.async_create_task(hass.services.async_call(
                    "notify", name, {"message": "request_location_update"}, blocking=False))
                sent = True
        except Exception:
            _LOGGER.debug("location request for %s failed", eid, exc_info=True)
    return sent


def _is_ssid_sensor(e):
    return e.domain == "sensor" and e.entity_id.endswith(("_ssid", "_wifi_connection"))


@link.reads("registry.phones", default=(), plain=lambda entries: [e.entity_id for e in entries if _is_ssid_sensor(e)],
             back=lambda args, ids: [types.SimpleNamespace(domain="sensor", entity_id=i) for i in ids])
def _phone_entities(ent_reg, eid):
    """The registry entries on this tracker's companion-app phone. Recorded: only the ids of its Wi-Fi network sensors."""
    entry = ent_reg.async_get(eid)
    if not entry or entry.platform != "mobile_app" or not entry.device_id:
        return ()
    return er.async_entries_for_device(ent_reg, entry.device_id)


def _phone_ssids(hass, layout, person):
    """[(network, when it changed)] from the Wi-Fi network sensor of each of the person's
    companion-app phones (their GPS sources; iOS *_ssid, Android *_wifi_connection), for
    persons.ssid_left. None found, or the registry not up: [], which says nothing."""
    out = []
    try:
        ent_reg = _entity_registry(hass)
        for eid in people.gps_sources(layout, person):
            for e in _phone_entities(ent_reg, eid):
                if _is_ssid_sensor(e):
                    st = link.state(hass, e.entity_id)
                    if st is not None:
                        out.append((st.state, st.last_changed.timestamp()))
    except Exception:  # noqa: BLE001 - a phone's network is a help, never a stop
        _LOGGER.debug("Phone networks for %s not read", person, exc_info=True)
    return out
