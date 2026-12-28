"""Names and versions; imports nothing, so the config flow loads quickly."""
DOMAIN = "sextant_people"

# The integration this one adds to, and the oldest release and the interface versions (its api.py) it works with.
PARENT = "sextant"
PARENT_NAME = "Sextant"
PARENT_URL = "https://github.com/davidcoulson/sextant"
# shortcut: a guess at the release that brings the interface link.py names; set it to that release before publishing.
MIN_SEXTANT = "2026.12.29.1"
INTERFACES = (1,)
# As the core has them (ws.py, and the unique ids in its sensor.py).
MAX_PERSON_TRACKERS = 20
SLEEP = "sextant_person_sleep"


def sleep_entity_id(slug: str, is_pet: bool) -> str:
    return f"sensor.{slug}_sextant_{'pet' if is_pet else 'person'}_sleep"
