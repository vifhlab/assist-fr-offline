"""L'intégration dans Home Assistant : agent de conversation et action « process »."""
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import Context, HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.assist_fr_offline import const

DOMAIN = "assist_fr_offline"
AGENT = "conversation.assist_fr_hors_ligne"
NEWEST, OLDER = const.model_versions(const.DEFAULT_MODEL)


@pytest.fixture
async def setup(hass: HomeAssistant, fake_model):
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    hass.states.async_set("light.salon", "off", {"friendly_name": "Lampe du salon"})
    hass.states.async_set("light.cuisine", "off", {"friendly_name": "Lampe de la cuisine"})
    hass.states.async_set("light.cachee", "off", {"friendly_name": "Lampe du bureau"})
    hass.states.async_set("cover.portail", "closed", {"friendly_name": "Portail", "device_class": "gate"})
    hass.states.async_set("sensor.t", "20.5", {"friendly_name": "Thermomètre salon", "device_class": "temperature", "unit_of_measurement": "°C"})
    for eid, exposed in (("light.salon", True), ("light.cuisine", True), ("light.cachee", False), ("cover.portail", True), ("sensor.t", True)):
        async_expose_entity(hass, "conversation", eid, exposed)
    entry = MockConfigEntry(domain=DOMAIN, title="Assist FR hors ligne", options={"model": "complet", "threshold": 0.85})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.brain is not None
    return fake_model


async def _say(hass, text):
    result = await conversation.async_converse(hass, text, None, Context(), language="fr", agent_id=AGENT)
    return result.response


async def test_agent_executes_action(hass: HomeAssistant, setup) -> None:
    setup.table = {"allume la lampe du salon": ("turn_on", 0.99)}
    calls = async_mock_service(hass, "light", "turn_on")
    response = await _say(hass, "allume la lampe du salon")
    assert [c.data["entity_id"] for c in calls] == ["light.salon"]
    assert response.response_type.value == "action_done"
    assert response.speech["plain"]["speech"] == "J'allume la lampe du salon."


async def test_agent_ignores_unexposed_entities(hass: HomeAssistant, setup) -> None:
    setup.table = {"allume la lampe du bureau": ("turn_on", 0.99)}
    calls = async_mock_service(hass, "light", "turn_on")
    response = await _say(hass, "allume la lampe du bureau")
    # L'entité non exposée n'est ni pilotée ni citée ; l'agent demande de préciser parmi les lampes exposées.
    assert calls == []
    speech = response.speech["plain"]["speech"]
    assert "Lampe du bureau" not in speech
    assert "pas trouvé « bureau »" in speech
    assert "Lampe du salon" in speech and "Lampe de la cuisine" in speech


async def test_agent_answers_question(hass: HomeAssistant, setup) -> None:
    setup.table = {"quelle température dans le salon": ("query_temperature", 0.8)}
    response = await _say(hass, "quelle température dans le salon")
    assert response.response_type.value == "query_answer"
    assert "20.5" in response.speech["plain"]["speech"]


async def test_security_action_needs_high_confidence(hass: HomeAssistant, setup) -> None:
    setup.table = {"ouvre le portail": ("open", 0.93)}
    calls = async_mock_service(hass, "cover", "open_cover")
    response = await _say(hass, "ouvre le portail")
    assert calls == []
    assert response.response_type.value == "error"
    setup.table = {"ouvre le portail": ("open", 0.97)}
    response = await _say(hass, "ouvre le portail")
    assert calls == []
    assert response.speech["plain"]["speech"] == "J'ouvre le portail : tu confirmes ?"


async def test_unknown_sentence(hass: HomeAssistant, setup) -> None:
    response = await _say(hass, "raconte une blague")
    assert response.response_type.value == "error"
    assert response.error_code.value == "no_intent_match"


async def test_process_action_returns_plan_without_executing(hass: HomeAssistant, setup) -> None:
    setup.table = {"allume la lampe du salon": ("turn_on", 0.99)}
    calls = async_mock_service(hass, "light", "turn_on")
    plan = await hass.services.async_call(DOMAIN, "process", {"text": "allume la lampe du salon"}, blocking=True, return_response=True)
    assert plan["handled"] is True and plan["executed"] is False
    assert plan["calls"] == [{"service": "light.turn_on", "entity_id": "light.salon", "data": {}}]
    assert calls == []
    plan = await hass.services.async_call(DOMAIN, "process", {"text": "allume la lampe du salon", "execute": True}, blocking=True, return_response=True)
    assert plan["executed"] is True and len(calls) == 1


async def test_config_flow(hass: HomeAssistant, fake_model) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    assert result["description_placeholders"] == {"version": NEWEST}
    assert _version_field(result) == (NEWEST, [NEWEST, OLDER])
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"model": "petit", "threshold": 0.9})
    assert result["type"] == "create_entry"
    assert result["options"] == {"model": "petit", "threshold": 0.9, "confirm_sensitive": True, "hand_over": False, "log_missed": True}


def _version_field(result):
    """Version proposée par défaut dans le formulaire, et liste du menu."""
    for key, field in result["data_schema"].schema.items():
        if key == "model_version":
            return key.default(), field.config["options"]
    raise AssertionError("pas de choix de version")


async def test_install_with_an_older_version(hass: HomeAssistant, fake_model) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"model": "petit-int8", "model_version": OLDER})
    assert result["options"]["model"] == "petit-int8"
    assert result["options"]["model_version"] == OLDER


async def test_options_offer_both_versions(hass: HomeAssistant, setup) -> None:
    """Le menu montre la version en service ; la plus récente n'est pas enregistrée, pour suivre les mises à jour."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    for shown, chosen, saved in ((NEWEST, OLDER, OLDER), (OLDER, OLDER, OLDER), (OLDER, NEWEST, None), (NEWEST, NEWEST, None)):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert _version_field(result) == (shown, [NEWEST, OLDER])
        await hass.config_entries.options.async_configure(result["flow_id"], {"model": "complet", "model_version": chosen})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.options.get("model_version") == saved
        assert entry.runtime_data.active["version"] == chosen
