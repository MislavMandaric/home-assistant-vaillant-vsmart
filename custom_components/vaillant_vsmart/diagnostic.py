"""Fast diagnostic coordinator for Vaillant vSMART."""

from datetime import timedelta
import logging

from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from vaillant_netatmo_api import ApiException

_LOGGER = logging.getLogger(__name__)

DIAGNOSTIC_INTERVAL = timedelta(seconds=60)


class VaillantDiagnosticCoordinator(DataUpdateCoordinator):
    """Update boiler diagnostics independently."""

    def __init__(self, hass, client):
        super().__init__(
            hass,
            _LOGGER,
            name="vaillant_vsmart_diagnostics",
            update_interval=DIAGNOSTIC_INTERVAL,
        )

        self._client = client

    async def _async_update_data(self):
        """Retrieve raw boiler diagnostic information."""

        try:
            constants = (
                self._client.async_get_thermostats_data
                .__func__.__globals__
            )

            params = {
                "device_type": constants["_VAILLANT_DEVICE_TYPE"],
                "data_amount": constants["_VAILLANT_DATA_AMOUNT"],
                "sync_device_id": constants["_VAILLANT_SYNC_DEVICE_ID"],
            }

            response = await self._client._old_post(
                constants["_GET_THERMOSTATS_DATA_PATH"],
                data=params,
            )

            if response.get("status") != constants["_RESPONSE_STATUS_OK"]:
                raise UpdateFailed("Invalid MiGo diagnostic response")

            diagnostics = {}

            for device in response["body"]["devices"]:
                diagnostics[device["_id"]] = {
                    "ebus_status": device.get("ebus_status"),
                    "boiler_error": device.get("boiler_error"),
                }

            return diagnostics

        except ApiException as ex:
            raise UpdateFailed(
                f"Error retrieving MiGo diagnostics: {ex}"
            ) from ex