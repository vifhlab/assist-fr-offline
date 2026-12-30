"""État de l'intégration : chargement du modèle, plan d'une phrase, exécution des appels."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_CONFIRM,
    CONF_HAND_OVER,
    CONF_LOG_MISSED,
    CONF_MODEL,
    CONF_MODEL_VERSION,
    CONF_THRESHOLD,
    DEFAULT_CONFIRM,
    DEFAULT_HAND_OVER,
    DEFAULT_MODEL,
    DEFAULT_THRESHOLD,
    DOMAIN,
    MANUFACTURER,
    MAX_TOKENS,
    MODELS,
    RETRY_DELAY,
    UNSET_LOG_MISSED,
    model_spec,
)
from .core.brain import Brain
from .download import DownloadError, async_ensure_model, model_dir, remove_other_models
from .missed import MissedLog
from .snapshot import HassIO, build_snapshot

if TYPE_CHECKING:
    from .engine import NumpyClassifier

_LOGGER = logging.getLogger(__package__)
ISSUE_MODEL = "model_unavailable"
ISSUE_UPDATE = "model_update_failed"

type AssistFrConfigEntry = ConfigEntry[Runtime]


@dataclass
class Runtime:
    """État de l'intégration pour une entrée de configuration."""

    hass: HomeAssistant
    entry: ConfigEntry
    version: str  # celle de l'intégration, lue dans manifest.json
    brain: Brain | None = None
    active: dict[str, str | None] | None = None  # modèle qui répond en ce moment, pour les diagnostics
    error: str | None = None
    cancel_retry: CALLBACK_TYPE | None = None
    requested: tuple[str, str] | None = None  # modèle et version en service ou en cours de chargement
    loading: asyncio.Task[None] | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    io: HassIO = field(init=False)
    missed: MissedLog = field(init=False)

    def __post_init__(self) -> None:
        self.io = HassIO(self.hass)
        self.missed = MissedLog(self.hass)

    @property
    def threshold(self) -> float:
        return float(self.entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD))

    @property
    def confirm_sensitive(self) -> bool:
        return bool(self.entry.options.get(CONF_CONFIRM, DEFAULT_CONFIRM))

    @property
    def hand_over(self) -> bool:
        return bool(self.entry.options.get(CONF_HAND_OVER, DEFAULT_HAND_OVER))

    @property
    def log_missed(self) -> bool:
        return bool(self.entry.options.get(CONF_LOG_MISSED, UNSET_LOG_MISSED))

    @property
    def model(self) -> str:
        return self.entry.options.get(CONF_MODEL, self.entry.data.get(CONF_MODEL, DEFAULT_MODEL))

    @property
    def model_version(self) -> str:
        """La version choisie, ou la plus récente : une mise à jour de l'intégration garde donc le modèle choisi."""
        return model_spec(self.model, self.entry.options.get(CONF_MODEL_VERSION))["version"]

    @callback
    def async_start_load(self) -> None:
        """Lance le chargement du modèle choisi en tâche de fond, à la place de celui en cours s'il y en a un."""
        self.stop()
        if self.loading is not None:
            self.loading.cancel()
        self.requested = (self.model, self.model_version)
        self.loading = self.entry.async_create_background_task(self.hass, self._async_load(*self.requested), f"{DOMAIN}_load")

    async def _async_load(self, model: str, version: str) -> None:
        """Télécharge le modèle s'il manque, le vérifie, le met en service, puis efface les autres modèles.

        En attendant, l'agent répond avec le modèle déjà en service, ou avec un modèle déjà présent et encore accepté.
        Un téléchargement raté est retenté toutes les heures, sans recharger l'intégration.
        """
        async with self.lock:  # un chargement annulé finit d'abord de ranger ses fichiers
            try:
                on_previous = self._async_use_previous if self.brain is None else None
                directory = await async_ensure_model(self.hass, model, on_previous, version)
                await self._async_use(directory, model_spec(model, version))
            except Exception as err:  # noqa: BLE001 - toute panne doit être signalée, et tokenizers lève des Exception nues
                self._report(err, model, version)
                # Une empreinte fausse ou un disque plein ne s'arrangent pas seuls : pas de nouvel essai, pour ne pas
                # retélécharger des centaines de Mo toutes les heures.
                if isinstance(err, DownloadError):
                    self.cancel_retry = async_call_later(self.hass, RETRY_DELAY, self._async_retry)
                return
            for issue in (ISSUE_MODEL, ISSUE_UPDATE):
                ir.async_delete_issue(self.hass, DOMAIN, issue)
            self.error = None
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

    @callback
    def async_show_model(self, text: str | None) -> None:
        """Écrit le modèle qui répond et la version de l'intégration sur la carte « Informations sur le service »."""
        dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.entry.title,
            entry_type=dr.DeviceEntryType.SERVICE,
            manufacturer=MANUFACTURER,
            model=text,
            sw_version=self.version,  # affichée « Version … » par Home Assistant
        )

    async def _async_use(self, directory: Path, spec: dict) -> None:
        """Charge le modèle du dossier et le met en service."""
        weights = next(name for name in spec["files"] if name.endswith((".safetensors", ".onnx")))
        classifier = await self.hass.async_add_executor_job(_load_classifier, directory, weights)
        self.brain = Brain(classifier)
        self.active = {"model": directory.name, "version": spec["version"], "revision": spec["revision"]}
        self.async_show_model(f"Modèle actif : {MODELS[directory.name]['name']} (version {spec['version']})")
        _LOGGER.info("Modèle « %s » chargé (%d intentions)", directory.name, len(classifier.labels))

    async def _async_use_previous(self, directory: Path, spec: dict) -> None:
        """Met en service un modèle déjà présent, le temps de télécharger le nouveau."""
        try:
            await self._async_use(directory, spec)
        except Exception as err:  # noqa: BLE001 - le téléchargement du nouveau modèle doit continuer
            _LOGGER.warning("Modèle précédent inutilisable : %s", err)
            return
        _LOGGER.info("Le modèle précédent reste en service pendant le téléchargement du nouveau")

    def _report(self, err: Exception, model: str, version: str) -> None:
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
                "folder": str(model_dir(self.hass, model)),
                "files": ", ".join(model_spec(model, version)["files"]),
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
        # Ni la phrase, ni la réponse, ni les données des appels : un code d'alarme ou de serrure peut s'y trouver
        _LOGGER.debug(
            "Plan : %s (%s), appels : %s",
            plan["intent"], plan["confidence"], [(call["service"], call["entity_id"]) for call in plan.get("calls", [])],
        )
        if not plan["handled"]:
            await self.async_log_missed(plan, plan.get("reason", "?"))
        elif plan.get("unknown"):
            await self.async_log_missed(plan, "mot inconnu : " + ", ".join(plan["unknown"]))
        return plan

    async def async_log_missed(self, plan: dict[str, Any], reason: str) -> None:
        """Note une phrase ratée, seulement si l'option est activée."""
        if self.log_missed:
            await self.missed.async_add(plan, reason)

    async def async_execute(self, plan: dict[str, Any], context: Context | None = None) -> dict[str, str]:
        """Exécute les appels d'un plan, tous en même temps. Rend les échecs : entité -> erreur (vide si tout s'est bien passé)."""
        failures: dict[str, str] = {}

        async def run(call: dict[str, Any]) -> None:
            domain, service = call["service"].split(".", 1)
            try:
                await self.hass.services.async_call(
                    domain, service, {"entity_id": call["entity_id"], **call.get("data", {})}, blocking=True, context=context
                )
            except Exception as err:  # noqa: BLE001 - l'erreur d'un appareil ne doit ni arrêter les autres, ni laisser sans réponse
                failures[call["entity_id"]] = str(err) or type(err).__name__

        await asyncio.gather(*(run(call) for call in plan.get("calls", [])))
        return failures


def _load_classifier(directory: Path, weights: str) -> NumpyClassifier:
    """Importe le moteur et lit le modèle. À lancer hors de la boucle d'événements : numpy et tokenizers sont longs à lire."""
    from .engine import NumpyClassifier  # noqa: PLC0415

    return NumpyClassifier(directory, MAX_TOKENS, weights)
