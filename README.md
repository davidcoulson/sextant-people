# Sextant: People

Tells when people and pets come, leave and change rooms, for
[Sextant](https://github.com/davidcoulson/sextant), which shows where people,
pets and things are, in Home Assistant.

- **Events:** `sextant_person_arrived`, `sextant_person_left`,
  `sextant_first_arrived`, `sextant_everyone_left` and
  `sextant_person_room_changed`, for your automations.
- **GPS:** a person whom Bluetooth and Wi-Fi have lost is placed by the GPS
  trackers picked for them on the Things page, and their phone is asked where it
  is when they go quiet.
- **Slept In:** a sensor for each person and pet, with the room they spent most
  of the night in.

## What it needs

- Sextant 2026.12.29.1 or later, installed and set up. If it is missing or too
  old, Sextant: People waits and Repairs says what to do.
- Home Assistant 2026.10.0 or later.

## Install

1. In the Home Assistant Marketplace, add
   `https://github.com/davidcoulson/sextant-people` as a custom repository of the
   type Integration, and download it.
2. Restart Home Assistant.
3. Under Settings > Devices & services, add **Sextant: People**. There is nothing
   to fill in.
4. Refresh the browser.

The picked trackers, the settings and the nights so far are the ones Sextant
already has. The Slept In sensors move over with their names and history.

## While it is not loaded

No events are told and the Slept In sensors are unavailable. Who arrived or left
in the meantime is told when it is back within five minutes, and never after a
longer time. Someone placed by GPS alone reads away on their tracker after those
five minutes, or at once if Home Assistant was restarted. A room change in the
meantime is never told, nor may one be that falls in the moment of a reload.

## Removing

Delete the **Sextant: People** entry under Settings > Devices & services, then
remove the download in the Marketplace. Sextant then does this work itself again,
with the same sensors. A later Sextant release will take its own part out; from
then on, removing this add-on ends it. The stored settings stay.

## Problems and source

Report problems at [Sextant's issues](https://github.com/davidcoulson/sextant/issues).
This repository is built from `addons/sextant_people` in
[Sextant's](https://github.com/davidcoulson/sextant), so send changes there.
