"""Taking the "Slept In" sensors over from PitterPatter; sleep.py gives them back.

Their registry entries are moved, never made again: the entity ids, their history and the user's own changes hang on them.
"""
from . import link
from .const import DOMAIN, PARENT, SLEEP, sleep_entity_id
from .sleep import move, registered


async def take_over(hass, entry) -> None:
    """Make PitterPatter's sensors this entry's, before its own are added: those then find their old entries.
    A pet's stays for PitterPatter: Pets."""
    if theirs := [found for found in registered(hass, PARENT)
                  if found.entity_id != sleep_entity_id(found.unique_id.removeprefix(f"{SLEEP}_"), True)]:
        # First: the registry refuses to move an entity that is loaded. PitterPatter knows them by the ids it gave them.
        slugs = [found.unique_id.removeprefix(f"{SLEEP}_") for found in theirs]
        await link.api().release_entities([sleep_entity_id(slug, is_pet) for slug in slugs for is_pet in (False, True)])
        move(hass, theirs, DOMAIN, entry.entry_id)
