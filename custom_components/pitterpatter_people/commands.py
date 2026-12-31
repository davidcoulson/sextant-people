"""The websocket command. PitterPatter keeps its schema and the admin check; this does the work.
A ValueError is a refusal: PitterPatter sends it to the caller."""
from . import link
from .const import DOMAIN, MAX_PERSON_TRACKERS


async def trackers_set(hass, msg) -> dict:
    """A person's GPS trackers, in the order they are tried when PitterPatter has lost them."""
    person = str(msg["person"])
    if not person.startswith("person."):
        raise ValueError("person must be a person.* entity")
    trackers = list(dict.fromkeys(t for t in msg["trackers"] if isinstance(t, str) and t.startswith("device_tracker.")))
    if len(trackers) > MAX_PERSON_TRACKERS:
        # Each is tried in turn and listed on the person's sensor: hundreds would overrun its attributes.
        raise ValueError(f"At most {MAX_PERSON_TRACKERS} trackers per person")
    if (pitterpatter := link.api()) is None:
        raise ValueError("PitterPatter is not running")
    asked = []

    def change(sections) -> None:
        asked.append(person)
        table = sections.setdefault("person_trackers", {})
        if trackers:
            table[person] = trackers
        else:
            table.pop(person, None)
        if not table:
            del sections["person_trackers"]

    try:
        await pitterpatter.edit_sections(DOMAIN, change)
    except ValueError as err:
        if asked:
            raise
        raise ValueError("No layout yet") from err   # the one refusal before it asks
    return {"person": person, "trackers": trackers}
