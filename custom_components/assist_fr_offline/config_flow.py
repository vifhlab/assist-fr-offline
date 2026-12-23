"""Configuration par l'interface : choix du modèle et du seuil de confiance."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CONFIRM,
    CONF_HAND_OVER,
    CONF_LOG_MISSED,
    CONF_MODEL,
    CONF_THRESHOLD,
    DEFAULT_CONFIRM,
    DEFAULT_HAND_OVER,
    DEFAULT_LOG_MISSED,
    DEFAULT_MODEL,
    DEFAULT_THRESHOLD,
    DOMAIN,
    MODELS,
    UNSET_LOG_MISSED,
)

from .http import async_download_link
from .missed import MissedLog


def _placeholders() -> dict[str, str]:
    """Version des modèles proposés, écrite sous le menu. S'il y en a plusieurs, elles sont toutes citées."""
    return {"version": ", ".join(sorted({spec["version"] for spec in MODELS.values()}))}


def _schema(model: str, threshold: float, confirm: bool, hand_over: bool, log_missed: bool) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_MODEL, default=model): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(MODELS), translation_key=CONF_MODEL, mode=selector.SelectSelectorMode.LIST)
            ),
            vol.Required(CONF_THRESHOLD, default=threshold): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0.5, max=0.99, step=0.01, mode=selector.NumberSelectorMode.SLIDER)
            ),
            vol.Required(CONF_CONFIRM, default=confirm): selector.BooleanSelector(),
            vol.Required(CONF_HAND_OVER, default=hand_over): selector.BooleanSelector(),
            vol.Required(CONF_LOG_MISSED, default=log_missed): selector.BooleanSelector(),
        }
    )


class AssistFrConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Assist FR hors ligne", data={}, options=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(DEFAULT_MODEL, DEFAULT_THRESHOLD, DEFAULT_CONFIRM, DEFAULT_HAND_OVER, DEFAULT_LOG_MISSED),
            description_placeholders=_placeholders(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AssistFrOptionsFlow()


class AssistFrOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        o = self.config_entry.options
        count = len(await MissedLog(self.hass).async_list())
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(
                o.get(CONF_MODEL, DEFAULT_MODEL),
                o.get(CONF_THRESHOLD, DEFAULT_THRESHOLD),
                o.get(CONF_CONFIRM, DEFAULT_CONFIRM),
                o.get(CONF_HAND_OVER, DEFAULT_HAND_OVER),
                o.get(CONF_LOG_MISSED, UNSET_LOG_MISSED),
            ),
            description_placeholders={
                **_placeholders(),
                "count": str(count),
                # En HTML et non en Markdown : sans « target », Home Assistant prend le lien pour une de ses pages
                "link": f'<a href="{async_download_link(self.hass)}" target="_blank">',
                "end_link": "</a>",
            },
        )
