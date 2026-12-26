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
    CONF_MODEL_VERSION,
    CONF_THRESHOLD,
    DEFAULT_CONFIRM,
    DEFAULT_HAND_OVER,
    DEFAULT_LOG_MISSED,
    DEFAULT_MODEL,
    DEFAULT_THRESHOLD,
    DOMAIN,
    MODELS,
    UNSET_LOG_MISSED,
    model_spec,
    model_versions,
)

from .http import async_download_link
from .missed import MissedLog


def _versions() -> list[str]:
    """Versions proposées, tous modèles confondus, de la plus récente à la plus ancienne."""
    return list(dict.fromkeys(version for model in MODELS for version in model_versions(model)))


def _placeholders() -> dict[str, str]:
    """Version la plus récente, citée sous le menu."""
    return {"version": _versions()[0]}


def _options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Options à enregistrer. La version n'y est que si elle n'est pas la plus récente.

    Qui garde la plus récente recevra donc la suivante avec une mise à jour ; qui en choisit une plus ancienne la garde.
    """
    options = dict(user_input)
    if options.get(CONF_MODEL_VERSION) == model_spec(options[CONF_MODEL])["version"]:
        del options[CONF_MODEL_VERSION]
    return options


def _schema(model: str, version: str, threshold: float, confirm: bool, hand_over: bool, log_missed: bool) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_MODEL, default=model): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(MODELS), translation_key=CONF_MODEL, mode=selector.SelectSelectorMode.LIST)
            ),
            vol.Required(CONF_MODEL_VERSION, default=version): selector.SelectSelector(
                selector.SelectSelectorConfig(options=_versions(), mode=selector.SelectSelectorMode.DROPDOWN)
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
            return self.async_create_entry(title="Assist FR hors ligne", data={}, options=_options(user_input))
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(
                DEFAULT_MODEL,
                model_spec(DEFAULT_MODEL)["version"],
                DEFAULT_THRESHOLD,
                DEFAULT_CONFIRM,
                DEFAULT_HAND_OVER,
                DEFAULT_LOG_MISSED,
            ),
            description_placeholders=_placeholders(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AssistFrOptionsFlow()


class AssistFrOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_options(user_input))
        o = self.config_entry.options
        model = o.get(CONF_MODEL, DEFAULT_MODEL)
        count = len(await MissedLog(self.hass).async_list())
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(
                model,
                model_spec(model, o.get(CONF_MODEL_VERSION))["version"],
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
