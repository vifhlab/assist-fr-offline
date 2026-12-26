"""Mise à jour du modèle : le précédent reste en service tant que le nouveau n'est pas là."""
import asyncio
from datetime import timedelta
import hashlib
import json
from pathlib import Path

import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMockResponse

from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.assist_fr_offline import const, download, engine
from custom_components.assist_fr_offline.diagnostics import async_get_config_entry_diagnostics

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
    spec = {"name": "Complet fp32", "repo": "exemple/modele", "revision": "abc", "version": "2.0", "files": _digests(NEW),
            "previous": [{"version": "1.0", "revision": "avant", "files": _digests(OLD)}]}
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


async def _wait_retry(hass):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=const.RETRY_DELAY + 1))
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize("has_previous", [True, False])
async def test_failed_download_is_retried(hass, aioclient_mock, installed, has_previous):
    """Deux échecs puis le serveur revient : le nouveau modèle arrive sans rechargement."""
    if not has_previous:
        const.MODELS["complet"]["previous"] = []
    _serve(aioclient_mock, model={"status": 503})
    entry = await _start(hass)
    await _wait_retry(hass)
    assert (entry.runtime_data.brain is not None) is has_previous
    assert FileClassifier.loaded == ([b"ancien"] if has_previous else [])  # l'ancien n'est pas rechargé à chaque essai
    aioclient_mock.clear_requests()
    _serve(aioclient_mock)
    await _wait_retry(hass)
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert entry.runtime_data.cancel_retry is None
    assert _issues(hass) == set()


async def test_wrong_digest_is_not_retried(hass, aioclient_mock, installed):
    _serve(aioclient_mock, model={"content": b"autre chose"})
    entry = await _start(hass)
    assert entry.runtime_data.cancel_retry is None
    assert _issues(hass) == {"model_update_failed"}


async def test_unload_cancels_retry(hass, aioclient_mock, installed):
    _serve(aioclient_mock, config={"status": 503})
    entry = await _start(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    count = aioclient_mock.call_count
    await _wait_retry(hass)
    assert aioclient_mock.call_count == count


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


SMALL = {"config.json": b"petit", "tokenizer.json": b"commun", "model.safetensors": b"\x02" * 1000}


@pytest.fixture
def switching(hass, installed, monkeypatch):
    """Le modèle complet est à jour et en place ; le petit est proposé, mais pas encore téléchargé."""
    for name, data in NEW.items():
        (installed / name).write_bytes(data)
    spec = {"name": "Petit fp32", "repo": "exemple/petit", "revision": "def", "version": "2.0", "files": _digests(SMALL)}
    monkeypatch.setitem(const.MODELS, "petit", spec)
    return installed


def _serve_small(aioclient_mock, **kwargs):
    for name, data in SMALL.items():
        url = const.HF_URL.format(repo="exemple/petit", revision="def", file=name)
        aioclient_mock.get(url, **(kwargs.get(name.split(".")[0]) or {"content": data}))


async def _choose(hass, entry, model, threshold=0.85):
    hass.config_entries.async_update_entry(entry, options={"model": model, "threshold": threshold})
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_switch_keeps_old_until_ready_then_removes_it(hass, aioclient_mock, switching):
    entry = await _start(hass)
    runtime = entry.runtime_data
    during = []

    async def answer(method, url, data):
        during.append((runtime.brain.classifier.config, switching.is_dir()))
        return AiohttpClientMockResponse(method, url, response=SMALL[url.path.rsplit("/", 1)[1]])

    for name in SMALL:
        aioclient_mock.get(const.HF_URL.format(repo="exemple/petit", revision="def", file=name), side_effect=answer)
    others = switching.parent / "autre_dossier"
    others.mkdir()
    await _choose(hass, entry, "petit")
    assert during == [(b"nouveau", True)] * 3
    assert entry.runtime_data is runtime  # pas de rechargement, donc pas de coupure
    assert runtime.brain.classifier.config == b"petit"
    assert not switching.exists()
    assert others.is_dir()  # seuls les dossiers des modèles sont effacés
    assert _issues(hass) == set()


async def test_failed_switch_keeps_old_even_after_reload(hass, aioclient_mock, switching):
    entry = await _start(hass)
    _serve_small(aioclient_mock, model={"status": 503})
    await _choose(hass, entry, "petit")
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert _issues(hass) == {"model_update_failed"}

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert {name: (switching / name).read_bytes() for name in NEW} == NEW

    aioclient_mock.clear_requests()
    _serve_small(aioclient_mock)
    await _wait_retry(hass)
    assert entry.runtime_data.brain.classifier.config == b"petit"
    assert not switching.exists()
    assert _issues(hass) == set()


async def test_unreadable_new_model_keeps_old(hass, aioclient_mock, switching, monkeypatch):
    """Téléchargé et vérifié, mais impossible à charger : l'ancien n'est ni remplacé ni effacé."""
    entry = await _start(hass)
    monkeypatch.setattr(FileClassifier, "broken", b"petit")
    _serve_small(aioclient_mock)
    await _choose(hass, entry, "petit")
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert switching.is_dir()
    assert _issues(hass) == {"model_update_failed"}


async def test_going_back_cancels_failed_switch(hass, aioclient_mock, switching):
    entry = await _start(hass)
    _serve_small(aioclient_mock, model={"status": 503})
    await _choose(hass, entry, "petit")
    count = aioclient_mock.call_count
    await _choose(hass, entry, "complet")
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert entry.runtime_data.cancel_retry is None
    assert _issues(hass) == set()
    assert not (switching.parent / "petit").exists()
    await _wait_retry(hass)
    assert aioclient_mock.call_count == count


async def test_going_back_during_download(hass, aioclient_mock, switching):
    """Retour à l'ancien choix pendant le téléchargement : celui-ci est abandonné."""
    entry = await _start(hass)
    started = asyncio.Event()

    async def hang(method, url, data):
        started.set()
        await asyncio.Event().wait()

    for name in SMALL:
        aioclient_mock.get(const.HF_URL.format(repo="exemple/petit", revision="def", file=name), side_effect=hang)
    hass.config_entries.async_update_entry(entry, options={"model": "petit", "threshold": 0.85})
    async with asyncio.timeout(5):
        await started.wait()
    await _choose(hass, entry, "complet")
    assert entry.runtime_data.brain.classifier.config == b"nouveau"
    assert switching.is_dir()
    assert not (switching.parent / "petit").exists()
    assert _issues(hass) == set()


def _card(hass):
    """Le modèle écrit sur la carte « Informations sur le service »."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device.model


async def test_card_follows_update(hass, aioclient_mock, installed):
    """L'ancienne version du modèle est annoncée tant que c'est elle qui répond."""
    _serve(aioclient_mock, model={"status": 503})
    await _start(hass)
    assert _card(hass) == "Modèle actif : Complet fp32 (version 1.0)"
    aioclient_mock.clear_requests()
    _serve(aioclient_mock)
    await _wait_retry(hass)
    assert _card(hass) == "Modèle actif : Complet fp32 (version 2.0)"


async def test_card_follows_switch(hass, aioclient_mock, switching):
    entry = await _start(hass)
    assert _card(hass) == "Modèle actif : Complet fp32 (version 2.0)"
    during = []

    async def answer(method, url, data):
        during.append(_card(hass))
        return AiohttpClientMockResponse(method, url, response=SMALL[url.path.rsplit("/", 1)[1]])

    for name in SMALL:
        aioclient_mock.get(const.HF_URL.format(repo="exemple/petit", revision="def", file=name), side_effect=answer)
    await _choose(hass, entry, "petit")
    assert during == ["Modèle actif : Complet fp32 (version 2.0)"] * 3
    assert _card(hass) == "Modèle actif : Petit fp32 (version 2.0)"


async def test_card_shows_integration_version(hass, aioclient_mock, switching):
    """La version affichée est celle de manifest.json, sans rien à recopier à la main."""
    entry = await _start(hass)
    manifest = json.loads((Path(const.__file__).parent / "manifest.json").read_text())
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert (device.manufacturer, device.sw_version) == ("vifhlab", manifest["version"])


async def test_diagnostics(hass, aioclient_mock, installed):
    """Le modèle qui répond encore et la dernière erreur, sans chemin personnel."""
    _serve(aioclient_mock, model={"status": 503})
    entry = await _start(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert (data["selected_model"], data["selected_model_version"]) == ("complet", "2.0")
    assert data["active_model"] == {"model": "complet", "version": "1.0", "revision": "avant"}
    assert (data["threshold"], data["loading"], data["retry_scheduled"]) == (0.85, False, True)
    assert "503" in data["last_error"]
    assert (data["confirm_sensitive"], data["log_missed"], data["missed_phrases_count"]) == (True, False, 0)
    await entry.runtime_data.missed.async_add({"text": "allume le phare", "intent": "unknown", "confidence": 0.5}, "essai")
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["missed_phrases_count"] == 1
    assert "phare" not in str(data)
    entry.runtime_data.error = f"Permission denied: '{hass.config.config_dir}/.cache/x'"
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["last_error"] == "Permission denied: '<config>/.cache/x'"


async def test_card_is_cleared_without_model(hass, aioclient_mock, switching):
    """Après un redémarrage sans modèle utilisable, la carte n'annonce plus celui d'avant."""
    entry = await _start(hass)
    assert _card(hass) == "Modèle actif : Complet fp32 (version 2.0)"
    assert await hass.config_entries.async_unload(entry.entry_id)
    (switching / "config.json").unlink()
    _serve(aioclient_mock, config={"status": 503})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _card(hass) is None


async def test_threshold_change_does_not_reload_model(hass, aioclient_mock, switching):
    entry = await _start(hass)
    await _choose(hass, entry, "complet", 0.7)
    assert FileClassifier.loaded == [b"nouveau"]
    assert entry.runtime_data.threshold == 0.7


@pytest.mark.parametrize("model", list(const.MODELS))
def test_previous_models_are_declared_like_current(model):
    """Chaque modèle précédent déclaré est complet et différent de l'actuel."""
    spec = const.MODELS[model]
    assert spec["name"] and spec["version"]
    for previous in spec.get("previous", []):
        files = previous["files"]
        assert previous["version"]
        assert {"config.json", "tokenizer.json"} < set(files)
        assert sum(name.endswith((".safetensors", ".onnx")) for name in files) == 1
        assert files != spec["files"]
        assert len(previous["revision"]) == 40 and previous["revision"] != spec["revision"]


def test_all_models_offer_the_same_versions():
    """Le menu est commun à tous les modèles : chaque version proposée doit exister pour chacun."""
    assert len({tuple(const.model_versions(model)) for model in const.MODELS}) == 1


def _serve_version(aioclient_mock, version, files, **kwargs):
    spec = const.model_spec("complet", version)
    for name, data in files.items():
        url = const.HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)
        aioclient_mock.get(url, **(kwargs.get(name.split(".")[0]) or {"content": data}))


async def _choose_version(hass, entry, version):
    options = {"model": "complet", "threshold": 0.85, **({"model_version": version} if version else {})}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_older_version_can_be_chosen_and_stays(hass, aioclient_mock, installed):
    """Mise à jour vers la nouvelle version, retour voulu à l'ancienne, qui survit aux redémarrages."""
    _serve(aioclient_mock)
    entry = await _start(hass)
    assert entry.runtime_data.active["version"] == "2.0"
    _serve_version(aioclient_mock, "1.0", OLD)
    await _choose_version(hass, entry, "1.0")
    assert entry.runtime_data.brain.classifier.config == b"ancien"
    assert _card(hass) == "Modèle actif : Complet fp32 (version 1.0)"
    assert {name: (installed / name).read_bytes() for name in OLD} == OLD

    count = aioclient_mock.call_count
    for _ in range(2):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.runtime_data.active["version"] == "1.0"
    assert aioclient_mock.call_count == count

    await _choose_version(hass, entry, None)
    assert entry.runtime_data.active["version"] == "2.0"


async def test_failed_return_to_older_version(hass, aioclient_mock, installed):
    """Version plus ancienne introuvable : la nouvelle répond encore. Y revenir vide le dossier d'attente."""
    _serve(aioclient_mock)
    entry = await _start(hass)
    _serve_version(aioclient_mock, "1.0", OLD, model={"status": 503})
    await _choose_version(hass, entry, "1.0")
    assert entry.runtime_data.active["version"] == "2.0"
    assert _issues(hass) == {"model_update_failed"}
    assert (installed / download.STAGING).is_dir()
    await _choose_version(hass, entry, None)
    assert entry.runtime_data.active["version"] == "2.0"
    assert _issues(hass) == set()
    assert not (installed / download.STAGING).exists()


@pytest.mark.parametrize("model", list(const.MODELS))
async def test_update_keeps_the_chosen_model(hass, fake_model, model):
    """Options écrites avant le choix de la version : même modèle, dans sa version la plus récente."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"model": model, "threshold": 0.85})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    newest = const.MODELS[model]
    assert entry.runtime_data.active == {"model": model, "version": newest["version"], "revision": newest["revision"]}


async def test_withdrawn_version_falls_back_to_newest(hass, fake_model):
    """Une version choisie puis retirée de l'intégration ne bloque rien."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"model": "petit", "model_version": "0.1"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.active["version"] == const.MODELS["petit"]["version"]
