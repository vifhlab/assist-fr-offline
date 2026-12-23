"""Téléchargement du modèle depuis Hugging Face, avec vérification des empreintes SHA-256."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import hashlib
import logging
from pathlib import Path
import shutil

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, HF_URL, MODELS

_LOGGER = logging.getLogger(__name__)
_CHUNK = 1 << 20
STAGING = "en_attente"  # sous-dossier des fichiers téléchargés, pas encore mis en place


class ModelError(Exception):
    """Le modèle n'a pas pu être obtenu ou vérifié."""


class DownloadError(ModelError):
    """Le serveur n'a pas répondu comme prévu : un nouvel essai plus tard peut réussir."""


def model_dir(hass: HomeAssistant, model: str) -> Path:
    """Dossier du modèle : dans le cache de Home Assistant, donc hors des sauvegardes depuis la 2026.3."""
    return Path(hass.config.path(".cache", DOMAIN, model))  # config.cache_path n'existe que depuis la 2026.3


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def check_files(directory: Path, model: str) -> tuple[list[str], dict | None]:
    """Compare le dossier au modèle attendu (à appeler hors de la boucle d'événements).

    Rend les fichiers absents ou dont l'empreinte ne correspond pas, et, s'il en manque, la description du modèle
    précédent (version, fichiers) quand il est là en entier et que cette version de l'intégration l'accepte encore.
    """
    found: dict[str, str | None] = {}

    def matches(name: str, digest: str) -> bool:
        if name not in found:
            path = directory / name
            found[name] = sha256_file(path) if path.is_file() else None
        return found[name] == digest

    spec = MODELS[model]
    missing = [name for name, digest in spec["files"].items() if not matches(name, digest)]
    if missing:
        for previous in spec.get("previous", []):
            if all(matches(name, digest) for name, digest in previous["files"].items()):
                return missing, previous
    return missing, None


def _find_other(root: Path, model: str) -> tuple[Path, dict] | None:
    """Cherche une autre version du modèle, entière et acceptée : elle peut répondre en attendant celle choisie."""
    for other, spec in MODELS.items():
        directory = root / other
        if other == model or not directory.is_dir():
            continue
        missing, previous = check_files(directory, other)
        if not missing:
            return directory, spec
        if previous is not None:
            return directory, previous
    return None


def remove_other_models(root: Path, model: str) -> None:
    """Efface les autres versions du modèle (à appeler une fois celle choisie en service).

    Seuls les dossiers qui portent le nom d'un modèle de l'intégration sont touchés.
    """
    for other in MODELS:
        directory = root / other
        if other == model or not directory.is_dir():
            continue
        try:
            shutil.rmtree(directory)
        except OSError as err:
            _LOGGER.warning("Ancien modèle non effacé : %s", err)
        else:
            _LOGGER.info("Ancien modèle « %s » effacé", other)


def _install(staging: Path, directory: Path, names: list[str]) -> None:
    """Met en place les fichiers téléchargés et vérifiés, puis vide le dossier d'attente."""
    for name in names:
        dest = directory / name  # même rangement que dans le dépôt (onnx/model_int8.onnx)
        dest.parent.mkdir(parents=True, exist_ok=True)
        (staging / name).replace(dest)
    shutil.rmtree(staging, ignore_errors=True)


async def _download(hass: HomeAssistant, url: str, dest: Path, digest: str) -> None:
    session = async_get_clientsession(hass)
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=120)) as resp:
            if resp.status in (401, 403, 404):
                raise DownloadError(f"fichier introuvable ou dépôt privé (HTTP {resp.status}) : {url}")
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
        raise DownloadError(f"téléchargement impossible ({err}) : {url}") from err
    finally:
        await hass.async_add_executor_job(lambda: tmp.unlink(missing_ok=True))


async def async_ensure_model(
    hass: HomeAssistant,
    model: str,
    on_previous: Callable[[Path, dict], Awaitable[None]] | None = None,
) -> Path:
    """Rend le dossier du modèle, après téléchargement des fichiers manquants.

    Les fichiers arrivent dans un dossier d'attente et ne remplacent ceux en place qu'une fois tous vérifiés : un
    téléchargement interrompu laisse l'ancien modèle intact, et reprend ensuite aux fichiers qui manquent encore.
    on_previous est appelé avant le téléchargement si un modèle déjà là est utilisable en attendant : le précédent
    de la même version, sinon une autre version (complet, petit…).
    """
    directory = model_dir(hass, model)
    await hass.async_add_executor_job(lambda: directory.mkdir(parents=True, exist_ok=True))
    todo, previous = await hass.async_add_executor_job(check_files, directory, model)
    if not todo:
        return directory
    if on_previous is not None:
        if previous is not None:
            await on_previous(directory, previous)
        elif other := await hass.async_add_executor_job(_find_other, directory.parent, model):
            await on_previous(*other)
    spec = MODELS[model]
    staging = directory / STAGING
    waiting, _ = await hass.async_add_executor_job(check_files, staging, model)
    for name in todo:
        if name not in waiting:
            continue
        url = HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)
        _LOGGER.info("Téléchargement de %s", url)
        dest = staging / name
        await hass.async_add_executor_job(lambda d=dest: d.parent.mkdir(parents=True, exist_ok=True))
        await _download(hass, url, dest, spec["files"][name])
    await hass.async_add_executor_job(_install, staging, directory, todo)
    return directory
