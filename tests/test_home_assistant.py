"""Chaque appel à Home Assistant est exécuté au moins une fois, avec ses vraies actions et ses vrais registres.

Home Assistant n'annonce une fonction bientôt retirée qu'au moment où elle est appelée (voir deprecations.py).
"""
from datetime import timedelta

import pytest
from pytest_homeassistant.common import MockConfigEntry, setup_test_component_platform

from homeassistant.components import conversation
from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.components.weather import WeatherEntity, WeatherEntityFeature
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, floor_registry as fr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.assist_fr_offline.conversation import _name
from custom_components.assist_fr_offline.snapshot import HassIO, build_snapshot

from .test_integration import AGENT, DOMAIN, _say, setup  # noqa: F401


class Liste(TodoListEntity):
    _attr_name = "Courses"
    _attr_supported_features = TodoListEntityFeature.CREATE_TODO_ITEM
    _attr_todo_items = [TodoItem(summary="Pain", uid="1", status=TodoItemStatus.NEEDS_ACTION)]


class Meteo(WeatherEntity):
    _attr_name = "Maison"
    _attr_condition = "sunny"
    _attr_native_temperature = 12
    _attr_native_temperature_unit = "°C"
    _attr_supported_features = WeatherEntityFeature.FORECAST_DAILY

    async def async_forecast_daily(self):
        return [{"datetime": dt_util.now().isoformat(), "condition": "rainy", "native_temperature": 14, "native_templow": 6}]


class Agenda(CalendarEntity):
    _attr_name = "Famille"

    @property
    def event(self):
        return None

    async def async_get_events(self, hass, start_date, end_date):
        return [CalendarEvent(start=start_date, end=start_date + timedelta(hours=1), summary="Dentiste")]


async def test_readings_use_real_actions(hass: HomeAssistant) -> None:
    """Listes, prévisions et agenda sont lus par les vraies actions de Home Assistant."""
    assert await async_setup_component(hass, "homeassistant", {})
    for domain, entity in (("todo", Liste()), ("weather", Meteo()), ("calendar", Agenda())):
        setup_test_component_platform(hass, domain, [entity])
        assert await async_setup_component(hass, domain, {domain: {"platform": "test"}})
    await hass.async_block_till_done()
    io = HassIO(hass)
    items = await hass.async_add_executor_job(io.todo_items, "todo.courses")
    assert [i["summary"] for i in items] == ["Pain"]
    days = await hass.async_add_executor_job(io.forecast, "weather.maison")
    assert [d["condition"] for d in days] == ["rainy"]
    now = io.now()
    events = await hass.async_add_executor_job(
        io.calendar_events, ["calendar.famille"], now.isoformat(), (now + timedelta(days=1)).isoformat()
    )
    assert [e["summary"] for e in events["calendar.famille"]["events"]] == ["Dentiste"]


async def test_snapshot_reads_the_registries(hass: HomeAssistant) -> None:
    """Pièce de l'entité ou, à défaut, de son appareil ; noms de remplacement ; entités techniques à part."""
    assert await async_setup_component(hass, "homeassistant", {})
    floor = fr.async_get(hass).async_create("Rez-de-chaussée", aliases={"En bas"})
    area = ar.async_get(hass).async_create("Atelier", floor_id=floor.floor_id)
    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", "1")})
    dr.async_get(hass).async_update_device(device.id, area_id=area.id)
    registry = er.async_get(hass)
    lamp = registry.async_get_or_create("light", "test", "a", device_id=device.id)
    registry.async_update_entity(lamp.entity_id, aliases=["Néon"])
    led = registry.async_get_or_create("switch", "test", "b", entity_category=EntityCategory.CONFIG)
    registry.async_update_entity(led.entity_id, area_id=area.id)
    for entity in (lamp, led):
        hass.states.async_set(entity.entity_id, "on")
        async_expose_entity(hass, "conversation", entity.entity_id, True)
    snapshot, states = build_snapshot(hass)
    assert snapshot["started"] == min(s.last_changed for s in hass.states.async_all()).isoformat()
    assert snapshot["areas"] == [
        {"id": area.id, "name": "Atelier", "aliases": [], "floor": {"id": floor.floor_id, "name": "Rez-de-chaussée", "level": None, "aliases": ["En bas"]}}
    ]
    found = {e["entity_id"]: e for e in snapshot["all"]}
    assert found[lamp.entity_id]["area"] == area.id and found[lamp.entity_id]["aliases"] == ["Néon"]
    assert found[led.entity_id]["area"] == area.id and found[led.entity_id]["technical"] is True
    assert [e["entity_id"] for e in snapshot["entities"]] == [lamp.entity_id]
    assert set(states) == {lamp.entity_id, led.entity_id}


async def test_failed_action_is_reported(hass: HomeAssistant, setup) -> None:  # noqa: F811
    setup.table = {"allume la lampe du salon": ("turn_on", 0.99)}

    async def refuse(call) -> None:
        raise HomeAssistantError("ampoule injoignable")

    hass.services.async_register("light", "turn_on", refuse)
    response = await _say(hass, "allume la lampe du salon")
    assert response.error_code.value == "failed_to_handle"
    assert "ampoule injoignable" in response.speech["plain"]["speech"]


async def test_agent_without_model_says_so(hass: HomeAssistant, setup) -> None:  # noqa: F811
    hass.config_entries.async_entries(DOMAIN)[0].runtime_data.brain = None
    response = await _say(hass, "allume la lampe du salon")
    assert response.response_type.value == "error"
    assert "en cours de téléchargement" in response.speech["plain"]["speech"]


async def test_agent_language_and_missing_name(hass: HomeAssistant, setup) -> None:  # noqa: F811
    assert conversation.async_get_agent_info(hass, AGENT) is not None
    assert conversation.async_get_conversation_languages(hass, AGENT) == {"fr"}
    assert _name(hass, "light.disparue") == "light.disparue"


async def test_process_needs_a_loaded_entry(hass: HomeAssistant, setup) -> None:  # noqa: F811
    assert await hass.config_entries.async_unload(hass.config_entries.async_entries(DOMAIN)[0].entry_id)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "process", {"text": "bonjour"}, blocking=True, return_response=True)
