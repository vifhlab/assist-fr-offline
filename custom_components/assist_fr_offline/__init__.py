"""Assist FR hors ligne : comprend des commandes en français sans Internet, avec un classifieur local."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .assistant import async_add_assistant, async_remove_assistant
from .const import ATTR_CLEAR, ATTR_EXECUTE, ATTR_TEXT, ATTR_THRESHOLD, DOMAIN, SERVICE_MISSED, SERVICE_PROCESS
from .http import MissedPhrasesView
from .missed import MissedLog
from .runtime import AssistFrConfigEntry, Runtime

PLATFORMS = [Platform.CONVERSATION]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PROCESS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TEXT): cv.string,
        vol.Optional(ATTR_EXECUTE, default=False): cv.boolean,
        vol.Optional(ATTR_THRESHOLD): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=1.0)),
    }
)

MISSED_SCHEMA = vol.Schema({vol.Optional(ATTR_CLEAR, default=False): cv.boolean})


def _runtime(hass: HomeAssistant) -> Runtime:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError("Assist FR hors ligne n'est pas configuré.")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Enregistre l'action qui rend le plan d'une phrase (et l'exécute sur demande)."""

    async def process(call: ServiceCall) -> ServiceResponse:
        runtime = _runtime(hass)
        plan = await runtime.async_plan(call.data[ATTR_TEXT], call.data.get(ATTR_THRESHOLD))
        plan["executed"] = False
        if call.data[ATTR_EXECUTE] and plan.get("calls"):
            failures = await runtime.async_execute(plan, call.context)
            plan["failures"] = [f"{entity_id} : {error}" for entity_id, error in failures.items()]
            plan["executed"] = True
        return plan

    async def missed_phrases(call: ServiceCall) -> ServiceResponse:
        runtime = _runtime(hass)
        phrases = await runtime.missed.async_list()
        if call.data[ATTR_CLEAR]:
            await runtime.missed.async_clear()
        return {"enabled": runtime.log_missed, "count": len(phrases), "phrases": phrases}

    hass.http.register_view(MissedPhrasesView())
    async_register_admin_service(hass, DOMAIN, SERVICE_MISSED, missed_phrases, MISSED_SCHEMA, SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, SERVICE_PROCESS, process, schema=PROCESS_SCHEMA, supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> bool:
    integration = await async_get_integration(hass, DOMAIN)
    runtime = Runtime(hass, entry, str(integration.version))
    entry.runtime_data = runtime
    runtime.async_show_model(None)  # rien ne répond encore : ne pas laisser l'indication d'avant le redémarrage
    # Le téléchargement peut être long (273 Mo) : il se fait en tâche de fond, l'agent répond dès que le modèle est prêt.
    runtime.async_start_load()
    entry.async_on_unload(runtime.stop)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def add_assistant(_hass: HomeAssistant) -> None:
        await async_add_assistant(hass, entry)

    # Au démarrage, les moteurs de voix peuvent arriver après cette intégration
    entry.async_on_unload(async_at_started(hass, add_assistant))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: AssistFrConfigEntry) -> None:
    """Applique les options sans recharger l'intégration : le modèle en service répond jusqu'à l'arrivée du nouveau.

    Les autres réglages sont relus à chaque phrase, il n'y a rien à faire pour eux.
    """
    runtime = entry.runtime_data
    if (runtime.model, runtime.model_version) != runtime.requested:
        runtime.async_start_load()


async def async_unload_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> None:
    """Efface le journal des phrases ratées et rend l'assistant créé à l'agent de Home Assistant."""
    await MissedLog(hass).async_clear()  # en premier : des phrases ne doivent pas rester si la suite échoue
    await async_remove_assistant(hass, entry)
