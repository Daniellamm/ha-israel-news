"""Smoke test the actual options, coordinator and sensor paths without connecting."""
import importlib
import sys
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import _loader
from test_brief_package.const import CONF_DAILY, CONF_FORGET, CONF_GROK_API_KEY, CONF_GROK_MODEL


class ConfigFlow:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    def async_create_entry(self, **settings):
        return settings


class Coordinator:
    def __init__(self, hass, logger, **kwargs):
        self.hass = hass
        self.update_interval = kwargs["update_interval"]


class Entity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


class ModeSwitch(IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = Mock()
        modules = {name: Mock() for name in (
            "homeassistant", "homeassistant.config_entries", "homeassistant.core",
            "homeassistant.helpers", "homeassistant.helpers.aiohttp_client",
            "homeassistant.helpers.update_coordinator", "homeassistant.components",
            "homeassistant.components.sensor", "homeassistant.helpers.device_registry",
            "homeassistant.helpers.entity_platform", "aiohttp", "voluptuous", "probatio")}
        modules["homeassistant"].config_entries = SimpleNamespace(ConfigFlow=ConfigFlow, OptionsFlow=ConfigFlow)
        modules["homeassistant.core"].callback = lambda func: func
        modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession.return_value = self.session
        modules["homeassistant.helpers.update_coordinator"].DataUpdateCoordinator = Coordinator
        modules["homeassistant.helpers.update_coordinator"].CoordinatorEntity = Entity
        modules["homeassistant.components.sensor"].SensorEntity = type("SensorEntity", (), {})
        self.enterContext(patch.dict(sys.modules, modules))
        self.flow = importlib.import_module("test_brief_package.config_flow").IsraelNewsOptionsFlow()
        self.sensor = importlib.import_module("test_brief_package.sensor")
        self.entry = self.flow.config_entry = SimpleNamespace(
            data={CONF_GROK_API_KEY: "test-only", CONF_GROK_MODEL: "test", "other": "keep"},
            options={"news_topic": "Test"}, entry_id="stable")
        self.flow.hass = Mock()

    async def test_switch_forget_and_refresh(self):
        result = await self.flow.async_step_init({CONF_DAILY: True, CONF_FORGET: True})
        call = self.flow.hass.config_entries.async_update_entry.call_args.kwargs
        self.assertEqual(call["data"], {CONF_DAILY: True, "other": "keep"})
        self.assertEqual(result["data"], {"news_topic": "Test"})
        self.entry.data = call["data"]
        coord = self.sensor.IsraelNewsCoordinator(self.flow.hass, self.entry)
        self.assertEqual(coord.update_interval.total_seconds(), 1800)
        coord.brief.update = AsyncMock(return_value={"daily_brief": True, "stories": [], "status": "error"})
        coord.data = await coord._async_update_data()
        sensor = self.sensor.IsraelNewsSensor(coord, self.entry)
        self.assertEqual(sensor._attr_unique_id, "stable_article")
        self.assertTrue(sensor.extra_state_attributes["daily_brief"])
        self.assertIsNone(sensor.native_value)
        self.session.post.assert_not_called()

    async def test_retained_key_unused(self):
        await self.flow.async_step_init({CONF_DAILY: True})
        self.entry.data = self.flow.hass.config_entries.async_update_entry.call_args.kwargs["data"]
        self.assertIn(CONF_GROK_API_KEY, self.entry.data)
        coord = self.sensor.IsraelNewsCoordinator(self.flow.hass, self.entry)
        coord.brief.update = AsyncMock(return_value={})
        await coord._async_update_data()
        self.session.post.assert_not_called()
