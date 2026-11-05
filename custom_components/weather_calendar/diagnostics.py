"""Allowlisted diagnostics: never export config-entry data or feed URLs."""
from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    return {
        "version": entry.version,
        "minor_version": entry.minor_version,
        "public_feed": entry.options.get("public_feed", entry.data.get("public_feed", False)),
        "forecast_fresh": coordinator.fresh if coordinator else False,
    }
