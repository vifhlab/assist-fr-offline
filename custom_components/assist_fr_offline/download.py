"""Téléchargement du modèle depuis Hugging Face, avec vérification des empreintes SHA-256."""
from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, HF_URL, MODELS

_LOGGER = logging.getLogger(__name__)
_CHUNK = 1 << 20


class ModelError(Exception):
    """Le modèle n'a pas pu être obtenu ou vérifié."""


def model_dir(hass: HomeAssistant, model: str) -> Path:
    """Dossier du modèle : dans le cache de Home Assistant, donc hors des sauvegardes."""
    return Path(hass.config.cache_path(DOMAIN, model))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def missing_files(directory: Path, model: str) -> list[str]:
    """Fichiers absents ou dont l'empreinte ne correspond pas (à appeler hors de la boucle d'événements)."""
    out = []
    for name, digest in MODELS[model]["files"].items():
        path = directory / name
        if not path.is_file() or sha256_file(path) != digest:
            out.append(name)
    return out


async def _download(hass: HomeAssistant, url: str, dest: Path, digest: str) -> None:
    session = async_get_clientsession(hass)
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=120)) as resp:
            if resp.status in (401, 403, 404):
                raise ModelError(f"fichier introuvable ou dépôt privé (HTTP {resp.status}) : {url}")
            resp.raise_for_status()
            f = await hass.async_add_executor_job(tmp.open, "wb")
            try:
                async for chunk in resp.content.iter_chunked(_CHUNK):
                    h.update(chunk)
                    await hass.async_add_executor_job(f.write, chunk)
            finally:
                await hass.async_add_executor_job(f.close)
        if h.hexdigest() != digest:
            raise ModelError(f"empreinte SHA-256 inattendue pour {dest.name}")
        await hass.async_add_executor_job(tmp.replace, dest)
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise ModelError(f"téléchargement impossible ({err}) : {url}") from err
    finally:
        await hass.async_add_executor_job(lambda: tmp.unlink(missing_ok=True))


async def async_ensure_model(hass: HomeAssistant, model: str) -> Path:
    """Rend le dossier du modèle, après téléchargement des fichiers manquants."""
    directory = model_dir(hass, model)
    await hass.async_add_executor_job(lambda: directory.mkdir(parents=True, exist_ok=True))
    todo = await hass.async_add_executor_job(missing_files, directory, model)
    spec = MODELS[model]
    for name in todo:
        url = HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)
        _LOGGER.info("Téléchargement de %s", url)
        dest = directory / name  # même rangement que dans le dépôt (onnx/model_int8.onnx)
        await hass.async_add_executor_job(lambda d=dest: d.parent.mkdir(parents=True, exist_ok=True))
        await _download(hass, url, dest, spec["files"][name])
    return directory
