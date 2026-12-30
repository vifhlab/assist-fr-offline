"""Agent de conversation Assist : comprend la phrase, agit, répond en français."""
from __future__ import annotations

import re
from typing import Any, Literal

from homeassistant.components import conversation
from homeassistant.components.conversation import AssistantContent, ChatLog, ConversationInput, ConversationResult
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONFIRM_DELAY, DOMAIN
from .core.speech import say
from .core.words import norm
from .handover import async_ask_home_assistant
from .runtime import AssistFrConfigEntry, Runtime
from .snapshot import ASSISTANT

# Réponse entière à une demande de confirmation : « oui », « ok vas-y », « non merci »… Toute autre phrase annule la demande.
_YES = r"oui|ouais|yes|ok|okay|d accord|vas y|allez y|allez|je confirme|confirme|confirmer|bien sur|c est ca|exactement|stp|svp|s il te plait|merci"
_NO = r"non|no|nan|annule|annuler|laisse tomber|laisse|surtout pas|pas maintenant|rien|arrete|stop|merci"
YES = re.compile(rf"(?!(?:merci|stp|svp|s il te plait)\b)(?:{_YES})(?: (?:{_YES}))*")
NO = re.compile(rf"(?!merci\b)(?:{_NO})(?: (?:{_NO}))*")


async def async_setup_entry(hass: HomeAssistant, entry: AssistFrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([AssistFrConversationEntity(entry)])


class AssistFrConversationEntity(conversation.ConversationEntity):
    """Agent de conversation en français, sans Internet."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, entry: AssistFrConfigEntry) -> None:
        self._runtime: Runtime = entry.runtime_data
        self._pending: dict[str, tuple[float, dict[str, Any]]] = {}  # conversation -> (heure limite, plan à confirmer)
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": entry.title, "entry_type": "service"}

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return ["fr"]

    async def _async_handle_message(self, user_input: ConversationInput, chat_log: ChatLog) -> ConversationResult:
        response = intent.IntentResponse(language=user_input.language)
        ask = False
        native = None
        try:
            plan = await self._async_answer(user_input.text, chat_log.conversation_id)
            if plan is None:
                plan = self._ask_first(await self._runtime.async_plan(user_input.text), chat_log.conversation_id)
            if self._runtime.hand_over and not plan.get("handled"):
                native = await async_ask_home_assistant(self.hass, user_input, chat_log, plan)
        except HomeAssistantError as err:
            response.async_set_error(intent.IntentResponseErrorCode.UNKNOWN, str(err))
            plan = None
        if native is not None:
            response = native
        elif plan is None:
            pass
        elif plan.get("calls"):
            failures = await self._runtime.async_execute(plan, user_input.context)
            targets = [
                intent.IntentResponseTarget(name=_name(self.hass, c["entity_id"]), type=intent.IntentResponseTargetType.ENTITY, id=c["entity_id"])
                for c in plan["calls"]
            ]
            if failures:
                names = {t.id: t.name for t in targets}
                done = [c for c in plan["calls"] if c["entity_id"] not in failures]
                failed = " ; ".join(f"{names[entity_id]} : {error}" for entity_id, error in failures.items())
                response.async_set_error(
                    intent.IntentResponseErrorCode.FAILED_TO_HANDLE, (say(done, names) + " " if done else "") + f"Échec : {failed}"
                )
            else:
                response.async_set_results(success_results=targets)
                response.async_set_speech(plan.get("confirm") or say(plan["calls"], {t.id: t.name for t in targets}))
        elif plan.get("handled") and plan.get("reply"):
            ask = bool(plan.get("ask"))
            response.response_type = intent.IntentResponseType.QUERY_ANSWER
            response.async_set_speech(plan["reply"])
        else:
            response.async_set_error(
                intent.IntentResponseErrorCode.NO_INTENT_MATCH, f"Pas compris ({plan.get('reason', '?')}). Reformule, ou dis « aide »."
            )
        speech = response.speech.get("plain", {}).get("speech", "")
        chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=user_input.agent_id, content=speech))
        return ConversationResult(response=response, conversation_id=chat_log.conversation_id, continue_conversation=ask)

    def _ask_first(self, plan: dict[str, Any], conversation_id: str) -> dict[str, Any]:
        """Remplace les appels par une question si une confirmation est nécessaire, et retient ce qu'un « oui » fera."""
        now = self.hass.loop.time()
        self._pending = {k: v for k, v in self._pending.items() if v[0] > now}
        calls = plan.get("suggestion")
        if plan.get("confirm_question") and self._runtime.confirm_sensitive:
            calls = plan["calls"]
            plan = {**plan, "calls": [], "ask": True, "reply": plan["confirm_question"]}
        if calls:
            self._pending[conversation_id] = (now + CONFIRM_DELAY, {**plan, "calls": calls})
        return plan

    async def _async_answer(self, text: str, conversation_id: str) -> dict[str, Any] | None:
        """Plan de la réponse à la question posée juste avant, ou None si la phrase est une nouvelle demande."""
        limit, plan = self._pending.pop(conversation_id, (0, None))
        if plan is None or limit <= self.hass.loop.time():
            return None
        answer = norm(text)
        if NO.fullmatch(answer):
            if plan.get("confirm_question"):
                await self._runtime.async_log_missed(plan, "confirmation refusée")
            return {"handled": True, "reply": "D'accord, je ne fais rien."}
        if not YES.fullmatch(answer):
            return None
        if not all(async_should_expose(self.hass, ASSISTANT, c["entity_id"]) for c in plan["calls"]):
            return {"handled": False, "reason": "appareil qui n'est plus exposé à Assist"}
        return plan


def _name(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    return state.name if state else entity_id
