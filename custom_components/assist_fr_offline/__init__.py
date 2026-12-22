"""Assist FR hors ligne : comprend des commandes en français sans Internet, avec un classifieur local."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_EXECUTE,
    ATTR_TEXT,
    ATTR_THRESHOLD,
    CONF_MODEL,
    CONF_THRESHOLD,
    DEFAULT_MODEL,
    DEFAULT_THRESHOLD,
    DOMAIN,
    MAX_TOKENS,
    MODELS,
    RETRY_DELAY,
    SERVICE_PROCESS,
)
from .core.brain import Brain
from .download import DownloadError, ModelError, async_ensure_model, model_dir
from .snapshot import HassIO, build_snapshot

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.CONVERSATION]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
ISSUE_MODEL = "model_unavailable"
ISSUE_UPDATE = "model_update_failed"

type AssistFrConfigEntry = ConfigEntry[Runtime]

PROCESS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TEXT): cv.string,
        vol.Optional(ATTR_EXECUTE, default=False): cv.boolean,
        vol.Optional(ATTR_THRESHOLD): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=1.0)),
    }
)


@dataclass
class Runtime:
    """État de l'intégration pour une entrée de configuration."""

    hass: HomeAssistant
    entry: ConfigEntry
    brain: Brain | None = None
    error: str | None = None
    cancel_retry: CALLBACK_TYPE | None = None
    io: HassIO = field(init=False)

    def __post_init__(self) -> None:
        self.io = HassIO(self.hass)

    @property
    def threshold(self) -> float:
        return float(self.entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD))

    @property
    def model(self) -> str:
        return self.entry.options.get(CONF_MODEL, self.entry.data.get(CONF_MODEL, DEFAULT_MODEL))

    async def async_load(self) -> None:
        """Télécharge le modèle s'il manque, le vérifie et le charge.

        Pendant une mise à jour, le modèle précédent répond en attendant, s'il convient encore à cette version.
        Un téléchargement raté est retenté toutes les heures, sans recharger l'intégration.
        """
        self.cancel_retry = None
        try:
            directory = await async_ensure_model(self.hass, self.model, self._async_use_previous)
            await self._async_use(directory, MODELS[self.model]["files"])
        except (ModelError, OSError, ValueError, KeyError) as err:
            self._report(err)
            # Une empreinte fausse ou un disque plein ne s'arrangent pas seuls : pas de nouvel essai, pour ne pas
            # retélécharger des centaines de Mo toutes les heures.
            if isinstance(err, DownloadError):
                self.cancel_retry = async_call_later(self.hass, RETRY_DELAY, self._async_retry)
            return
        for issue in (ISSUE_MODEL, ISSUE_UPDATE):
            ir.async_delete_issue(self.hass, DOMAIN, issue)
        self.error = None

    async def _async_retry(self, _now: datetime) -> None:
        self.entry.async_create_background_task(self.hass, self.async_load(), f"{DOMAIN}_load")

    def stop(self) -> None:
        """Annule le nouvel essai prévu, quand l'intégration est déchargée."""
        if self.cancel_retry is not None:
            self.cancel_retry()
            self.cancel_retry = None

    async def _async_use(self, directory: Path, files: dict[str, str]) -> None:
        """Charge le modèle du dossier et le met en service."""
        from .engine import NumpyClassifier  # import tardif : numpy et tokenizers hors de la boucle d'événements

        weights = next(name for name in files if name.endswith((".safetensors", ".onnx")))
        classifier = await self.hass.async_add_executor_job(NumpyClassifier, directory, MAX_TOKENS, weights)
        self.brain = Brain(classifier)
        _LOGGER.info("Modèle « %s » chargé (%d intentions)", self.model, len(classifier.labels))

    async def _async_use_previous(self, directory: Path, files: dict[str, str]) -> None:
        """Met en service le modèle précédent, le temps de télécharger le nouveau."""
        if self.brain is not None:  # nouvel essai : il répond déjà
            return
        try:
            await self._async_use(directory, files)
        except (OSError, ValueError, KeyError) as err:
            _LOGGER.warning("Modèle précédent inutilisable : %s", err)
            return
        _LOGGER.info("Le modèle précédent reste en service pendant le téléchargement du nouveau")

    def _report(self, err: Exception) -> None:
        """Signale l'échec : simple avertissement si le modèle précédent répond encore, erreur sinon."""
        repeated = self.error == str(err)  # une panne qui dure n'est écrite qu'une fois dans le journal
        self.error = str(err)
        if self.brain is None:
            issue, other, severity = ISSUE_MODEL, ISSUE_UPDATE, ir.IssueSeverity.ERROR
            level, text = logging.ERROR, "Modèle indisponible : %s"
        else:
            issue, other, severity = ISSUE_UPDATE, ISSUE_MODEL, ir.IssueSeverity.WARNING
            level, text = logging.WARNING, "Nouveau modèle indisponible, le précédent reste en service : %s"
        _LOGGER.log(logging.DEBUG if repeated else level, text, err)
        ir.async_delete_issue(self.hass, DOMAIN, other)
        ir.async_create_issue(
            self.hass, DOMAIN, issue, is_fixable=False, severity=severity,
            translation_key=issue,
            translation_placeholders={
                "error": str(err),
                "folder": str(model_dir(self.hass, self.model)),
                "files": ", ".join(MODELS[self.model]["files"]),
            },
        )

    async def async_plan(self, text: str, threshold: float | None = None) -> dict[str, Any]:
        """Rend le plan du cœur pour une phrase : appels à faire, réponse à dire ou raison du refus."""
        if self.brain is None:
            raise HomeAssistantError(self.error or "Le modèle est en cours de téléchargement ou de chargement.")
        reg, states = build_snapshot(self.hass)
        plan = await self.hass.async_add_executor_job(
            self.brain.process, text, reg, states, threshold if threshold is not None else self.threshold, self.io
        )
        plan["alternatives"] = [list(a) for a in plan.get("alternatives", [])]
        _LOGGER.debug("Plan : %s", {k: v for k, v in plan.items() if k != "text"})
        return plan

    async def async_execute(self, plan: dict[str, Any], context=None) -> list[str]:
        """Exécute les appels d'un plan. Rend la liste des échecs (vide si tout s'est bien passé)."""
        failures = []
        for call in plan.get("calls", []):
            domain, service = call["service"].split(".", 1)
            try:
                await self.hass.services.async_call(
                    domain, service, {"entity_id": call["entity_id"], **call.get("data", {})}, blocking=True, context=context
                )
            except (HomeAssistantError, vol.Invalid) as err:
                failures.append(f"{call['entity_id']} : {err}")
        return failures


def _runtime(hass: HomeAssistant) -> Runtime:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError("Assist FR hors ligne n'est pas configuré.")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Enregistre l'action qui rend le plan d'une phrase (et l'exécute sur demande)."""

    async def process(call: ServiceCall) -> ServiceResponse:
        runtime = _runtime(hass)
        plan = await runtime.async_plan(call.data[ATTR_TEXT], call.data.get(ATTR_THRESHOLD))
        plan["executed"] = False
        if call.data[ATTR_EXECUTE] and plan.get("calls"):
            plan["failures"] = await runtime.async_execute(plan, call.context)
            plan["executed"] = True
        return plan

    hass.services.async_register(DOMAIN, SERVICE_PROCESS, process, schema=PROCESS_SCHEMA, supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> bool:
    runtime = Runtime(hass, entry)
    entry.runtime_data = runtime
    # Le téléchargement peut être long (273 Mo) : il se fait en tâche de fond, l'agent répond dès que le modèle est prêt.
    entry.async_create_background_task(hass, runtime.async_load(), f"{DOMAIN}_load")
    entry.async_on_unload(runtime.stop)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: AssistFrConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
