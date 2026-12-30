"""Fichier « Télécharger les diagnostics », à joindre à un ticket. Il ne contient ni phrase, ni nom d'appareil."""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .runtime import AssistFrConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: AssistFrConfigEntry) -> dict[str, Any]:
    runtime = entry.runtime_data
    error = runtime.error
    if error is not None:
        # Une erreur de fichier cite son chemin, qui peut contenir un nom d'utilisateur.
        error = error.replace(hass.config.config_dir, "<config>")
    return {
        "integration_version": runtime.version,
        "selected_model": runtime.model,
        "selected_model_version": runtime.model_version,
        "active_model": runtime.active,
        "threshold": runtime.threshold,
        "confirm_sensitive": runtime.confirm_sensitive,
        "hand_over": runtime.hand_over,
        "log_missed": runtime.log_missed,
        "missed_phrases_count": len(await runtime.missed.async_list()),
        "loading": runtime.loading is not None and not runtime.loading.done(),
        "retry_scheduled": runtime.cancel_retry is not None,
        "last_error": error,
    }
