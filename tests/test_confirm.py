"""Confirmation des actions sensibles et journal des phrases ratées, dans Home Assistant."""
import re

import pytest
from pytest_homeassistant.common import async_mock_service

from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized

import custom_components.assist_fr_offline.conversation as agent
from custom_components.assist_fr_offline.const import MAX_MISSED

from .test_integration import AGENT, DOMAIN, setup  # noqa: F401 - fixture partagée


@pytest.fixture
async def portail(hass: HomeAssistant, setup):  # noqa: F811
    setup.table = {
        "ouvre le portail": ("open", 0.99),
        "allume la lampe du salon": ("turn_on", 0.99),
        "allume la lampe du bureau": ("turn_on", 0.99),
        "oui": ("unknown", 0.99),
    }
    return async_mock_service(hass, "cover", "open_cover")


async def _talk(hass, text, conversation_id=None):
    result = await conversation.async_converse(hass, text, conversation_id, Context(), language="fr", agent_id=AGENT)
    return result, result.response.speech["plain"]["speech"]


async def _options(hass, **options):
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
    await hass.async_block_till_done()
    return entry


async def _missed(hass, **data):
    return await hass.services.async_call(DOMAIN, "missed_phrases", data, blocking=True, return_response=True)


@pytest.mark.parametrize("answer", ["oui", "Oui.", "OK vas-y !", "d'accord", "oui s'il te plaît"])
async def test_yes_executes_once(hass: HomeAssistant, portail, answer) -> None:
    asked, speech = await _talk(hass, "ouvre le portail")
    assert speech == "J'ouvre le portail : tu confirmes ?" and asked.continue_conversation is True and portail == []
    done, speech = await _talk(hass, answer, asked.conversation_id)
    assert [c.data["entity_id"] for c in portail] == ["cover.portail"]
    assert done.response.response_type.value == "action_done" and done.continue_conversation is False
    await _talk(hass, "oui", asked.conversation_id)
    assert len(portail) == 1


@pytest.mark.parametrize("answer", ["non", "non merci", "Annule", "merci", "oui non", "ouvre les volets oui"])
async def test_anything_else_cancels(hass: HomeAssistant, portail, answer) -> None:
    asked, _ = await _talk(hass, "ouvre le portail")
    await _talk(hass, answer, asked.conversation_id)
    await _talk(hass, "oui", asked.conversation_id)
    assert portail == []


async def test_yes_elsewhere_or_too_late_does_nothing(hass: HomeAssistant, portail, monkeypatch) -> None:
    asked, _ = await _talk(hass, "ouvre le portail")
    await _talk(hass, "oui")  # une autre conversation
    assert portail == []
    monkeypatch.setattr(agent, "CONFIRM_DELAY", -1)
    late, _ = await _talk(hass, "ouvre le portail", asked.conversation_id)
    await _talk(hass, "oui", late.conversation_id)
    assert portail == []


async def test_no_longer_exposed(hass: HomeAssistant, portail) -> None:
    asked, _ = await _talk(hass, "ouvre le portail")
    async_expose_entity(hass, "conversation", "cover.portail", False)
    result, _ = await _talk(hass, "oui", asked.conversation_id)
    assert portail == [] and result.response.response_type.value == "error"


async def test_confirmation_can_be_disabled(hass: HomeAssistant, portail) -> None:
    await _options(hass, confirm_sensitive=False)
    await _talk(hass, "ouvre le portail")
    assert len(portail) == 1


async def test_process_does_not_wait_for_an_answer(hass: HomeAssistant, portail) -> None:
    plan = await hass.services.async_call(DOMAIN, "process", {"text": "ouvre le portail", "execute": True}, blocking=True, return_response=True)
    assert plan["executed"] is True and len(portail) == 1
    assert plan["confirm_question"] == "J'ouvre le portail : tu confirmes ?"


async def test_suggestion_runs_after_yes(hass: HomeAssistant, portail) -> None:
    async_expose_entity(hass, "conversation", "light.cuisine", False)
    lights = async_mock_service(hass, "light", "turn_on")
    asked, speech = await _talk(hass, "allume la lampe du bureau")
    assert speech == "Je n'ai pas trouvé « bureau ». Tu veux dire Lampe du salon ?" and lights == []
    _, speech = await _talk(hass, "oui", asked.conversation_id)
    assert speech == "J'allume la lampe du salon."
    assert [c.data["entity_id"] for c in lights] == ["light.salon"]
    plan = await hass.services.async_call(DOMAIN, "process", {"text": "allume la lampe du bureau", "execute": True}, blocking=True, return_response=True)
    assert plan["executed"] is False and len(lights) == 1


async def test_missed_log_stays_off_on_an_older_install(hass: HomeAssistant, portail, hass_storage) -> None:
    await _talk(hass, "raconte une blague")
    assert await _missed(hass) == {"enabled": False, "count": 0, "phrases": []}
    assert f"{DOMAIN}.missed_phrases" not in hass_storage


async def test_missed_log(hass: HomeAssistant, portail, hass_storage) -> None:
    entry = await _options(hass, log_missed=True)
    async_mock_service(hass, "light", "turn_on")
    await _talk(hass, "raconte une blague avec le code 12 34")
    await _talk(hass, "allume la lampe du bureau")
    await _talk(hass, "allume la lampe du salon")  # comprise : pas notée
    asked, _ = await _talk(hass, "ouvre le portail")
    await _talk(hass, "non", asked.conversation_id)
    log = await _missed(hass, clear=True)
    assert [p["text"] for p in log["phrases"]] == ["raconte une blague avec le code ****", "allume la lampe du bureau", "ouvre le portail"]
    assert [p["reason"] for p in log["phrases"]] == ["inconnu ou confiance faible", "mot inconnu : bureau", "confirmation refusée"]
    assert f"{DOMAIN}.missed_phrases" not in hass_storage  # vidé
    await _talk(hass, "raconte une blague")
    assert f"{DOMAIN}.missed_phrases" in hass_storage
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert f"{DOMAIN}.missed_phrases" not in hass_storage


async def test_missed_log_is_bounded(hass: HomeAssistant, portail) -> None:
    entry = await _options(hass, log_missed=True)
    plan = {"text": "x", "intent": "unknown", "confidence": 0.5}
    for i in range(MAX_MISSED + 3):
        await entry.runtime_data.missed.async_add({**plan, "text": f"phrase {i}"}, "?")
    phrases = (await _missed(hass))["phrases"]
    assert len(phrases) == MAX_MISSED and phrases[-1]["text"] == f"phrase {MAX_MISSED + 2}"


async def test_options_form(hass: HomeAssistant, setup) -> None:  # noqa: F811
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    form = await hass.config_entries.options.async_init(entry.entry_id)
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"model": "complet", "threshold": 0.85, "log_missed": True})
    assert done["data"] == {"model": "complet", "threshold": 0.85, "confirm_sensitive": True, "hand_over": False, "log_missed": True}


async def test_download_from_the_options(hass: HomeAssistant, portail, hass_client_no_auth, hass_client, hass_admin_user) -> None:
    entry = await _options(hass, log_missed=True)
    await _talk(hass, "raconte une blague à l'étage")
    form = await hass.config_entries.options.async_init(entry.entry_id)
    placeholders = form["description_placeholders"]
    assert placeholders["count"] == "1"
    link = re.search(r'href="([^"]+)" target="_blank"', placeholders["link"])[1]
    path = link.split("?")[0]
    anonymous = await hass_client_no_auth()
    assert (await anonymous.get(path)).status == 401
    assert (await anonymous.get(link + "x")).status == 401
    client = await hass_client()
    response = await client.get(path)
    assert response.status == 200
    assert response.headers["Content-Disposition"].startswith('attachment; filename="phrases_ratees_')
    assert [p["text"] for p in (await response.json())["phrases"]] == ["raconte une blague à l'étage"]
    hass_admin_user.groups = []
    assert (await client.get(path)).status == 403


async def test_missed_phrases_action_is_for_administrators(hass, setup, hass_admin_user, hass_read_only_user) -> None:  # noqa: F811
    """Le journal contient des phrases de la maison : un compte ordinaire ne peut ni le lire, ni l'effacer."""
    call = {"blocking": True, "return_response": True}
    with pytest.raises(Unauthorized):
        await hass.services.async_call(DOMAIN, "missed_phrases", {"clear": True}, context=Context(user_id=hass_read_only_user.id), **call)
    assert "phrases" in await hass.services.async_call(DOMAIN, "missed_phrases", {}, context=Context(user_id=hass_admin_user.id), **call)
    assert "phrases" in await hass.services.async_call(DOMAIN, "missed_phrases", {}, **call)
