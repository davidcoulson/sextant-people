# PitterPatter: People

Tells when people and pets come, leave and change rooms, for
[PitterPatter](https://github.com/davidcoulson/pitterpatter), which shows where people,
pets and things are, in Home Assistant.

- **Events:** `pitterpatter_person_arrived`, `pitterpatter_person_left`,
  `pitterpatter_first_arrived`, `pitterpatter_everyone_left` and
  `pitterpatter_person_room_changed`, for your automations.
- **GPS:** a person whom Bluetooth and Wi-Fi have lost is placed by the GPS
  trackers picked for them on the Household page, and their phone is asked where it
  is when they go quiet.
- **Slept In:** a sensor for each person, with the room they spent most of the
  night in. A pet's comes from
  [PitterPatter: Pets](https://github.com/davidcoulson/pitterpatter-pets).

PitterPatter itself gives each owner of a thing their location, room and floor
sensors and a tracker ([People](https://github.com/davidcoulson/pitterpatter/blob/main/docs/automation.md#people)). Without this add-on
Bluetooth and Wi-Fi alone say who is home, and someone both have lost is `away`
(`source: none`).

## What it needs

- PitterPatter 2026.12.29.1 or later, installed and set up. If it is missing or too
  old, PitterPatter: People waits and Repairs says what to do.
- Home Assistant 2026.10.0 or later.

## Install

1. In the Home Assistant Marketplace, add
   `https://github.com/davidcoulson/pitterpatter-people` as a custom repository of the
   type Integration, and download it.
2. Restart Home Assistant.
3. Under Settings > Devices & services, add **PitterPatter: People**. There is nothing
   to fill in.
4. Refresh the browser.

The picked trackers, the settings and the nights so far are the ones PitterPatter
already has. The people's Slept In sensors move over with their names and history.

## GPS

On the Household page each owner has their **GPS sources** listed under them,
in order. Add the Companion app, Life360 or any `device_tracker` with
coordinates (PitterPatter's own `_pitterpatter` trackers are not offered). The first one
that is neither broken nor stale is used once PitterPatter has lost the person (no
Bluetooth and no Wi-Fi). The card also says which sources are being passed over
right now, and why (**Ignored now**). The list is kept in the layout, as
`person_trackers`.

Their location sensor then reads `source: gps` and gives the zone, and
`device_tracker.<person>_pitterpatter` carries the GPS fix (source type `gps`, so its
state is the zone). `gps_ignored` names the sources passed over and why. A
tracker that is unknown, unavailable, or has not reported within
`gps_stale_secs` (two hours by default) is passed over. An iCloud3 Stationary
Zone (`StatZon1`: the circle iCloud3 draws round a phone that has stopped
somewhere, so it can poll it less often) is a polling device, not a place, so a
tracker sitting in one reads `away` here and `not_home` on the person's tracker,
with the coordinates kept.

A tracker with its own `last_seen` attribute (Life360, Google Maps) is dated by
that when it is older than Home Assistant's time for the tracker. A restart
re-stamps every restored entity as fresh, so a tracker that is frozen and has no
`last_seen` of its own looks alive for `gps_stale_secs` after each restart. Put
the source you trust most first.

A dog with a GPS tracker that says home while unheard reads Outside (see
[Positioning](https://github.com/davidcoulson/pitterpatter/blob/main/docs/positioning.md)).

### Leaving sooner

Not heard for a couple of minutes, a person is held in the last place they were
put: they have not left the house. That hold ends early in two cases.

**GPS has seen them go.** A fix made since the last sighting, outside the home
zone and at least `gps_leave_m` (200 m) from home after taking off its accuracy,
ends the hold at once, and the person is `away` now rather than when
`away_after_secs` runs out. The departure is stamped at the last sighting.

- Any of their GPS sources can see it: the first in their order is read, unless
  another has a fix from since that sighting that shows the departure while the
  first still has them at or by the house.
- Between gone and home the newer fix wins: a fix in the home zone as new or
  newer, from either source, ends the departure.
- A source that goes unavailable keeps its last fix for `gps_stale_secs` after
  its last report. Dropping out is no news, so a departure it saw still stands,
  and the person does not return to their last room meanwhile. That kept fix
  counts only if it was made since they were last heard, whichever way it points:
  a tracker that drops out on a "home" from before then keeps nobody home.
  `gps_ignored` still names it (`unavailable; last fix kept`), and once the kept
  fix runs out the sources that are left speak again.
- PitterPatter times each fix itself, from when a source's zone or coordinates change.
  A restart, a battery level or a tracker coming back from unavailable with the
  fix it had is no news, and a source counts this way only once it has moved
  since Home Assistant started. The time is that of the first update PitterPatter sees
  the new fix in, so another update in between (a battery level) dates it a few
  seconds late.
- Another source is only read this way once PitterPatter has lost the person. With one
  of their things still heard in the house (a watch left at home), or for someone
  with GPS sources and no things, the first source alone speaks.

**Their phone joins another Wi-Fi network** (needs
[PitterPatter: Wi-Fi](https://github.com/davidcoulson/pitterpatter-wifi) too). A network the
house does not broadcast (the Companion app's Wi-Fi network sensor, `_ssid` on
iOS, `_wifi_connection` on Android) joined since the sighting is a departure,
however close GPS puts it: the neighbour's guest network counts. The house's
networks are the ones the router's clients are on; with no router integration this
says nothing, nor when the phone is on no network (cellular).

### Asking the phone

So that the phone reports promptly, the moment a person goes quiet
(`stale_after_secs`, two minutes) PitterPatter asks their Home Assistant companion
app (`notify.mobile_app_<device>`) for a fresh location, once per quiet spell.
Every Companion app phone among their GPS sources is asked. It is skipped when
`gps_leave_m` is 0, and when GPS already shows them gone.

## Events

For a trigger that needs no state to compare:

| Event | Fired when | Data |
|---|---|---|
| `pitterpatter_person_arrived` | a person's tracker goes from away to home | `person`, `source` (`ble`, `wifi` or `gps`), `time`, `people_home` |
| `pitterpatter_person_left` | a person's tracker goes from home to away | `person`, `source` (what last had them home), `time`, `people_home` |
| `pitterpatter_person_room_changed` | a person moves from one room to another while home (not on arriving or leaving); the new room has to hold for two updates in a row | `person`, `from_room`, `from_floor`, `room`, `floor` |
| `pitterpatter_first_arrived` | an arrival into a house with nobody home | `person`, `source`, `time` |
| `pitterpatter_everyone_left` | a departure leaves nobody home | `person` (the last to leave), `source`, `time` |

`time` is the tracker's `arrived_at` or `departed_at`, and `people_home` is who
is home after the change. "Everyone" is whoever was home: someone away for the
term does not hold `pitterpatter_everyone_left` up. Pets make no events, and neither
does a person just added. In the first five minutes after a restart or reload,
while the GPS and Wi-Fi trackers load, only an arrival on BLE or GPS fires (so
the garage still opens). Departures and Wi-Fi arrivals wait, and one that
happened across the restart fires once that time has passed. A room change
across a restart, or within those five minutes, is never told.

```yaml
triggers:
  - trigger: event
    event_type: pitterpatter_person_arrived
    event_data:
      person: person.alex
```

PitterPatter's own events, for rooms and the layout, are in
[Events](https://github.com/davidcoulson/pitterpatter/blob/main/docs/automation.md#events).

## Slept In

`sensor.<person>_pitterpatter_person_sleep`, one for each person,
named "Slept In", is the room they spent most of the night in, 22:00 to 06:00 by
default (`sleep_start_hour`, `sleep_end_hour`; equal hours switch it off). It
reads `unknown` when there was no such room.

| Attribute | Value |
|---|---|
| `minutes` | the time in each room ("Bedroom (Second Floor)") |
| `floor` | the floor of the winning room |
| `night` | the date the night began |
| `tonight` | `true` while it is still counting |

It keeps last night's answer through the day and starts again at 22:00.

A pet has none here: [PitterPatter: Pets](https://github.com/davidcoulson/pitterpatter-pets)
makes it. Pets' sensors that an earlier version of this add-on made stay listed as
no longer provided until you install that one, which takes them over with their names and
history, or delete them. An owner that changes from pet to person, or back, keeps
the sensor when both add-ons are there: it moves to the other within a minute and its
entity id follows, unless you renamed it. A pet that becomes a person may read `unknown`
until the next night.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `gps_stale_secs` | 7200 | A GPS source that has not reported for this long is passed over. Range 60 to 604800 |
| `gps_leave_m` | 200 | A person gone quiet is held in their last room until `away_after_secs` runs out, unless a GPS fix made since the last sighting (see [Leaving sooner](#leaving-sooner)) puts them outside the home zone and at least this far from home (past its own accuracy), when they are away now. With PitterPatter: Wi-Fi, the same fix, made more than 10 s after the access point last heard their phone, overrules a Wi-Fi tracker that still reads home. 0 turns both off. Range 0 to 100000 |
| `zone_agree_secs` | 4 | A phone or watch whose fix is in another room, with the nearest proxy it hears in that same room, for this long, moves at once: no smoothing, dwell or lock to wait out. Lower is quicker and bounces more. 0 turns it off. Range 0 to 600 |
| `floor_companion_secs` | 0 (off) | A phone or watch still this long keeps its floor against a lead under the margin while its owner's other phone or watch is on that floor with no floor leading it. A lead over the margin still wins after the dwell. Needs `zone_hysteresis` on (the stillness clock lives there). Range 0 to 3600 |
| `sleep_start_hour` | 22 | The night Slept In counts starts at this local hour. Range 0 to 24 |
| `sleep_end_hour` | 6 | And ends at this one (it may wrap past midnight). Range 0 to 24 |

These can be changed on the Tuning page or with the `pitterpatter.set_tuning` action
(the two sleep hours are there as *Slept In: night starts* and *night ends*). The other settings
named above are [PitterPatter's
own](https://github.com/davidcoulson/pitterpatter/blob/main/docs/tuning.md#tuning-reference).

## Commands

`pitterpatter/person/trackers/set` over Home Assistant's websocket (admins; `person`,
`trackers`, at most 20) sets a person's GPS sources.

## While it is not loaded

No events are told and the Slept In sensors are unavailable. Who arrived or left
in the meantime is told when it is back within five minutes, and never after a
longer time. Someone placed by GPS alone reads away on their tracker after those
five minutes, or at once if Home Assistant was restarted. A room change in the
meantime is never told, and one that falls in the moment of a reload may be
missed too.

## Removing

Delete the **PitterPatter: People** entry under Settings > Devices & services, then
remove the download in the Marketplace. The events, GPS and Slept In end with it:
Bluetooth and Wi-Fi alone then say who is home. The picked trackers, the settings
and the nights stay stored, and are used again if you add it again.

## Problems and source

Report problems at [PitterPatter's issues](https://github.com/davidcoulson/pitterpatter/issues).
This repository is built from `addons/pitterpatter_people` in
[PitterPatter's](https://github.com/davidcoulson/pitterpatter), so send changes there.
