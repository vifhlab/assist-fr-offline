"""Phrases passées à Home Assistant quand l'intégration n'a pas compris (option désactivée par défaut)."""
import pytest
from pytest_homeassistant.common import async_mock_service

from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import HomeAssistant

from .test_confirm import _missed, _options, _talk
from .test_integration import setup  # noqa: F401 - fixture partagée


@pytest.fixture
async def house(hass: HomeAssistant, setup):  # noqa: F811
    """Aucune phrase n'est comprise par l'intégration, sauf celles que le test ajoute."""
    hass.states.async_set("lock.essai", "locked", {"friendly_name": "Serrure"})
    hass.states.async_set("cover.essai", "closed", {"friendly_name": "Volet", "device_class": "shutter"})
    for entity in ("lock.essai", "cover.essai"):
        async_expose_entity(hass, "conversation", entity, True)
    setup.table = {}
    await _options(hass, hand_over=True)
    return setup


async def test_home_assistant_takes_over(hass: HomeAssistant, house) -> None:
    calls = async_mock_service(hass, "light", "turn_on")
    result, speech = await _talk(hass, "allume Lampe du salon")
    assert [c.data["entity_id"] for c in calls] in (["light.salon"], [["light.salon"]])
    assert result.response.response_type.value == "action_done" and "Pas compris" not in speech


async def test_off_by_default(hass: HomeAssistant, house) -> None:
    await _options(hass, hand_over=False)
    calls = async_mock_service(hass, "light", "turn_on")
    _, speech = await _talk(hass, "allume Lampe du salon")
    assert calls == [] and speech.startswith("Pas compris")


async def test_nobody_understands(hass: HomeAssistant, house) -> None:
    await _options(hass, log_missed=True)
    result, speech = await _talk(hass, "raconte une blague")
    assert speech.startswith("Pas compris") and result.response.error_code.value == "no_intent_match"
    assert (await _missed(hass))["count"] == 1


async def test_a_shutter_opens_but_not_a_gate_nor_a_lock(hass: HomeAssistant, house) -> None:
    opened = async_mock_service(hass, "cover", "open_cover")
    unlocked = async_mock_service(hass, "lock", "unlock")
    await _talk(hass, "ouvre Volet")
    assert len(opened) == 1
    for text in ("ouvre Portail", "ouvre le portail", "déverrouille Serrure", "déverrouille la serrure"):
        _, speech = await _talk(hass, text)
        assert speech.startswith("Pas compris"), text
    assert len(opened) == 1 and unlocked == []


async def test_a_sensitive_intent_is_never_handed_over(hass: HomeAssistant, house) -> None:
    house.table = {"ouvre Volet": ("open", 0.5)}
    opened = async_mock_service(hass, "cover", "open_cover")
    _, speech = await _talk(hass, "ouvre Volet")
    assert opened == [] and speech.startswith("Pas compris")


@pytest.mark.parametrize("text", ["allume Lampe du salon dans 10 minutes", "allume Lampe du salon et ouvre Volet"])
async def test_a_refusal_stays_a_refusal(hass: HomeAssistant, house, text) -> None:
    house.table = {text: ("turn_on", 0.99)}
    calls = [async_mock_service(hass, "light", "turn_on"), async_mock_service(hass, "cover", "open_cover")]
    _, speech = await _talk(hass, text)
    assert calls == [[], []] and "je n'ai rien fait" in speech
