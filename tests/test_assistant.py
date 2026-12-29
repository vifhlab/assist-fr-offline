"""L'assistant vocal est créé une seule fois, sans toucher aux autres, et revient à Home Assistant sans l'intégration."""
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.components import assist_pipeline, stt, tts
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.assist_fr_offline.const import DATA_ASSISTANT, DOMAIN

NAME = "Assist FR hors ligne"


@pytest.fixture
async def assist(hass: HomeAssistant, fake_model, tmp_path, monkeypatch) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    monkeypatch.setattr(tts, "DEFAULT_CACHE_DIR", str(tmp_path))
    assert await async_setup_component(hass, "assist_pipeline", {})


@pytest.fixture
async def entry(hass: HomeAssistant, assist) -> MockConfigEntry:
    hass.config.language = "fr"
    entry = MockConfigEntry(domain=DOMAIN, title=NAME, options={"model": "complet", "threshold": 0.85})
    entry.add_to_hass(hass)
    await _start(hass, entry)
    return entry


class Voix(tts.TextToSpeechEntity):
    _attr_name = "Voix"
    _attr_default_language = "fr"

    def __init__(self, language: str) -> None:
        self._attr_supported_languages = [language]


class Oreille(stt.SpeechToTextEntity):
    _attr_name = "Oreille"
    supported_languages = ["fr"]
    supported_formats = supported_codecs = supported_bit_rates = supported_sample_rates = supported_channels = []

    async def async_process_audio_stream(self, metadata, stream):
        raise NotImplementedError


async def _start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


def _store(hass: HomeAssistant):
    return hass.data[assist_pipeline.DOMAIN].pipeline_store


def _ours(hass: HomeAssistant) -> list[assist_pipeline.Pipeline]:
    return [p for p in assist_pipeline.async_get_pipelines(hass) if p.name == NAME]


async def test_assistant_is_added(hass: HomeAssistant, entry) -> None:
    (assistant,) = _ours(hass)
    agent = er.async_get(hass).async_get_entity_id("conversation", DOMAIN, entry.entry_id)
    assert (assistant.conversation_engine, assistant.conversation_language, assistant.language) == (agent, "fr", "fr")
    assert entry.data[DATA_ASSISTANT] == assistant.id
    assert assist_pipeline.async_get_pipeline(hass).id != assistant.id  # le préféré ne change pas


async def test_deleted_assistant_does_not_come_back(hass: HomeAssistant, entry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    await _start(hass, entry)
    assert len(_ours(hass)) == 1
    await _store(hass).async_delete_item(entry.data[DATA_ASSISTANT])
    await hass.config_entries.async_unload(entry.entry_id)
    await _start(hass, entry)
    assert _ours(hass) == []


async def test_existing_assistant_is_kept(hass: HomeAssistant, entry) -> None:
    """Quelqu'un qui a déjà fait son assistant à la main n'en reçoit pas un second, et le garde."""
    (assistant,) = _ours(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(entry, data={})
    await _start(hass, entry)
    assert [p.id for p in _ours(hass)] == [assistant.id]
    assert entry.data[DATA_ASSISTANT] is None
    await hass.config_entries.async_remove(entry.entry_id)
    assert len(_ours(hass)) == 1


@pytest.mark.parametrize("preferred", [False, True])
async def test_assistant_goes_back_to_home_assistant(hass: HomeAssistant, entry, preferred) -> None:
    """Sans l'intégration, l'assistant reste et répond avec l'agent de Home Assistant, préféré ou non."""
    if preferred:
        _store(hass).async_set_preferred_item(entry.data[DATA_ASSISTANT])
    await hass.config_entries.async_remove(entry.entry_id)
    (assistant,) = _ours(hass)
    assert (assistant.id, assistant.conversation_engine) == (entry.data[DATA_ASSISTANT], "conversation.home_assistant")


async def test_missed_phrases_are_cleared_even_if_the_assistant_fails(hass: HomeAssistant, entry, hass_storage, monkeypatch) -> None:
    await entry.runtime_data.missed.async_add({"text": "phrase", "intent": "unknown", "confidence": 0.5}, "essai")
    key = f"{DOMAIN}.missed_phrases"
    assert key in hass_storage

    async def broken(*args, **kwargs):
        raise RuntimeError("essai")

    monkeypatch.setattr(assist_pipeline, "async_update_pipeline", broken)
    await hass.config_entries.async_remove(entry.entry_id)
    assert key not in hass_storage


async def test_assistant_with_another_agent_is_kept(hass: HomeAssistant, entry) -> None:
    await assist_pipeline.async_update_pipeline(hass, _ours(hass)[0], conversation_engine="conversation.home_assistant")
    await hass.config_entries.async_remove(entry.entry_id)
    assert len(_ours(hass)) == 1


@pytest.mark.parametrize(("language", "voice"), [("fr", "tts.voix"), ("de", None)])
async def test_default_voice_is_used_if_it_speaks_french(hass: HomeAssistant, assist, language, voice) -> None:
    hass.config.language = "fr"
    await hass.data[tts.DOMAIN].async_add_entities([Voix(language)])
    await hass.data[stt.DOMAIN].async_add_entities([Oreille()])
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    await _start(hass, entry)
    (assistant,) = _ours(hass)
    assert (assistant.stt_engine, assistant.stt_language) == ("stt.oreille", "fr")
    assert assistant.tts_engine == voice


async def test_home_assistant_in_another_language(hass: HomeAssistant, assist) -> None:
    assert hass.config.language == "en"
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    await _start(hass, entry)
    (assistant,) = _ours(hass)
    assert (assistant.language, assistant.stt_engine, assistant.tts_engine) == ("fr", None, None)


async def test_without_voice_assistants(hass: HomeAssistant, fake_model) -> None:
    """Une installation sans les assistants vocaux démarre quand même, et rien n'est noté pour plus tard."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    await _start(hass, entry)
    assert DATA_ASSISTANT not in entry.data
