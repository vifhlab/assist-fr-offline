"""Téléchargement du modèle : fichiers écrits, empreintes vérifiées, erreurs lisibles."""
import hashlib

import pytest

from custom_components.assist_fr_offline import const, download

FILES = {"config.json": b'{"a": 1}', "tokenizer.json": b"{}", "model.safetensors": b"\x00" * 3_000_000}


@pytest.fixture
def small_model(hass, monkeypatch, tmp_path):
    """Un faux modèle de trois petits fichiers, avec leurs vraies empreintes, dans un dossier de configuration jetable."""
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    spec = {"version": "1.0", "repo": "exemple/modele", "revision": "abc", "files": {n: hashlib.sha256(d).hexdigest() for n, d in FILES.items()}}
    monkeypatch.setitem(const.MODELS, "essai", spec)
    return spec


def _url(spec, name):
    return const.HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)


async def test_download_writes_and_checks(hass, aioclient_mock, small_model):
    for name, data in FILES.items():
        aioclient_mock.get(_url(small_model, name), content=data)
    directory = await download.async_ensure_model(hass, "essai")
    assert str(directory).startswith(hass.config.path(".cache"))
    for name, data in FILES.items():
        assert (directory / name).read_bytes() == data
    assert not list(directory.glob("*.part"))
    assert aioclient_mock.call_count == 3
    # Deuxième appel : tout est là et conforme, rien n'est retéléchargé.
    await download.async_ensure_model(hass, "essai")
    assert aioclient_mock.call_count == 3


async def test_download_replaces_corrupted_file(hass, aioclient_mock, small_model):
    for name, data in FILES.items():
        aioclient_mock.get(_url(small_model, name), content=data)
    directory = await download.async_ensure_model(hass, "essai")
    (directory / "config.json").write_bytes(b"abime")
    await download.async_ensure_model(hass, "essai")
    assert (directory / "config.json").read_bytes() == FILES["config.json"]
    assert aioclient_mock.call_count == 4


async def test_download_rejects_wrong_digest(hass, aioclient_mock, small_model):
    aioclient_mock.get(_url(small_model, "config.json"), content=b"autre chose")
    with pytest.raises(download.ModelError, match="empreinte"):
        await download.async_ensure_model(hass, "essai")
    directory = download.model_dir(hass, "essai")
    assert not (directory / "config.json").exists()
    assert not list(directory.glob("*.part"))


@pytest.mark.parametrize("status", [401, 404])
async def test_download_private_or_missing(hass, aioclient_mock, small_model, status):
    aioclient_mock.get(_url(small_model, "config.json"), status=status)
    with pytest.raises(download.ModelError, match="privé"):
        await download.async_ensure_model(hass, "essai")


async def test_manual_copy_is_accepted(hass, aioclient_mock, small_model):
    """Des fichiers copiés à la main, aux bonnes empreintes, suffisent : aucun accès au réseau."""
    directory = download.model_dir(hass, "essai")
    directory.mkdir(parents=True)
    for name, data in FILES.items():
        (directory / name).write_bytes(data)
    await download.async_ensure_model(hass, "essai")
    assert aioclient_mock.call_count == 0


async def test_download_keeps_subfolders(hass, aioclient_mock, monkeypatch, tmp_path):
    """Un fichier rangé dans un sous-dossier du dépôt (onnx/model_int8.onnx) garde ce rangement."""
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    data = b"\x01" * 1000
    spec = {"version": "1.0", "repo": "exemple/modele", "revision": "abc", "files": {"onnx/model_int8.onnx": hashlib.sha256(data).hexdigest()}}
    monkeypatch.setitem(const.MODELS, "essai-int8", spec)
    aioclient_mock.get(_url(spec, "onnx/model_int8.onnx"), content=data)
    directory = await download.async_ensure_model(hass, "essai-int8")
    assert (directory / "onnx" / "model_int8.onnx").read_bytes() == data
    assert not list(directory.rglob("*.part"))
