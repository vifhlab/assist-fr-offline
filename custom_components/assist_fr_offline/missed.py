"""Journal local des phrases ratées, à activer ou non dès l'installation.

Il sert à savoir ce que l'intégration n'a pas compris. Il reste dans le dossier `.storage` de Home Assistant (donc aussi
dans ses sauvegardes), n'est jamais envoyé, et ne garde que les phrases les plus récentes.
"""
from __future__ import annotations

import asyncio
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_MISSED

# Quatre chiffres ou plus, même séparés (« 1 2 3 4 », « 12-34 ») : peut-être un code d'alarme ou de serrure
_CODE = re.compile(r"\d(?:[ .-]?\d){3,}")


class MissedLog:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[list[dict[str, Any]]] = Store(hass, 1, f"{DOMAIN}.missed_phrases", private=True)
        self._lock = asyncio.Lock()

    async def async_list(self) -> list[dict[str, Any]]:
        """Les phrases gardées, de la plus ancienne à la plus récente."""
        return await self._store.async_load() or []

    async def async_add(self, plan: dict[str, Any], reason: str) -> None:
        async with self._lock:
            phrases = await self.async_list()
            phrases.append(
                {
                    "date": dt_util.now().isoformat(timespec="seconds"),
                    "text": _CODE.sub("****", plan["text"]),
                    "reason": _CODE.sub("****", reason),
                    "intent": plan["intent"],
                    "confidence": plan["confidence"],
                    "alternatives": [[name, round(float(conf), 3)] for name, conf in plan.get("alternatives", [])],
                }
            )
            await self._store.async_save(phrases[-MAX_MISSED:])

    async def async_clear(self) -> None:
        async with self._lock:
            await self._store.async_remove()
