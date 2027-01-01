"""The "Slept In" sensors: one for each owner of this add-on's kind (const.PETS), on the device PitterPatter has for them.

The same file in PitterPatter: People and PitterPatter: Pets."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.restore_state import RestoreEntity

from . import _parent_entries, engine, link
from .const import DOMAIN, OTHER, PARENT, PETS, SLEEP, sleep_entity_id
from .sleep import registered

PARALLEL_UPDATES = 0  # nothing here is polled

_ATTRIBUTES = ("night", "floor", "tonight", "minutes")


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Nothing yet: the first cycle says who there is. entry.runtime_data says that this did not fail (__init__.py)."""
    nights = engine.nights = Nights(hass, entry.entry_id, async_add_entities)
    hass.data[f"{DOMAIN}_sensors"] = nights.sensors   # for the other add-on (_take), and a removal after an unload that failed
    entry.runtime_data = "ready"


@callback
def _device(hass, slug):
    registry = dr.async_get(hass)
    return next((found for parent in _parent_entries(hass)
                 if (found := registry.async_get_device_by_identifier((PARENT, f"person_{slug}"), parent.entry_id))), None)


class Nights:
    """What the engine tells of the night, put on the sensors."""

    def __init__(self, hass, entry_id, add) -> None:
        self._hass, self._entry_id, self._add = hass, entry_id, add
        self._owners = None
        self.sensors = {}   # slug -> its sensor

    @callback
    def owners(self, by_person) -> None:
        """Someone who owns nothing any more loses the sensor, and the device if nothing else is on it."""
        owning = {person.split(".", 1)[1] for person in by_person}
        if self._owners == owning:
            return
        registry = er.async_get(self._hass)
        for entry in registered(self._hass, DOMAIN):
            slug = entry.unique_id.removeprefix(f"{SLEEP}_")
            if slug in owning:
                continue
            self.sensors.pop(slug, None)
            registry.async_remove(entry.entity_id)   # Home Assistant takes the entity off with it
            device = _device(self._hass, slug)
            if device is not None and not any(e.device_id == device.id for e in registry.entities.values()):
                dr.async_get(self._hass).async_remove_device(device.id)
        self._owners = owning   # last: a removal that failed is tried again

    @callback
    def leave(self, persons) -> None:
        """Theirs is the other add-on's now, which takes the entry over. Without that add-on the entry waits."""
        for person in persons:
            self._unload(self.sensors, person.split(".", 1)[1])

    @callback
    def show(self, person, state, attributes) -> None:
        slug = person.split(".", 1)[1]
        new = (sensor := self.sensors.get(slug)) is None
        if new:
            if (device := _device(self._hass, slug)) is None or not self._take(slug):
                return   # PitterPatter makes the device with its own sensors of theirs: a later cycle finds it
            known = link.state(self._hass, person)
            sensor = SleptInSensor(slug, (known.attributes.get("friendly_name") if known else None) or slug)
            # Not device_info: a device belongs to one config entry, so that would make a second one.
            sensor.device_entry = device
        sensor.show(state, attributes)
        if new:
            self.sensors[slug] = sensor
            self._add([sensor])

    @callback
    def _unload(self, sensors, slug) -> None:
        sensor = sensors.pop(slug, None)
        if sensor is not None and sensor.hass is not None:   # one disabled was never added
            self._hass.async_create_task(sensor.async_remove())

    @callback
    def _take(self, slug) -> bool:
        """Make the old entry this add-on's, with its id, history and the user's changes, whoever has it. False: not yet."""
        registry, unique_id = er.async_get(self._hass), f"{SLEEP}_{slug}"
        self._unload(self._hass.data.get(f"{OTHER}_sensors") or {}, slug)   # was of the other kind, or that add-on is older
        # shortcut: a pet made a person (or back) while the other add-on is from before this hand-over gets a second entry
        # there, and the first stays; merge the two if that is ever met. docs/install.md says to update all three first.
        for platform in (OTHER, PARENT):
            if registry.async_get_entity_id("sensor", DOMAIN, unique_id):
                break
            if found := registry.async_get_entity_id("sensor", platform, unique_id):
                try:
                    registry.async_update_entity_platform(found, DOMAIN, new_config_entry_id=self._entry_id)
                except ValueError:
                    return False   # still loaded: the next cycle
        old = sleep_entity_id(slug, not PETS)
        if registry.async_get_entity_id("sensor", DOMAIN, unique_id) == old:   # one the user renamed stays
            try:
                registry.async_update_entity(old, new_entity_id=sleep_entity_id(slug, PETS))
            except ValueError:
                pass   # the id is taken
        return True


class SleptInSensor(SensorEntity, RestoreEntity):
    """The room they spent most of the night in (sleep.sleep_state)."""

    _attr_should_poll = False

    def __init__(self, slug, name) -> None:
        self.entity_id = sleep_entity_id(slug, PETS)
        self._attr_unique_id = f"{SLEEP}_{slug}"
        self._attr_name = f"{name} Slept In"
        self._attr_native_value, self._attr_extra_state_attributes = "unknown", {}
        self._told = self._added = False

    @callback
    def show(self, state, attributes) -> None:
        if attributes["night"] is None:
            return   # no night is known: what was recorded last stands
        if self._told and (state, attributes) == (self._attr_native_value, self._attr_extra_state_attributes):
            return
        self._told = True
        self._attr_native_value, self._attr_extra_state_attributes = state, attributes
        if self._added:   # else Home Assistant writes it once it is; one disabled never is
            self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._added = True
        if self._told:
            return   # by the cycle that made it
        last = await self.async_get_last_state()
        if last is not None and last.state not in ("unknown", "unavailable"):
            self._attr_native_value = last.state
            self._attr_extra_state_attributes = {key: last.attributes[key] for key in _ATTRIBUTES if key in last.attributes}
            self._attr_extra_state_attributes["tonight"] = False   # or the night would be known
