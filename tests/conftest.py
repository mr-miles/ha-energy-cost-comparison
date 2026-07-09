"""Insert minimal Home Assistant stubs into sys.modules before any test
imports the package under test.  No HA install is required to run the suite.
"""
import sys
import types
from datetime import datetime, timezone


def _mod(name: str, **attrs) -> types.ModuleType:
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules.setdefault(name, m)
    return m


# homeassistant.util.dt — used by _row_local_dt; treat UTC as the local zone
_dt = _mod(
    "homeassistant.util.dt",
    UTC=timezone.utc,
    as_local=lambda dt: dt,
    utc_from_timestamp=lambda ts: datetime.fromtimestamp(ts, tz=timezone.utc),
    DEFAULT_TIME_ZONE=timezone.utc,
    now=lambda: datetime.now(timezone.utc),
)

# homeassistant.components.websocket_api
_mod(
    "homeassistant.components.websocket_api",
    websocket_command=lambda schema: (lambda fn: fn),
    async_response=lambda fn: fn,
    async_register_command=lambda *a, **kw: None,
    ActiveConnection=object,
    ERR_UNKNOWN_ERROR="unknown_error",
)

# remaining HA stubs (attributes accessed at module import time)
_mod("homeassistant")
_mod("homeassistant.core", HomeAssistant=object)
_mod("homeassistant.components")
_mod("homeassistant.components.recorder",
     get_instance=lambda hass: None)
_mod("homeassistant.components.recorder.statistics",
     statistics_during_period=lambda *a, **kw: {})
_mod("homeassistant.components.energy",
     async_get_manager=lambda hass: None)
_mod("homeassistant.util")
_mod("homeassistant.config_entries", ConfigEntry=object)

# voluptuous — schema decorators are called at import time
_vol = _mod("voluptuous")
_vol.Required = lambda k: k
_vol.Optional = lambda k, default=None: k
_vol.All      = lambda *a: a[0]
_vol.Range    = lambda **kw: (lambda x: x)
