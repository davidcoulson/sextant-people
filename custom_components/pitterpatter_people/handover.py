"""Taking the "Slept In" sensors over from PitterPatter, and giving them back.

Their registry entries are moved, never made again: the entity ids, their history and the user's own changes hang on them.
"""
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from . import link
from .const import DOMAIN, PARENT, SLEEP, sleep_entity_id


@callback
def registered(hass, platform: str) -> list:
    """This integration's entries of the sensors, whatever the user renamed them to."""
    return [entry for entry in er.async_get(hass).entities.values()
            if entry.platform == platform and isinstance(entry.unique_id, str) and entry.unique_id.startswith(f"{SLEEP}_")]


@callback
def _move(hass, entries, new: str, entry_id: str) -> None:
    """Each is tried; then the first error is raised."""
    error = None
    for entry in entries:
        try:
            er.async_get(hass).async_update_entity_platform(entry.entity_id, new, new_config_entry_id=entry_id)
        except Exception as err:  # noqa: BLE001 - raised below
            error = error or err
    if error is not None:
        raise error


async def take_over(hass, entry) -> None:
    """Make PitterPatter's sensors this entry's, before its own are added: those then find their old entries."""
    if theirs := registered(hass, PARENT):
        # First: the registry refuses to move an entity that is loaded. PitterPatter knows them by the ids it gave them.
        slugs = [found.unique_id.removeprefix(f"{SLEEP}_") for found in theirs]
        await link.api().release_entities([sleep_entity_id(slug, is_pet) for slug in slugs for is_pet in (False, True)])
        _move(hass, theirs, DOMAIN, entry.entry_id)


@callback
def give_back(hass) -> None:
    """Make them PitterPatter's again. It hears of this entry's removal by itself, and then makes the sensors."""
    # Without a PitterPatter entry they stay, and Home Assistant deletes them with this one's.
    for parent in hass.config_entries.async_entries(PARENT)[:1]:
        _move(hass, registered(hass, DOMAIN), PARENT, parent.entry_id)
