"""Energy Cost Compare — custom Home Assistant integration.

Exposes a single WebSocket command:
    energy_cost_compare/weekday_average

Install via HACS, restart HA, then add through Settings → Integrations.
No configuration.yaml entry needed.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

DOMAIN = "energy_cost_compare"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register WebSocket API commands when a config entry is loaded."""
    from . import websocket_api

    websocket_api.async_setup(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return True
