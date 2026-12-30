"""Confie à Home Assistant une phrase que l'intégration n'a pas comprise, si l'option est activée.

Home Assistant agit sans demander confirmation. Ce qui touche à l'alarme et aux accès ne lui est donc jamais confié.
"""
from __future__ import annotations

from homeassistant.components import conversation
from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent

from .core.words import ACCESS_CLASSES, norm
from .snapshot import build_snapshot

SENSITIVE_INTENTS = {"alarm_arm", "alarm_disarm", "lock", "unlock", "open"}  # reconnues, mais pas assez sûres pour agir
SENSITIVE_DOMAINS = {"alarm_control_panel", "lock", "camera", "siren"}
SENSITIVE_CLASSES = set(ACCESS_CLASSES)


def _values(result, slot: str) -> set[str]:
    """Ce que Home Assistant a compris pour une partie de la phrase : une valeur ou une liste."""
    value = result.entities[slot].value if slot in result.entities else []
    return {str(v) for v in (value if isinstance(value, list) else [value])}


async def async_ask_home_assistant(
    hass: HomeAssistant, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog, plan: dict
) -> intent.IntentResponse | None:
    """La réponse de Home Assistant, ou None s'il ne connaît pas non plus la phrase."""
    if plan.get("intent") in SENSITIVE_INTENTS:
        return None
    reg, states = build_snapshot(hass)
    sensitive = {
        norm(name)
        for e in reg["all"]
        if e["domain"] in SENSITIVE_DOMAINS
        or (e["domain"] == "cover" and states.get(e["entity_id"], {}).get("attributes", {}).get("device_class") in SENSITIVE_CLASSES)
        for name in [e["name"], *e.get("aliases", [])]
    }

    def refused(result) -> bool:
        """Vrai pour une action, pas une question, sur un appareil sensible."""
        if result.intent.name == intent.INTENT_GET_STATE:
            return False
        if "name" not in result.entities and "device_class" not in result.entities and "cover" in _values(result, "domain"):
            return True  # « ouvre tout » : un portail ou un garage peut en faire partie
        return bool(
            SENSITIVE_DOMAINS & _values(result, "domain")
            or SENSITIVE_CLASSES & _values(result, "device_class")
            or sensitive & {norm(name) for name in _values(result, "name")}
        )

    return await conversation.async_handle_intents(hass, user_input, chat_log, intent_filter=refused)
