"""Assist FR hors ligne : comprend des commandes en français sans Internet, avec un classifieur local."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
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
from .download import DownloadError, ModelError, async_ensure_model, model_dir, remove_other_models
from .snapshot import HassIO, build_snapshot

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.CONVERSATION, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
ISSUE_MODEL = "model_unavailable"
ISSUE_UPDATE = "model_update_failed"

STATUS_READY = "ready"  # le modèle choisi est en service
STATUS_LOADING = "loading"  # téléchargement, vérification ou chargement en cours
STATUS_ERROR = "error"  # le modèle choisi n'a pas pu être obtenu ou chargé
STATUSES = [STATUS_READY, STATUS_LOADING, STATUS_ERROR]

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
    active_model: str | None = None  # celui qui répond en ce moment, pas forcément celui choisi
    active_version: str | None = None
    status: str = STATUS_LOADING
    error: str | None = None
    cancel_retry: CALLBACK_TYPE | None = None
    requested: str | None = None  # modèle en service ou en cours de chargement
    loading: asyncio.Task[None] | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    listeners: set[Callable[[], None]] = field(default_factory=set)
    io: HassIO = field(init=False)

    def __post_init__(self) -> None:
        self.io = HassIO(self.hass)

    @property
    def threshold(self) -> float:
        return float(self.entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD))

    @property
    def model(self) -> str:
        return self.entry.options.get(CONF_MODEL, self.entry.data.get(CONF_MODEL, DEFAULT_MODEL))

    @callback
    def async_listen(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Prévient à chaque changement du modèle actif, du modèle choisi ou de l'état. Rend de quoi se désabonner."""
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)

    @callback
    def _async_set_status(self, status: str) -> None:
        self.status = status
        for listener in list(self.listeners):
            listener()

    @callback
    def async_start_load(self) -> None:
        """Lance le chargement du modèle choisi en tâche de fond, à la place de celui en cours s'il y en a un."""
        self.stop()
        if self.loading is not None:
            self.loading.cancel()
        self.requested = self.model
        self._async_set_status(STATUS_LOADING)
        self.loading = self.entry.async_create_background_task(self.hass, self._async_load(self.requested), f"{DOMAIN}_load")

    async def _async_load(self, model: str) -> None:
        """Télécharge le modèle s'il manque, le vérifie, le met en service, puis efface les autres versions.

        En attendant, l'agent répond avec le modèle déjà en service, ou avec un modèle déjà présent et encore accepté.
        Un téléchargement raté est retenté toutes les heures, sans recharger l'intégration.
        """
        async with self.lock:  # un chargement annulé finit d'abord de ranger ses fichiers
            try:
                on_previous = self._async_use_previous if self.brain is None else None
                directory = await async_ensure_model(self.hass, model, on_previous)
                await self._async_use(directory, MODELS[model])
            except (ModelError, OSError, ValueError, KeyError) as err:
                self._report(err, model)
                # Une empreinte fausse ou un disque plein ne s'arrangent pas seuls : pas de nouvel essai, pour ne pas
                # retélécharger des centaines de Mo toutes les heures.
                if isinstance(err, DownloadError):
                    self.cancel_retry = async_call_later(self.hass, RETRY_DELAY, self._async_retry)
                return
            for issue in (ISSUE_MODEL, ISSUE_UPDATE):
                ir.async_delete_issue(self.hass, DOMAIN, issue)
            self.error = None
            self._async_set_status(STATUS_READY)
            await self.hass.async_add_executor_job(remove_other_models, directory.parent, model)

    @callback
    def _async_retry(self, _now: datetime) -> None:
        self.cancel_retry = None
        self.async_start_load()

    @callback
    def stop(self) -> None:
        """Annule le nouvel essai prévu, quand l'intégration est déchargée ou qu'un autre chargement commence."""
        if self.cancel_retry is not None:
            self.cancel_retry()
            self.cancel_retry = None

    async def _async_use(self, directory: Path, spec: dict) -> None:
        """Charge le modèle du dossier et le met en service."""
        from .engine import NumpyClassifier  # import tardif : numpy et tokenizers hors de la boucle d'événements

        weights = next(name for name in spec["files"] if name.endswith((".safetensors", ".onnx")))
        classifier = await self.hass.async_add_executor_job(NumpyClassifier, directory, MAX_TOKENS, weights)
        self.brain = Brain(classifier)
        self.active_model, self.active_version = directory.name, spec["version"]
        _LOGGER.info("Modèle « %s » chargé (%d intentions)", directory.name, len(classifier.labels))

    async def _async_use_previous(self, directory: Path, spec: dict) -> None:
        """Met en service un modèle déjà présent, le temps de télécharger le nouveau."""
        try:
            await self._async_use(directory, spec)
        except (OSError, ValueError, KeyError) as err:
            _LOGGER.warning("Modèle précédent inutilisable : %s", err)
            return
        _LOGGER.info("Le modèle précédent reste en service pendant le téléchargement du nouveau")
        self._async_set_status(STATUS_LOADING)

    def _report(self, err: Exception, model: str) -> None:
        """Signale l'échec : simple avertissement si le modèle précédent répond encore, erreur sinon."""
        repeated = self.error == str(err)  # une panne qui dure n'est écrite qu'une fois dans le journal
        self.error = str(err)
        self._async_set_status(STATUS_ERROR)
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
                "folder": str(model_dir(self.hass, model)),
                "files": ", ".join(MODELS[model]["files"]),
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
    runtime.async_start_load()
    entry.async_on_unload(runtime.stop)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: AssistFrConfigEntry) -> None:
    """Applique les options sans recharger l'intégration : le modèle en service répond jusqu'à l'arrivée du nouveau.

    Le seuil de confiance est relu à chaque phrase, il n'y a rien à faire pour lui.
    """
    runtime = entry.runtime_data
    if runtime.model != runtime.requested:
        runtime.async_start_load()


async def async_unload_entry(hass: HomeAssistant, entry: AssistFrConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
