"""The only module that reaches Sextant: hass.data["sextant"]["api"], fetched anew at every use, so a reload of
Sextant's code never leaves this holding the old one."""

# What the api must have for this add-on to run.
NEEDS = ("tuning", "state", "tap", "edit_sections", "register_hook", "register_tuning", "register_command", "release_entities")

_hass = None


def bind(hass) -> None:
    global _hass
    _hass = hass


def api():
    """Sextant's interface while it is set up, else None."""
    return ((_hass.data.get("sextant") if _hass is not None else None) or {}).get("api")


def ready(found) -> bool:
    return all(callable(getattr(found, name, None)) for name in NEEDS)


def tuning(layout, name):
    """The setting as the stored layout has it: ``layout`` is what the core's code read it from, and has none here."""
    return api().tuning(name)


def state(hass, entity_id):
    return api().state(entity_id)


def reads(name, **how):
    """Sextant's recorder tap around a read of this add-on's, under the name the core's group had."""
    def wrap(fn):
        def call(*args):
            return api().tap("reads", name, fn, **how)(*args)
        return call
    return wrap
