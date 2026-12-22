"""Capteur de diagnostic : le modèle qui répond en ce moment."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AssistFrConfigEntry, Runtime
from .const import DOMAIN, MODELS


async def async_setup_entry(hass: HomeAssistant, entry: AssistFrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ActiveModelSensor(entry)])


class ActiveModelSensor(SensorEntity):
    """Modèle en service. Pendant un changement ou après un échec, il peut différer de celui choisi dans les options."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "active_model"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(MODELS)

    def __init__(self, entry: AssistFrConfigEntry) -> None:
        self._runtime: Runtime = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_active_model"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": entry.title, "entry_type": "service"}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._runtime.async_listen(self.async_write_ha_state))

    @property
    def native_value(self) -> str | None:
        return self._runtime.active_model

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "version": self._runtime.active_version,
            "selected_model": self._runtime.requested,
            "status": self._runtime.status,
        }
