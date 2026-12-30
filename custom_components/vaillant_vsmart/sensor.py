"""The Vaillant vSMART climate platform."""
from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfTime, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SUPPORTED_ENERGY_MEASUREMENT_TYPES, SUPPORTED_DURATION_MEASUREMENT_TYPES
from .entity import VaillantCoordinator, VaillantDeviceEntity, VaillantModuleEntity, VaillantMeasurementEntity

_LOGGER: logging.Logger = logging.getLogger(__package__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_devices: AddEntitiesCallback,
):
    """Set up Vaillant vSMART from a config entry."""

    coordinator: VaillantCoordinator = hass.data[DOMAIN][entry.entry_id]

    diagnostic_coordinator = hass.data[DOMAIN][
    f"{entry.entry_id}_diagnostic"
]

    # Existing temperature sensors
    new_devices = [
        VaillantTemperatureSensor(coordinator, device.id)
        for device in coordinator.data.devices.values()
    ] + [
        # Existing battery sensors
        VaillantBatterySensor(coordinator, device.id, module.id)
        for device in coordinator.data.devices.values()
        for module in device.modules
    ] + [
        # Existing energy sensors
        VaillantEnergySensor(
            coordinator, device.id, module.id, measurement_type
        )
        for device in coordinator.data.devices.values()
        for module in device.modules
        for measurement_type in SUPPORTED_ENERGY_MEASUREMENT_TYPES
    ] + [
        # Existing duration sensors
        VaillantDurationSensor(
            coordinator, device.id, module.id, measurement_type
        )
        for device in coordinator.data.devices.values()
        for module in device.modules
        for measurement_type in SUPPORTED_DURATION_MEASUREMENT_TYPES
    ] + [
        # New Isofast general sensors
        IsofastGeneralSensor(
            coordinator,
            device.id,
            key,
            diagnostic_coordinator=diagnostic_coordinator,
        )
        for device in coordinator.data.devices.values()
        for key in IsofastGeneralSensor.SENSORS
    ] + [
        # Isofast energy consumption sensors
        IsofastEnergySensor(
            coordinator, device.id, module.id, measurement_type
        )
        for device in coordinator.data.devices.values()
        for module in device.modules
        for measurement_type in SUPPORTED_ENERGY_MEASUREMENT_TYPES
    ] + [
        # Isofast boiler operating duration
        IsofastDurationSensor(
            coordinator, device.id, module.id, measurement_type
        )
        for device in coordinator.data.devices.values()
        for module in device.modules
        for measurement_type in SUPPORTED_DURATION_MEASUREMENT_TYPES
    ]

    async_add_devices(new_devices)


class VaillantTemperatureSensor(VaillantDeviceEntity, SensorEntity):
    """Vaillant vSMART Sensor."""

    @property
    def translation_key(self):
        """Return the translation key to translate the entity's name and states."""

        return "outdoor_temperature"

    @property
    def entity_category(self) -> EntityCategory:
        """Return entity category for this sensor."""

        return EntityCategory.DIAGNOSTIC

    @property
    def device_class(self) -> SensorDeviceClass:
        """Return device class for this sensor."""

        return SensorDeviceClass.TEMPERATURE

    @property
    def state_class(self) -> SensorStateClass:
        """Return state class for this sensor."""

        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float:
        """Return current value of temperature level."""

        return self._device.outdoor_temperature.te

    @property
    def native_unit_of_measurement(self) -> str:
        """Return unit of measurement for the temperature level."""

        return UnitOfTemperature.CELSIUS


class VaillantBatterySensor(VaillantModuleEntity, SensorEntity):
    """Vaillant vSMART Sensor."""

    @property
    def entity_category(self) -> EntityCategory:
        """Return entity category for this sensor."""

        return EntityCategory.DIAGNOSTIC

    @property
    def device_class(self) -> SensorDeviceClass:
        """Return device class for this sensor."""

        return SensorDeviceClass.BATTERY

    @property
    def state_class(self) -> SensorStateClass:
        """Return state class for this sensor."""

        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int:
        """Return current value of battery level."""

        return self._module.battery_percent

    @property
    def native_unit_of_measurement(self) -> str:
        """Return unit of measurement for the battery level."""

        return PERCENTAGE


class VaillantEnergySensor(VaillantMeasurementEntity, SensorEntity):
    """Vaillant vSMART Energy Sensor."""

    @property
    def translation_key(self):
        """Return the translation key to translate the entity's name and states."""

        return self._measurement_type.value

    @property
    def entity_category(self) -> EntityCategory:
        """Return entity category for this sensor."""

        return EntityCategory.DIAGNOSTIC

    @property
    def device_class(self) -> SensorDeviceClass:
        """Return device class for this sensor."""

        return SensorDeviceClass.ENERGY

    @property
    def state_class(self) -> SensorStateClass:
        """Return state class for this sensor."""

        return SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self) -> float:
        """Return current value of energy level."""

        if self._measurement is None:
            return 0

        return self._measurement.value[-1]

    @property
    def native_unit_of_measurement(self) -> str:
        """Return unit of measurement for the energy level."""

        return UnitOfEnergy.WATT_HOUR


class VaillantDurationSensor(VaillantMeasurementEntity, SensorEntity):
    """Vaillant vSMART Duration Sensor."""

    @property
    def translation_key(self):
        """Return the translation key to translate the entity's name and states."""

        return self._measurement_type.value

    @property
    def entity_category(self) -> EntityCategory:
        """Return entity category for this sensor."""

        return EntityCategory.DIAGNOSTIC

    @property
    def device_class(self) -> SensorDeviceClass:
        """Return device class for this sensor."""

        return SensorDeviceClass.DURATION

    @property
    def state_class(self) -> SensorStateClass:
        """Return state class for this sensor."""

        return SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self) -> float:
        """Return current value of duration."""

        if self._measurement is None:
            return 0

        return self._measurement.value[-1]

    @property
    def native_unit_of_measurement(self) -> str:
        """Return unit of measurement for the duration."""

        return UnitOfTime.SECONDS

class IsofastGeneralSensor(CoordinatorEntity, SensorEntity):
    """General information about the Isofast boiler."""

    _attr_has_entity_name = True

    SENSORS = {
        "wifi_status": "Qualité Wi-Fi",
        "firmware": "Version firmware",
        "system_mode": "Mode de fonctionnement",
        "boiler_error": "Défauts détaillés",
        "outdoor_temperature": "Température extérieure",
    }

    def __init__(
        self,
        coordinator,
        device_id: str,
        key: str,
        diagnostic_coordinator=None,
    ):
        selected_coordinator = (
            diagnostic_coordinator
            if key == "boiler_error" and diagnostic_coordinator is not None
            else coordinator
        )

        super().__init__(selected_coordinator)

        self._device_id = device_id
        self._key = key

        self._attr_name = self.SENSORS[key]
        self._attr_unique_id = f"{device_id}_isofast_{key}"

        if key == "outdoor_temperature":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT

        elif key == "wifi_status":
            self._attr_native_unit_of_measurement = PERCENTAGE

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, f"{self._device_id}_isofast")},
            "name": "Saunier Duval Isofast",
            "manufacturer": "Saunier Duval",
            "model": "Isofast",
        }

    @property
    def native_value(self):
        if self._key == "boiler_error":
            diagnostics = self.coordinator.data.get(self._device_id) or {}
        else:
            diagnostics = (
                self.coordinator.data.diagnostics.get(self._device_id) or {}
            )

        if self._key == "outdoor_temperature":
            device = self.coordinator.data.devices.get(self._device_id)

            if device is None:
                return None

            outdoor = getattr(device, "outdoor_temperature", None)

            if outdoor is None:
                return None

            return getattr(outdoor, "te", None)


        value = diagnostics.get(self._key)

        if self._key == "boiler_error":
            if value is None:
                return None

            if isinstance(value, list):
                return "Aucun défaut" if not value else f"{len(value)} défaut(s)"

            return str(value)

        if hasattr(value, "value"):
            return str(value.value)

        return value

    @property
    def extra_state_attributes(self):
        """Return detailed boiler errors."""

        if self._key != "boiler_error":
            return None

        diagnostics = self.coordinator.data.get(
            self._device_id
        ) or {}

        return {
            "details": diagnostics.get("boiler_error")
        }


class IsofastEnergySensor(VaillantEnergySensor):
    """Duplicate an existing energy sensor on the Isofast device."""

    @property
    def unique_id(self) -> str:
        return f"{self._module.id}_isofast_{self._measurement_type.value}"

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, f"{self._device_id}_isofast")},
            "name": "Saunier Duval Isofast",
            "manufacturer": "Saunier Duval",
            "model": "Isofast",
        }


class IsofastDurationSensor(VaillantDurationSensor):
    """Duplicate an existing duration sensor on the Isofast device."""

    @property
    def unique_id(self) -> str:
        return f"{self._module.id}_isofast_{self._measurement_type.value}"

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, f"{self._device_id}_isofast")},
            "name": "Saunier Duval Isofast",
            "manufacturer": "Saunier Duval",
            "model": "Isofast",
        }
