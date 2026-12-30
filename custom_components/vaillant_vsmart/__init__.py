"""Custom integration to integrate Vaillant vSMART with Home Assistant.

For more details about this integration, please refer to
https://github.com/MislavMandaric/home-assistant-vaillant-vsmart
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.httpx_client import get_async_client
from homeassistant.helpers.typing import ConfigType
from vaillant_netatmo_api import ThermostatClient, Token, TokenStore

from .const import (
    DOMAIN,
    PLATFORMS,
)
from .entity import VaillantCoordinator
from .diagnostic import VaillantDiagnosticCoordinator
from .websockets import async_register_websockets


CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up Vaillant vSMART component."""

    hass.data.setdefault(DOMAIN, {})

    await async_register_websockets(hass)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Vaillant vSMART from a config entry."""

    def handle_token_update(token: Token) -> None:
        data = entry.data.copy()
        data[CONF_TOKEN] = token.serialize()

        hass.config_entries.async_update_entry(entry, data=data)

    client_id = entry.data.get(CONF_CLIENT_ID)
    client_secret = entry.data.get(CONF_CLIENT_SECRET)
    token = Token.deserialize(entry.data.get(CONF_TOKEN))

    client = ThermostatClient(
        get_async_client(hass),
        TokenStore(client_id, client_secret, token, handle_token_update),
    )

    coordinator = VaillantCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()

    # Initialiser les diagnostics rapides
    diagnostic_coordinator = VaillantDiagnosticCoordinator(hass, client)
    await diagnostic_coordinator.async_refresh()

    # Conserver le coordinateur principal pour les entités existantes
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Stocker séparément le coordinateur de diagnostic
    hass.data[DOMAIN][f"{entry.entry_id}_diagnostic"] = diagnostic_coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Unload a config entry."""

    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, PLATFORMS
    )

    if unload_ok:
        diagnostic_coordinator = hass.data[DOMAIN].pop(
            f"{entry.entry_id}_diagnostic",
            None,
        )

        if diagnostic_coordinator is not None:
            await diagnostic_coordinator.async_shutdown()

        hass.data[DOMAIN].pop(entry.entry_id, None)

    return unload_ok
