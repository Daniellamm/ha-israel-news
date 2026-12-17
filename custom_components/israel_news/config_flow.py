"""Configure a key-free Daily Brief or explicitly select the legacy Grok mode."""
from __future__ import annotations

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    ARTICLE_LENGTH_MAX, ARTICLE_LENGTH_MIN, CONF_DAILY, CONF_FORGET,
    CONF_GROK_API_KEY, CONF_GROK_MODEL, DEFAULT_ARTICLE_LENGTH, DEFAULT_MODEL,
    DEFAULT_TOPIC, DEFAULT_UPDATE_INTERVAL_HOURS, DEFAULT_X_HANDLES,
    DEFAULT_X_SECTION_LENGTH, DOMAIN, GROK_VALIDATION_PROMPT, NAME,
    OPT_ARTICLE_LENGTH, OPT_NEWS_TOPIC, OPT_UPDATE_INTERVAL_HOURS, OPT_X_HANDLES,
    OPT_X_SECTION_LENGTH, UPDATE_INTERVAL_MAX, UPDATE_INTERVAL_MIN, uses_brief,
)
from .coordinator import GrokApiError, GrokAuthError, GrokNoCreditsError, call_grok_api


def public_data(data, forget):
    """Preserve unrelated settings, without putting secrets in the options form."""
    updated = {**data, CONF_DAILY: True}
    if forget:
        updated.pop(CONF_GROK_API_KEY, None)
        updated.pop(CONF_GROK_MODEL, None)
    return updated


class IsraelNewsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=NAME, data={CONF_DAILY: True})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return IsraelNewsOptionsFlow()


class IsraelNewsOptionsFlow(config_entries.OptionsFlow):
    def _finish(self, data, options):
        # Apply mode + credentials atomically. The entry update listener reloads once.
        self.hass.config_entries.async_update_entry(self.config_entry, data=data, options=options)
        return self.async_create_entry(title="", data=options)

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            if user_input.get(CONF_DAILY):
                options = dict(entry.options)
                forget = bool(user_input.get(CONF_FORGET))
                if forget:
                    options.pop(CONF_GROK_API_KEY, None)
                    options.pop(CONF_GROK_MODEL, None)
                return self._finish(public_data(entry.data, forget), options)
            if not user_input.get(CONF_FORGET):
                return await self.async_step_legacy()
            errors["base"] = "forget_requires_brief"
        fields = {vol.Required(CONF_DAILY, default=uses_brief(entry.data)): bool}
        if entry.data.get(CONF_GROK_API_KEY) or entry.options.get(CONF_GROK_API_KEY):
            fields[vol.Optional(CONF_FORGET, default=False)] = bool
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)

    async def async_step_legacy(self, user_input=None):
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            data = {**entry.data, CONF_DAILY: False}
            key = user_input.get(CONF_GROK_API_KEY, "").strip()
            if key:
                try:
                    await call_grok_api(async_get_clientsession(self.hass), key,
                                        DEFAULT_MODEL, GROK_VALIDATION_PROMPT)
                except GrokAuthError:
                    errors["base"] = "invalid_auth"
                except GrokNoCreditsError:
                    errors["base"] = "no_credits"
                except GrokApiError:
                    errors["base"] = "cannot_connect"
                else:
                    data.update({CONF_GROK_API_KEY: key, CONF_GROK_MODEL: DEFAULT_MODEL})
            if not data.get(CONF_GROK_API_KEY) and not errors:
                errors["base"] = "invalid_auth"
            if not errors:
                options = {**entry.options, **user_input}
                options.pop(CONF_GROK_API_KEY, None)
                options[OPT_X_HANDLES] = user_input.get(OPT_X_HANDLES, "")
                return self._finish(data, options)
        current = entry.options
        fields = {}
        if not entry.data.get(CONF_GROK_API_KEY):
            fields[vol.Required(CONF_GROK_API_KEY)] = selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
        fields[vol.Required(OPT_NEWS_TOPIC, default=current.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC))] = str
        for name, default, low, high in (
            (OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH, ARTICLE_LENGTH_MIN, ARTICLE_LENGTH_MAX),
            (OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS, UPDATE_INTERVAL_MIN, UPDATE_INTERVAL_MAX),
            (OPT_X_SECTION_LENGTH, DEFAULT_X_SECTION_LENGTH, 100, 2000),
        ):
            fields[vol.Required(name, default=current.get(name, default))] = vol.All(int, vol.Range(min=low, max=high))
        fields[vol.Optional(OPT_X_HANDLES, default=current.get(OPT_X_HANDLES, DEFAULT_X_HANDLES))] = str
        return self.async_show_form(step_id="legacy", data_schema=vol.Schema(fields), errors=errors)
