"""Le moteur int8 contre des sorties d'ONNX Runtime enregistrées.

Le fichier de test est un minuscule modèle RoBERTa aléatoire (deux couches, 32 dimensions), exporté et quantifié
avec la même recette que les modèles publiés (voir fixtures/mini_int8/fabrique.py).
"""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from custom_components.assist_fr_offline import const
from custom_components.assist_fr_offline.engine_int8 import ONNX_FILE, Int8Model, read_onnx_int8

MINI = Path(__file__).parent / "fixtures" / "mini_int8"
REF = os.environ.get("ASSIST_FR_REF_INT8")


def test_int8_matches_onnxruntime() -> None:
    model = Int8Model(MINI)
    assert model.layers == 2 and len(model.labels) == 7
    for row in json.loads((MINI / "reference.json").read_text()):
        z = model.logits(row["ids"])
        assert np.abs(z - np.array(row["logits"])).max() < 1e-3
        assert int(z.argmax()) == int(np.argmax(row["logits"]))
        assert abs(model.probabilities(row["ids"]).sum() - 1.0) < 1e-9


def test_int8_large_layers_are_summed_by_slices() -> None:
    """Une couche trop large pour des entiers exacts en float32 est calculée par tranches : même réponse."""
    model, sliced = Int8Model(MINI), Int8Model(MINI)
    sliced.chunk = dict.fromkeys(sliced.chunk, 5)
    for row in json.loads((MINI / "reference.json").read_text()):
        np.testing.assert_allclose(sliced.logits(row["ids"]), model.logits(row["ids"]), rtol=1e-6)


def test_int8_weights_stay_int8() -> None:
    """Les matrices restent des vues int8 sur le fichier : rien n'est converti en float32 au chargement."""
    p = read_onnx_int8(MINI / ONNX_FILE)
    q = p["encoder.layer.0.intermediate.dense.q"]
    assert q.dtype == np.int8 and q.shape == (32, 64) and not q.flags.owndata
    assert p["encoder.layer.0.intermediate.dense.scale"].shape == (64,)
    assert p["embeddings.word_embeddings.q"].dtype == np.uint8
    assert int(np.abs(q.astype(np.int16)).max()) <= 64  # reduce_range


def test_int8_rejects_other_files(tmp_path) -> None:
    bad = tmp_path / "model_int8.onnx"
    bad.write_bytes(b"\x08\x01\x12\x04test")
    with pytest.raises(ValueError):
        read_onnx_int8(bad)


def test_int8_models_are_declared() -> None:
    for name in ("complet-int8", "petit-int8"):
        assert ONNX_FILE in const.MODELS[name]["files"]
        assert len(const.MODELS[name]["revision"]) == 40


@pytest.mark.skipif(not REF, reason="ASSIST_FR_REF_INT8 non défini (dossier d'un modèle int8 + reference.json)")
def test_int8_full_size_model() -> None:
    model = Int8Model(REF)
    for row in json.loads((Path(REF) / "reference.json").read_text()):
        assert np.abs(model.logits(row["ids"]) - np.array(row["logits"])).max() < 1e-4
