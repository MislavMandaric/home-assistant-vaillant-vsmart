"""Binary sensors for Saunier Duval Isofast diagnostics."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .entity import VaillantCoordinator


DIAGNOSTIC_SENSORS = {
    "boiler_error": ("Défaut chaudière", BinarySensorDeviceClass.PROBLEM),
    "ebus_error": ("Erreur eBUS", BinarySensorDeviceClass.PROBLEM),
    "maintenance_status": ("Maintenance nécessaire", BinarySensorDeviceClass.PROBLEM),
    "refill_water": ("Remplissage d'eau nécessaire", BinarySensorDeviceClass.PROBLEM),
    "emf_avail": ("Mesure énergétique disponible", None),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up boiler diagnostic sensors."""

    # Coordinateur principal : 5 minutes
    coordinator = hass.data[DOMAIN][entry.entry_id]

    # Coordinateur diagnostic : 60 secondes
    diagnostic_coordinator = hass.data[DOMAIN][
        f"{entry.entry_id}_diagnostic"
    ]

    entities = [
        IsofastDiagnosticSensor(
            diagnostic_coordinator,
            device_id,
            key
        )
        for device_id in coordinator.data.devices
        for key in DIAGNOSTIC_SENSORS
    ]

    async_add_entities(entities)


class IsofastDiagnosticSensor(CoordinatorEntity, BinarySensorEntity):
    """Represent a boiler diagnostic indicator."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device_id: str, key: str):
        super().__init__(coordinator)

        self._device_id = device_id
        self._key = key

        name, device_class = DIAGNOSTIC_SENSORS[key]

        self._attr_name = name
        self._attr_device_class = device_class
        self._attr_unique_id = f"{device_id}_isofast_{key}"

    @property
    def device_info(self):
        """Associate the sensor with the Isofast boiler."""

        return {
            "identifiers": {(DOMAIN, f"{self._device_id}_isofast")},
            "name": "Saunier Duval Isofast",
            "manufacturer": "Saunier Duval",
            "model": "Isofast",
        }

    @property
    def is_on(self) -> bool | None:
        """Return the diagnostic state."""

        diagnostics = self.coordinator.data.get(
            self._device_id
        )

        if diagnostics is None:
            return None

        ebus_status = diagnostics.get("ebus_status")

        if not isinstance(ebus_status, dict):
            return None

        value = ebus_status.get(self._key)

        if not isinstance(value, bool):
            return None

        return value