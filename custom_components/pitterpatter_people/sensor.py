"""The "Slept In" sensors: one for each owner, pets included, on the device PitterPatter has for them."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.restore_state import RestoreEntity

from . import _parent_entries, engine, handover, link
from .const import DOMAIN, PARENT, SLEEP, sleep_entity_id

PARALLEL_UPDATES = 0  # nothing here is polled

_ATTRIBUTES = ("night", "floor", "tonight", "minutes")


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Nothing yet: the first cycle says who there is. entry.runtime_data says that this did not fail (__init__.py)."""
    nights = engine.nights = Nights(hass, async_add_entities)
    hass.data[f"{DOMAIN}_sensors"] = nights.sensors   # for a removal after an unload that failed (__init__.py)
    entry.runtime_data = "ready"


@callback
def _device(hass, slug):
    registry = dr.async_get(hass)
    return next((found for parent in _parent_entries(hass)
                 if (found := registry.async_get_device_by_identifier((PARENT, f"person_{slug}"), parent.entry_id))), None)


class Nights:
    """What the engine tells of the night, put on the sensors."""

    def __init__(self, hass, add) -> None:
        self._hass, self._add = hass, add
        self._owners, self._pets = None, {}
        self.sensors = {}   # slug -> its sensor

    @callback
    def owners(self, by_person) -> None:
        """Someone who owns nothing any more loses the sensor, and the device if nothing else is on it."""
        owning = {person.split(".", 1)[1] for person in by_person}
        if self._owners == owning:
            return
        registry = er.async_get(self._hass)
        for entry in handover.registered(self._hass, DOMAIN):
            slug = entry.unique_id.removeprefix(f"{SLEEP}_")
            if slug in owning:
                continue
            self.sensors.pop(slug, None)
            self._pets.pop(slug, None)
            registry.async_remove(entry.entity_id)   # Home Assistant takes the entity off with it
            device = _device(self._hass, slug)
            if device is not None and not any(e.device_id == device.id for e in registry.entities.values()):
                dr.async_get(self._hass).async_remove_device(device.id)
        self._owners = owning   # last: a removal that failed is tried again

    @callback
    def show(self, person, is_pet, state, attributes) -> None:
        slug = person.split(".", 1)[1]
        new = (sensor := self.sensors.get(slug)) is None
        if new:
            if (device := _device(self._hass, slug)) is None:
                return   # PitterPatter makes it with its own sensors of theirs: a later cycle finds it
            known = link.state(self._hass, person)
            sensor = SleptInSensor(slug, (known.attributes.get("friendly_name") if known else None) or slug, is_pet)
            # Not device_info: a device belongs to one config entry, so that would make a second one.
            sensor.device_entry = device
        if self._pets.get(slug) != is_pet:
            self._pets[slug] = is_pet
            self._name_for(slug, is_pet)
        sensor.show(state, attributes)
        if new:
            self.sensors[slug] = sensor
            self._add([sensor])

    @callback
    def _name_for(self, slug, is_pet) -> None:
        """Was a person's, now a pet's (or back): same sensor, new id. One the user renamed stays."""
        registry = er.async_get(self._hass)
        old = sleep_entity_id(slug, not is_pet)
        if registry.async_get_entity_id("sensor", DOMAIN, f"{SLEEP}_{slug}") == old:
            try:
                registry.async_update_entity(old, new_entity_id=sleep_entity_id(slug, is_pet))
            except ValueError:
                pass   # the id is taken


class SleptInSensor(SensorEntity, RestoreEntity):
    """The room they spent most of the night in (people.sleep_state)."""

    _attr_should_poll = False

    def __init__(self, slug, name, is_pet) -> None:
        self.entity_id = sleep_entity_id(slug, is_pet)
        self._attr_unique_id = f"{SLEEP}_{slug}"
        self._attr_name = f"{name} Slept In"
        self._attr_native_value, self._attr_extra_state_attributes = "unknown", {}
        self._told = self._added = False

    @callback
    def show(self, state, attributes) -> None:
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
