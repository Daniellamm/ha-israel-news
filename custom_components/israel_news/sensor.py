"""Sensor platform for the Israel News integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DATA_ARTICLE,
    DATA_LAST_ERROR,
    DATA_LAST_UPDATED,
    DATA_NEXT_FETCH,
    DATA_SOURCES,
    DATA_STATUS,
    DATA_TOPIC,
    DATA_X_INTEL,
    DOMAIN,
    NAME,
    OPT_ARTICLE_LENGTH,
    DEFAULT_ARTICLE_LENGTH,
)
from .coordinator import IsraelNewsCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Israel News sensor from a config entry."""
    coordinator: IsraelNewsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([IsraelNewsSensor(coordinator, entry)])


class IsraelNewsSensor(CoordinatorEntity, SensorEntity):
    """Single sensor that exposes the latest compiled news article."""

    _attr_has_entity_name = True
    _attr_name = "News Article"
    _attr_icon = "mdi:newspaper"

    def __init__(self, coordinator: IsraelNewsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_article"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="Israel News",
            model="Israel News Feed",
        )

    @property
    def _data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    @property
    def native_value(self) -> str | None:
        """Return the timestamp of the last successful update as the primary state."""
        return self._data.get(DATA_LAST_UPDATED) or None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the full article and metadata for dashboard cards."""
        if self.coordinator.brief:
            return dict(self._data)
        return {
            "article": self._data.get(DATA_ARTICLE, ""),
            "sources": self._data.get(DATA_SOURCES, []),
            "x_intel": self._data.get(DATA_X_INTEL, ""),
            "topic": self._data.get(DATA_TOPIC, ""),
            "status": self._data.get(DATA_STATUS, ""),
            "last_updated": self._data.get(DATA_LAST_UPDATED, ""),
            "next_fetch": self._data.get(DATA_NEXT_FETCH, ""),
            "last_error": self._data.get(DATA_LAST_ERROR, ""),
            "article_length_target": int(
                self._entry.options.get(OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH)
            ),
        }
