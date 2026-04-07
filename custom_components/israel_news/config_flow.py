"""Config flow for the Israel News integration."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_GROK_API_KEY,
    CONF_GROK_MODEL,
    DEFAULT_ARTICLE_LENGTH,
    DEFAULT_MODEL,
    DEFAULT_TOPIC,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DEFAULT_X_HANDLES,
    DEFAULT_X_SECTION_LENGTH,
    DOMAIN,
    GROK_VALIDATION_PROMPT,
    OPT_ARTICLE_LENGTH,
    OPT_NEWS_TOPIC,
    OPT_UPDATE_INTERVAL_HOURS,
    OPT_X_HANDLES,
    OPT_X_SECTION_LENGTH,
    UPDATE_INTERVAL_MAX,
    UPDATE_INTERVAL_MIN,
    ARTICLE_LENGTH_MIN,
    ARTICLE_LENGTH_MAX,
)
from .coordinator import GrokAuthError, GrokApiError, GrokNoCreditsError, call_grok_api

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_GROK_API_KEY): str,
        vol.Optional(CONF_GROK_MODEL, default=DEFAULT_MODEL): str,
    }
)


class IsraelNewsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Collect and validate the Grok API key."""
        errors: dict[str, str] = {}

        if user_input is not None:
            api_key: str = user_input[CONF_GROK_API_KEY].strip()
            model: str = (user_input.get(CONF_GROK_MODEL) or DEFAULT_MODEL).strip()

            if not api_key:
                errors[CONF_GROK_API_KEY] = "invalid_auth"
            else:
                try:
                    session = async_get_clientsession(self.hass)
                    await call_grok_api(session, api_key, model, GROK_VALIDATION_PROMPT)
                except GrokAuthError:
                    errors["base"] = "invalid_auth"
                except GrokNoCreditsError:
                    errors["base"] = "no_credits"
                except GrokApiError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected error during Grok API validation")
                    errors["base"] = "unknown"

            if not errors:
                # Only one Israel News entry allowed per HA instance
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title="Israel News",
                    data={
                        CONF_GROK_API_KEY: api_key,
                        CONF_GROK_MODEL: model,
                    },
                    options={
                        OPT_NEWS_TOPIC: DEFAULT_TOPIC,
                        OPT_ARTICLE_LENGTH: DEFAULT_ARTICLE_LENGTH,
                        OPT_UPDATE_INTERVAL_HOURS: DEFAULT_UPDATE_INTERVAL_HOURS,
                        OPT_X_HANDLES: DEFAULT_X_HANDLES,
                        OPT_X_SECTION_LENGTH: DEFAULT_X_SECTION_LENGTH,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> IsraelNewsOptionsFlow:
        return IsraelNewsOptionsFlow(config_entry)


class IsraelNewsOptionsFlow(config_entries.OptionsFlow):
    """Allow the user to adjust topic, article length, and update interval."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        errors: dict[str, str] = {}

        current = self.config_entry.options

        if user_input is not None:
            topic = (user_input.get(OPT_NEWS_TOPIC) or DEFAULT_TOPIC).strip()
            length = int(user_input.get(OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH))
            interval = int(user_input.get(OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS))
            x_handles = (user_input.get(OPT_X_HANDLES) or "").strip()
            x_length = int(user_input.get(OPT_X_SECTION_LENGTH, DEFAULT_X_SECTION_LENGTH))

            if not topic:
                errors[OPT_NEWS_TOPIC] = "invalid_topic"
            elif not (ARTICLE_LENGTH_MIN <= length <= ARTICLE_LENGTH_MAX):
                errors[OPT_ARTICLE_LENGTH] = "invalid_length"
            elif not (UPDATE_INTERVAL_MIN <= interval <= UPDATE_INTERVAL_MAX):
                errors[OPT_UPDATE_INTERVAL_HOURS] = "invalid_interval"

            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        OPT_NEWS_TOPIC: topic,
                        OPT_ARTICLE_LENGTH: length,
                        OPT_UPDATE_INTERVAL_HOURS: interval,
                        OPT_X_HANDLES: x_handles,
                        OPT_X_SECTION_LENGTH: x_length,
                    },
                )

        schema = vol.Schema(
            {
                vol.Optional(
                    OPT_NEWS_TOPIC,
                    default=current.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC),
                ): str,
                vol.Optional(
                    OPT_ARTICLE_LENGTH,
                    default=int(current.get(OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH)),
                ): vol.All(int, vol.Range(min=ARTICLE_LENGTH_MIN, max=ARTICLE_LENGTH_MAX)),
                vol.Optional(
                    OPT_UPDATE_INTERVAL_HOURS,
                    default=int(current.get(OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS)),
                ): vol.All(int, vol.Range(min=UPDATE_INTERVAL_MIN, max=UPDATE_INTERVAL_MAX)),
                vol.Optional(
                    OPT_X_HANDLES,
                    default=current.get(OPT_X_HANDLES, DEFAULT_X_HANDLES),
                ): str,
                vol.Optional(
                    OPT_X_SECTION_LENGTH,
                    default=int(current.get(OPT_X_SECTION_LENGTH, DEFAULT_X_SECTION_LENGTH)),
                ): vol.All(int, vol.Range(min=100, max=2000)),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
        )
