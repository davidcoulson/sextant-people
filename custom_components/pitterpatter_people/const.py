"""Names and versions; imports nothing, so the config flow loads quickly."""
DOMAIN = "pitterpatter_people"

# The integration this one adds to, and the oldest release and the interface versions (its api.py) it works with.
PARENT = "pitterpatter"
PARENT_NAME = "PitterPatter"
PARENT_URL = "https://github.com/davidcoulson/pitterpatter"
# shortcut: a guess at the release that brings the interface link.py names; set it to that release before publishing.
MIN_PITTERPATTER = "2026.12.29.1"
INTERFACES = (1,)
# As the core has them (ws.py, and the unique ids in its sensor.py).
MAX_PERSON_TRACKERS = 20
SLEEP = "pitterpatter_person_sleep"
# Whose "Slept In" sensors are made here (sensor.py), and who makes the others.
PETS, OTHER = False, "pitterpatter_pets"


def sleep_entity_id(slug: str, is_pet: bool) -> str:
    return f"sensor.{slug}_pitterpatter_{'pet' if is_pet else 'person'}_sleep"
