"""Pont entre Home Assistant et le cœur : registre, états et lectures."""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, floor_registry as fr
from homeassistant.util import dt as dt_util

from .const import DOMAINS

ASSISTANT = "conversation"
_TIMEOUT = 15


@callback
def build_snapshot(hass: HomeAssistant) -> tuple[dict[str, Any], dict[str, Any]]:
    """Registre et états des entités exposées à Assist, dans la forme attendue par le cœur.

    Rien de ce qui n'est pas exposé à Assist n'est transmis, ni en lecture ni en action.
    """
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    floors = {f.floor_id: {"id": f.floor_id, "name": f.name, "level": f.level, "aliases": sorted(f.aliases)} for f in fr.async_get(hass).async_list_floors()}
    areas = [
        {"id": a.id, "name": a.name, "aliases": sorted(a.aliases), "floor": floors.get(a.floor_id)}
        for a in ar.async_get(hass).async_list_areas()
    ]
    entities: list[dict[str, Any]] = []
    everything: list[dict[str, Any]] = []
    states: dict[str, Any] = {}
    for state in hass.states.async_all():
        eid = state.entity_id
        if not async_should_expose(hass, ASSISTANT, eid):
            continue
        entry = ent_reg.async_get(eid)
        area = None
        aliases: list[str] = []
        technical = False
        if entry is not None:
            area = entry.area_id
            if area is None and entry.device_id and (device := dev_reg.async_get(entry.device_id)):
                area = device.area_id
            aliases = [a.strip() for a in entry.aliases if isinstance(a, str) and a.strip()]
            technical = bool(entry.entity_category or entry.hidden_by)
        item = {
            "entity_id": eid,
            "domain": state.domain,
            "name": state.attributes.get("friendly_name") or state.name or eid,
            "area": area,
            "aliases": aliases,
            "exposed": True,
            "technical": technical,
        }
        everything.append(item)
        if state.domain in DOMAINS and not technical:
            entities.append(item)
        states[eid] = {
            "state": state.state,
            "attributes": dict(state.attributes),
            "last_changed": state.last_changed.isoformat(),
        }
    # Home Assistant ne garde pas les dates d'un démarrage à l'autre : la plus ancienne donne le démarrage, à peu près
    started = min((s.last_changed for s in hass.states.async_all()), default=None)
    return {"areas": areas, "entities": entities, "all": everything, "started": started and started.isoformat()}, states


class HassIO:
    """Lectures demandées par le cœur. Appelé depuis un fil d'exécution, jamais depuis la boucle d'événements."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    def _call(self, domain: str, service: str, data: dict[str, Any], entity_id: str | list[str]) -> dict[str, Any]:
        future = asyncio.run_coroutine_threadsafe(
            self.hass.services.async_call(
                domain, service, data, target={"entity_id": entity_id}, blocking=True, return_response=True
            ),
            self.hass.loop,
        )
        return future.result(_TIMEOUT) or {}

    def now(self) -> datetime:
        return dt_util.now()

    def todo_items(self, entity_id: str) -> list[dict[str, Any]]:
        return self._call("todo", "get_items", {}, entity_id).get(entity_id, {}).get("items", [])

    def forecast(self, entity_id: str, kind: str = "daily") -> list[dict[str, Any]]:
        return self._call("weather", "get_forecasts", {"type": kind}, entity_id).get(entity_id, {}).get("forecast", [])

    def calendar_events(self, entity_ids: list[str], start: str, end: str) -> dict[str, Any]:
        return self._call("calendar", "get_events", {"start_date_time": start, "end_date_time": end}, entity_ids)
