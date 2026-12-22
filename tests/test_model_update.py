"""Mise à jour du modèle : le précédent reste en service tant que le nouveau n'est pas là."""
import hashlib

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.assist_fr_offline import const, download, engine

DOMAIN = const.DOMAIN
OLD = {"config.json": b"ancien", "tokenizer.json": b"commun", "model.safetensors": b"\x00" * 1000}
NEW = {"config.json": b"nouveau", "tokenizer.json": b"commun", "model.safetensors": b"\x01" * 1000}


def _digests(files):
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


class FileClassifier:
    """Classifieur de test qui se souvient du modèle présent dans le dossier au moment du chargement."""

    labels = ["unknown"]
    broken: bytes | None = None
    loaded: list[bytes] = []

    def __init__(self, directory, max_tokens, weights) -> None:
        self.config = (directory / "config.json").read_bytes()
        if self.config == self.broken:
            raise ValueError("modèle illisible")
        self.loaded.append(self.config)


@pytest.fixture
def installed(hass, monkeypatch, tmp_path):
    """L'ancien modèle est installé ; cette version de l'intégration attend le nouveau et accepte encore l'ancien."""
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    monkeypatch.setattr(engine, "NumpyClassifier", FileClassifier)
    monkeypatch.setattr(FileClassifier, "loaded", [])
    spec = {"repo": "exemple/modele", "revision": "abc", "files": _digests(NEW), "previous": [_digests(OLD)]}
    monkeypatch.setitem(const.MODELS, "complet", spec)
    directory = download.model_dir(hass, "complet")
    directory.mkdir(parents=True)
    for name, data in OLD.items():
        (directory / name).write_bytes(data)
    return directory


def _serve(aioclient_mock, **kwargs):
    for name, data in NEW.items():
        spec = const.MODELS["complet"]
        url = const.HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)
        aioclient_mock.get(url, **(kwargs.get(name.split(".")[0]) or {"content": data}))


async def _start(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"model": "complet", "threshold": 0.85})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def _issues(hass):
    return {issue_id for domain, issue_id in ir.async_get(hass).issues if domain == DOMAIN}


async def test_previous_serves_then_new_takes_over(hass, aioclient_mock, installed):
    _serve(aioclient_mock)
    entry = await _start(hass)
    assert FileClassifier.loaded == [b"ancien", b"nouveau"]
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert {name: (installed / name).read_bytes() for name in NEW} == NEW
    assert not (installed / download.STAGING).exists()
    assert aioclient_mock.call_count == 2  # tokenizer.json, identique, n'est pas retéléchargé
    assert _issues(hass) == set()


async def test_previous_stays_when_download_fails(hass, aioclient_mock, installed):
    """Un seul fichier obtenu : l'ancien modèle reste entier et en service. Le rechargement reprend où il en était."""
    _serve(aioclient_mock, model={"status": 404})
    entry = await _start(hass)
    assert entry.runtime_data.brain.classifier.config == b"ancien"
    assert {name: (installed / name).read_bytes() for name in OLD} == OLD
    assert _issues(hass) == {"model_update_failed"}

    aioclient_mock.clear_requests()
    _serve(aioclient_mock)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert aioclient_mock.call_count == 1
    assert _issues(hass) == set()


async def test_unlisted_model_is_not_used(hass, aioclient_mock, installed):
    """Un modèle installé que cette version n'accepte plus ne répond jamais."""
    const.MODELS["complet"]["previous"] = []
    _serve(aioclient_mock, model={"status": 404})
    entry = await _start(hass)
    assert entry.runtime_data.brain is None
    assert FileClassifier.loaded == []
    assert _issues(hass) == {"model_unavailable"}


async def test_damaged_previous_is_not_used(hass, aioclient_mock, installed):
    (installed / "model.safetensors").write_bytes(b"abime")
    _serve(aioclient_mock, model={"status": 404})
    entry = await _start(hass)
    assert entry.runtime_data.brain is None
    assert _issues(hass) == {"model_unavailable"}


async def test_unreadable_previous_does_not_block_update(hass, aioclient_mock, installed, monkeypatch):
    monkeypatch.setattr(FileClassifier, "broken", b"ancien")
    _serve(aioclient_mock)
    entry = await _start(hass)
    assert entry.runtime_data.brain.classifier.config == b"nouveau"


async def test_interrupted_install_is_finished(hass, aioclient_mock, installed):
    """Arrêt au milieu de la mise en place : les fichiers restants sont repris du dossier d'attente, sans réseau."""
    (installed / "config.json").write_bytes(NEW["config.json"])
    staging = installed / download.STAGING
    staging.mkdir()
    (staging / "model.safetensors").write_bytes(NEW["model.safetensors"])
    entry = await _start(hass)
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize("model", list(const.MODELS))
def test_previous_models_are_declared_like_current(model):
    """Chaque modèle précédent déclaré est complet et différent de l'actuel."""
    spec = const.MODELS[model]
    for files in spec.get("previous", []):
        assert {"config.json", "tokenizer.json"} < set(files)
        assert sum(name.endswith((".safetensors", ".onnx")) for name in files) == 1
        assert files != spec["files"]
