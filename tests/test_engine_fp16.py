"""Le moteur fp16 contre des sorties d'ONNX Runtime enregistrées.

Le fichier de test est un minuscule modèle RoBERTa aléatoire (deux couches, 32 dimensions), exporté et converti
en demi-précision avec la même recette que les modèles publiés (voir fixtures/mini_fp16/fabrique.py).
ONNX Runtime calcule en demi-précision, le moteur en float32 à partir des mêmes poids : l'écart toléré est celui-là.
"""
import json
from pathlib import Path

import numpy as np
import pytest

from custom_components.assist_fr_offline import const
from custom_components.assist_fr_offline.engine_fp16 import ONNX_FILE, Fp16Model, read_onnx_fp16

MINI = Path(__file__).parent / "fixtures" / "mini_fp16"


def test_fp16_matches_onnxruntime() -> None:
    model = Fp16Model(MINI)
    assert model.layers == 2 and len(model.labels) == 7
    for row in json.loads((MINI / "reference.json").read_text()):
        z = model.logits(row["ids"])
        assert z.dtype == np.float32
        assert np.abs(z - np.array(row["logits"])).max() < 1e-2
        assert int(z.argmax()) == int(np.argmax(row["logits"]))


def test_fp16_weights_stay_half_precision() -> None:
    """Les matrices restent des vues float16 sur le fichier, rangées dans le sens du produit x @ W."""
    p = read_onnx_fp16(MINI / ONNX_FILE)
    w = p["encoder.layer.0.intermediate.dense.weight"]
    assert w.dtype == np.float16 and w.shape == (32, 64) and not w.flags.owndata
    assert p["classifier.out_proj.weight"].shape == (32, 7)
    assert p["embeddings.word_embeddings.weight"].dtype == np.float16
    assert p["encoder.layer.0.intermediate.dense.bias"].dtype == np.float32


def test_fp16_rejects_other_files(tmp_path) -> None:
    bad = tmp_path / "model_fp16.onnx"
    bad.write_bytes(b"\x08\x01\x12\x04test")
    with pytest.raises(ValueError):
        read_onnx_fp16(bad)
    # Un fichier int8 n'est pas un fichier fp16.
    with pytest.raises(ValueError):
        read_onnx_fp16(Path(__file__).parent / "fixtures" / "mini_int8" / "onnx" / "model_int8.onnx")


def test_fp16_models_are_declared() -> None:
    for name in ("complet-fp16", "petit-fp16"):
        assert ONNX_FILE in const.MODELS[name]["files"]
        assert "model.safetensors" not in const.MODELS[name]["files"]
        assert len(const.MODELS[name]["revision"]) == 40
