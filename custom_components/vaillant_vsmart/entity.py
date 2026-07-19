"""Vaillant vSMART entity classes."""
from datetime import timedelta, datetime
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from vaillant_netatmo_api import (
    ApiException,
    Home,
    Room,
    Device,
    Module,
    Program,
    ThermostatClient,
    RequestUnauthorizedException,
    MeasurementScale,
    MeasurementItem,
    MeasurementType,
)

from .const import DOMAIN, SUPPORTED_ENERGY_MEASUREMENT_TYPES, SUPPORTED_DURATION_MEASUREMENT_TYPES

UPDATE_INTERVAL = timedelta(minutes=5)

_LOGGER: logging.Logger = logging.getLogger(__package__)


def _format_homes(homes: dict[str, Home]) -> str:
    return ", ".join(f"{home.id} ({home.name})" for home in homes.values())


def _select_home(data: "VaillantData", selected_home_id: str | None) -> Home:
    if selected_home_id:
        configured = data.homes.get(selected_home_id)
        if configured is not None:
            return configured

        raise HomeAssistantError(
            f"Configured home_id '{selected_home_id}' was not found. "
            f"Available homes: {_format_homes(data.homes)}"
        )

    if len(data.homes) == 1:
        return next(iter(data.homes.values()))

    if len(data.homes) == 0:
        raise HomeAssistantError("No homes returned by the Vaillant API.")

    raise HomeAssistantError(
        "Multiple homes detected. Configure home_id in Vaillant vSMART options. "
        f"Available homes: {_format_homes(data.homes)}"
    )


def _select_room(home: Home) -> Room:
    rooms = home.rooms
    if len(rooms) == 0:
        raise HomeAssistantError(f"No rooms returned for home_id '{home.id}'.")
    return rooms[0]


def _format_firmware_version(firmware: object) -> str | None:
    """Return a firmware version compatible with the device registry."""

    return None if firmware is None else str(firmware)


class VaillantData:
    """Class holding data which coordinator provides to the entity."""

    def __init__(self, client: ThermostatClient, homes: list[Home], devices: list[Device],
                 measurements: dict[(str, str, MeasurementType), MeasurementItem]) -> None:
        """Initialize."""

        self.client = client
        self.homes = {home.id: home for home in homes}
        self.rooms = {
            room.id: room for home in homes for room in home.rooms
        }
        self.devices = {device.id: device for device in devices}
        self.modules = {
            module.id: module for device in devices for module in device.modules
        }
        self.programs = {
            program.id: program
            for device in devices
            for module in device.modules
            for program in module.therm_program_list
        }
        self.measurements = measurements


class VaillantCoordinator(DataUpdateCoordinator[VaillantData]):
    """Class to manage fetching data from the API."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: ThermostatClient,
        selected_home_id: str | None = None,
    ) -> None:
        """Initialize."""

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_method=self._update_method,
            update_interval=UPDATE_INTERVAL,
        )

        self._client = client
        self.selected_home_id = selected_home_id

    async def _update_method(self):
        """Fetch data from API endpoint.

        This is the place to pre-process the data to lookup tables
        so entities can quickly look up their data.
        """

        try:
            homes = await self._client.async_get_homes_data()
            devices = await self._client.async_get_thermostats_data()

            date_begin = datetime.now() - timedelta(days=1)
            measurements = {
                (device.id, module.id, measurement_type): await self._client.async_get_measure(device.id, module.id, measurement_type, MeasurementScale.DAY, date_begin)
                for device in devices
                for module in device.modules
                for measurement_type in SUPPORTED_ENERGY_MEASUREMENT_TYPES+SUPPORTED_DURATION_MEASUREMENT_TYPES
            }

            return VaillantData(self._client, homes, devices, measurements)
        except RequestUnauthorizedException as ex:
            raise ConfigEntryAuthFailed from ex
        except ApiException as ex:
            _LOGGER.exception(ex)
            raise UpdateFailed(f"Error communicating with API: {ex}") from ex


class VaillantDeviceEntity(CoordinatorEntity[VaillantData]):
    """Base class for Vaillant device entities."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[VaillantData],
        device_id: str,
    ):
        """Initialize."""

        super().__init__(coordinator)

        self._device_id = device_id

    @property
    def _client(self) -> ThermostatClient:
        """Retrun the instance of the client which enables HTTP communication with the API."""

        return self.coordinator.data.client

    @property
    def _home(self) -> Home:
        """Return the device which this entity represents."""
        home = _select_home(self.coordinator.data, self.coordinator.selected_home_id)
        _LOGGER.debug("Selected home_id=%s (configured_home_id=%s)", home.id, self.coordinator.selected_home_id)
        return home

    @property
    def _room(self) -> Room:
        """Return the device which this entity represents."""
        home = self._home
        room = _select_room(home)
        _LOGGER.debug("Selected room_id=%s for home_id=%s", room.id, home.id)
        return room

    @property
    def _device(self) -> Device:
        """Return the device which this entity represents."""

        return self.coordinator.data.devices[self._device_id]

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this entity."""

        return self._device.id

    @property
    def has_entity_name(self) -> bool:
        """Return if entity is using new entity naming conventions."""

        return True

    @property
    def device_info(self) -> dict[str, Any]:
        """Return all device info available for this entity."""

        return {
            "identifiers": {(DOMAIN, self._device.id)},
            "name": self._device.station_name,
            "sw_version": _format_firmware_version(self._device.firmware),
            "manufacturer": self._device.type,
        }


class VaillantModuleEntity(CoordinatorEntity[VaillantData]):
    """Base class for Vaillant module entities."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[VaillantData],
        device_id: str,
        module_id: str,
    ):
        """Initialize."""

        super().__init__(coordinator)

        self._device_id = device_id
        self._module_id = module_id

    @property
    def _client(self) -> ThermostatClient:
        """Retrun the instance of the client which enables HTTP communication with the API."""

        return self.coordinator.data.client

    @property
    def _home(self) -> Home:
        """Return the device which this entity represents."""
        home = _select_home(self.coordinator.data, self.coordinator.selected_home_id)
        _LOGGER.debug("Selected home_id=%s (configured_home_id=%s)", home.id, self.coordinator.selected_home_id)
        return home

    @property
    def _room(self) -> Room:
        """Return the device which this entity represents."""
        home = self._home
        room = _select_room(home)
        _LOGGER.debug("Selected room_id=%s for home_id=%s", room.id, home.id)
        return room

    @property
    def _device(self) -> Device:
        """Return the device which this entity represents."""

        return self.coordinator.data.devices[self._device_id]

    @property
    def _module(self) -> Module:
        """Return the module which this entity represents."""

        return self.coordinator.data.modules[self._module_id]

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this entity."""

        return self._module.id

    @property
    def has_entity_name(self) -> bool:
        """Return if entity is using new entity naming conventions."""

        return True

    @property
    def device_info(self) -> dict[str, Any]:
        """Return all device info available for this entity."""

        return {
            "identifiers": {(DOMAIN, self._module.id)},
            "name": self._module.module_name,
            "sw_version": _format_firmware_version(self._module.firmware),
            "manufacturer": self._device.type,
            "via_device": (DOMAIN, self._device.id),
        }


class VaillantProgramEntity(CoordinatorEntity[VaillantData]):
    """Base class for Vaillant program entities."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[VaillantData],
        device_id: str,
        module_id: str,
        program_id: str,
    ):
        """Initialize."""

        super().__init__(coordinator)

        self._device_id = device_id
        self._module_id = module_id
        self._program_id = program_id

    @property
    def _client(self) -> ThermostatClient:
        """Retrun the instance of the client which enables HTTP communication with the API."""

        return self.coordinator.data.client

    @property
    def _device(self) -> Device:
        """Return the device which this entity represents."""

        return self.coordinator.data.devices[self._device_id]

    @property
    def _module(self) -> Module:
        """Return the module which this entity represents."""

        return self.coordinator.data.modules[self._module_id]

    @property
    def _program(self) -> Program:
        """Return the program which this entity represents."""

        return self.coordinator.data.programs[self._program_id]

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this entity."""

        return self._program.id

    @property
    def has_entity_name(self) -> bool:
        """Return if entity is using new entity naming conventions."""

        return True

    @property
    def device_info(self) -> dict[str, Any]:
        """Return all device info available for this entity."""

        return {
            "identifiers": {(DOMAIN, self._module.id)},
            "name": self._module.module_name,
            "sw_version": _format_firmware_version(self._module.firmware),
            "manufacturer": self._device.type,
            "via_device": (DOMAIN, self._device.id),
        }


class VaillantMeasurementEntity(CoordinatorEntity[VaillantData]):
    """Base class for Vaillant measurement entities."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[VaillantData],
        device_id: str,
        module_id: str,
        measurement_type: MeasurementType,
    ):
        """Initialize."""

        super().__init__(coordinator)

        self._device_id = device_id
        self._module_id = module_id
        self._measurement_type = measurement_type

    @property
    def _client(self) -> ThermostatClient:
        """Retrun the instance of the client which enables HTTP communication with the API."""

        return self.coordinator.data.client

    @property
    def _device(self) -> Device:
        """Return the device which this entity represents."""

        return self.coordinator.data.devices[self._device_id]

    @property
    def _module(self) -> Module:
        """Return the module which this entity represents."""

        return self.coordinator.data.modules[self._module_id]

    @property
    def _measurement(self) -> MeasurementItem | None:
        """Return the measurement which this entity represents."""

        m = self.coordinator.data.measurements[(
            self._device_id, self._module_id, self._measurement_type)]
        if len(m) > 0:
            return m[-1]

        return None

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this entity."""

        return f"{self._module.id}_{self._measurement_type}"

    @property
    def has_entity_name(self) -> bool:
        """Return if entity is using new entity naming conventions."""

        return True

    @property
    def device_info(self) -> dict[str, Any]:
        """Return all device info available for this entity."""

        return {
            "identifiers": {(DOMAIN, self._module.id)},
            "name": self._module.module_name,
            "sw_version": _format_firmware_version(self._module.firmware),
            "manufacturer": self._device.type,
            "via_device": (DOMAIN, self._device.id),
        }
