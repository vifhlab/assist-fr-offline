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

from .const import DOMAIN, HF_URL, MODELS, model_spec, model_versions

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


def missing_files(directory: Path, spec: dict) -> list[str]:
    """Rend les fichiers absents du dossier, ou dont l'empreinte ne correspond pas (hors de la boucle d'événements)."""
    return [
        name for name, digest in spec["files"].items()
        if not (path := directory / name).is_file() or sha256_file(path) != digest
    ]


def find_version(directory: Path, model: str) -> dict | None:
    """Rend la version du modèle qui se trouve en entier dans le dossier, si elle est encore proposée."""
    found: dict[str, str | None] = {}  # les versions ont des fichiers en commun : une seule lecture de chacun

    def matches(name: str, digest: str) -> bool:
        if name not in found:
            path = directory / name
            found[name] = sha256_file(path) if path.is_file() else None
        return found[name] == digest

    for spec in model_versions(model).values():
        if all(matches(name, digest) for name, digest in spec["files"].items()):
            return spec
    return None


def _find_other(root: Path, model: str) -> tuple[Path, dict] | None:
    """Cherche un autre modèle, entier et accepté : il peut répondre en attendant celui choisi."""
    for other in MODELS:
        directory = root / other
        if other == model or not directory.is_dir():
            continue
        if (spec := find_version(directory, other)) is not None:
            return directory, spec
    return None


def remove_other_models(root: Path, model: str) -> None:
    """Efface les autres modèles (à appeler une fois celui choisi en service).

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
    version: str | None = None,
) -> Path:
    """Rend le dossier du modèle, après téléchargement des fichiers manquants. Sans version, c'est la plus récente.

    Les fichiers arrivent dans un dossier d'attente et ne remplacent ceux en place qu'une fois tous vérifiés : un
    téléchargement interrompu laisse l'ancien modèle intact, et reprend ensuite aux fichiers qui manquent encore.
    on_previous est appelé avant le téléchargement si un modèle déjà là est utilisable en attendant : une autre
    version du même modèle, sinon un autre modèle (complet, petit…).
    """
    spec = model_spec(model, version)
    directory = model_dir(hass, model)
    staging = directory / STAGING
    await hass.async_add_executor_job(lambda: directory.mkdir(parents=True, exist_ok=True))
    todo = await hass.async_add_executor_job(missing_files, directory, spec)
    if not todo:
        # Il peut rester des fichiers d'une autre version, demandée puis abandonnée
        await hass.async_add_executor_job(lambda: shutil.rmtree(staging, ignore_errors=True))
        return directory
    if on_previous is not None:
        if (installed := await hass.async_add_executor_job(find_version, directory, model)) is not None:
            await on_previous(directory, installed)
        elif other := await hass.async_add_executor_job(_find_other, directory.parent, model):
            await on_previous(*other)
    waiting = await hass.async_add_executor_job(missing_files, staging, spec)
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
