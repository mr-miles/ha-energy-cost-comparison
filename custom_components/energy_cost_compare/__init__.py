"""Energy Cost Compare — custom Home Assistant integration.

Exposes a single WebSocket command:
    energy_cost_compare/weekday_average

No config entries, no entities, no UI. Add to configuration.yaml:

    energy_cost_compare:

Then restart HA. The command is available immediately to any Lovelace card
on the same WebSocket connection.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant

DOMAIN = "energy_cost_compare"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register WebSocket API commands."""
    from . import websocket_api  # local import to keep startup fast

    websocket_api.async_setup(hass)
    return True
