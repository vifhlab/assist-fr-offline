"""Ajoute « Assist FR hors ligne » à la liste des assistants vocaux, une seule fois, et l'en retire avec l'intégration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.collection import CollectionError

from .const import DATA_ASSISTANT, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_add_assistant(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Crée l'assistant, sauf s'il en existe déjà un avec cet agent ou s'il a déjà été créé : supprimé, il ne revient pas.

    Il prend la voix par défaut de Home Assistant, si elle parle français. L'assistant préféré ne change pas.
    """
    if DATA_ASSISTANT in entry.data or "assist_pipeline" not in hass.config.components:
        return
    from homeassistant.components import assist_pipeline, stt, tts  # noqa: PLC0415  (absents d'une installation sans Assist)

    agent = er.async_get(hass).async_get_entity_id(Platform.CONVERSATION, DOMAIN, entry.entry_id)
    if agent is None:
        return
    created = None
    if not any(p.conversation_engine == agent for p in assist_pipeline.async_get_pipelines(hass)):
        french = hass.config.language.split("-")[0] == "fr"
        heard, spoken = (stt.async_default_engine(hass), tts.async_default_engine(hass)) if french else (None, None)
        # Une voix qui ne parle pas français fait échouer la création : on essaie alors sans elle
        for ears, mouth in ((heard, spoken), (heard, None), (None, spoken), (None, None)):
            if pipeline := await assist_pipeline.async_create_default_pipeline(hass, ears, mouth, entry.title):
                break
        else:
            _LOGGER.warning("L'assistant n'a pas pu être créé : à faire dans Paramètres > Assistants vocaux")
            return
        voice = {} if french else dict.fromkeys(("stt_engine", "stt_language", "tts_engine", "tts_language", "tts_voice"))
        await assist_pipeline.async_update_pipeline(
            hass, pipeline, conversation_engine=agent, conversation_language="fr", language="fr", **voice
        )
        created = pipeline.id
    hass.config_entries.async_update_entry(entry, data={**entry.data, DATA_ASSISTANT: created})


async def async_remove_assistant(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Retire l'assistant créé par l'intégration, s'il répond encore avec elle : sans son agent, il ne marcherait plus."""
    if not (created := entry.data.get(DATA_ASSISTANT)) or "assist_pipeline" not in hass.config.components:
        return
    from homeassistant.components import assist_pipeline, conversation  # noqa: PLC0415

    agent = er.async_get(hass).async_get_entity_id(Platform.CONVERSATION, DOMAIN, entry.entry_id)
    pipeline = next((p for p in assist_pipeline.async_get_pipelines(hass) if p.id == created), None)
    if pipeline is None or pipeline.conversation_engine != agent:
        return
    try:
        await hass.data[assist_pipeline.DOMAIN].pipeline_store.async_delete_item(created)
    except CollectionError:
        # L'assistant préféré ne peut pas être supprimé : il repasse à l'agent de Home Assistant
        await assist_pipeline.async_update_pipeline(hass, pipeline, conversation_engine=conversation.HOME_ASSISTANT_AGENT)
