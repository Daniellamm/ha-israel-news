"""Israel News integration for Home Assistant."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.helpers.event import async_call_later

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_DAILY, DOMAIN, PLATFORMS, uses_brief
from .coordinator import IsraelNewsCoordinator

_CARD_PATH = "/israel-news-static/daily-brief-1.1.0.js"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve only this integration's local dashboard card."""
    path = Path(__file__).with_name("daily-brief.js")
    await hass.http.async_register_static_paths([StaticPathConfig(_CARD_PATH, str(path), False)])
    frontend.add_extra_js_url(hass, _CARD_PATH)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Israel News from a config entry."""
    coordinator = IsraelNewsCoordinator(hass, entry)

    try:
        if CONF_DAILY not in entry.data and not uses_brief(entry.data):
            # Give pre-1.1.0 owners an opportunity to opt out before a paid call.
            # Only the legacy path is deferred. Public and configured modes load now.
            async def start_legacy(_now):
                if not uses_brief(entry.data) and hass.data.get(DOMAIN, {}).get(entry.entry_id) is coordinator:
                    await coordinator.async_request_refresh()

            entry.async_on_unload(async_call_later(hass, 900, start_legacy))
        else:
            await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        raise ConfigEntryNotReady(f"Could not fetch initial news: {err}") from err

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Reload the entry whenever options change so the coordinator picks up new
    # topic / article-length / interval settings immediately.
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options are changed."""
    await hass.config_entries.async_reload(entry.entry_id)
