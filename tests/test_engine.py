"""Le moteur float32 contre des sorties PyTorch enregistrées.

Le fichier de test est un minuscule modèle RoBERTa aléatoire (deux couches, 32 dimensions), enregistré comme les modèles
publiés sans compression (voir fixtures/mini_float32/fabrique.py). Un modèle de taille réelle peut être donné en plus.
"""
import json
import os
from pathlib import Path
import shutil

import numpy as np
import pytest

from custom_components.assist_fr_offline import engine
from custom_components.assist_fr_offline.engine import NumpyClassifier, NumpyModel, read_safetensors

MINI = Path(__file__).parent / "fixtures" / "mini_float32"
REF = os.environ.get("ASSIST_FR_REF_MODEL")
FOLDERS = [
    MINI,
    pytest.param(REF, marks=pytest.mark.skipif(not REF, reason="ASSIST_FR_REF_MODEL non défini (dossier d'un modèle + reference.json)")),
]
LONG = "allume la lampe du salon et aussi " * 30


@pytest.mark.parametrize("folder", FOLDERS)
def test_numpy_matches_pytorch(folder) -> None:
    model = NumpyModel(folder)
    for row in json.loads((Path(folder) / "reference.json").read_text()):
        z = model.logits(row["ids"])
        assert np.abs(z - np.array(row["logits"])).max() < 1e-3
        assert int(z.argmax()) == int(np.argmax(row["logits"]))
        assert abs(model.probabilities(row["ids"]).sum() - 1.0) < 1e-6


def test_weights_are_not_copied() -> None:
    """Les matrices restent des vues sur le fichier, rangées dans le sens du produit x @ W."""
    w = NumpyModel(MINI).p["encoder.layer.0.intermediate.dense.weight"]
    assert w.dtype == np.float32 and w.shape == (32, 64) and not w.flags.owndata


def test_damaged_files_are_refused(tmp_path) -> None:
    bad = tmp_path / "model.safetensors"
    bad.write_bytes(b"\xff" * 64)
    with pytest.raises(ValueError):
        read_safetensors(bad)
    # Un modèle à trois couches dans config.json, mais deux dans les poids.
    shutil.copy(MINI / "model.safetensors", bad)
    config = json.loads((MINI / "config.json").read_text())
    (tmp_path / "config.json").write_text(json.dumps({**config, "num_hidden_layers": 3}))
    with pytest.raises(ValueError, match="même modèle"):
        NumpyModel(tmp_path)


@pytest.mark.parametrize("folder", FOLDERS)
def test_truncation_does_not_depend_on_tokenizer_file(folder, tmp_path) -> None:
    """Une troncature inscrite dans tokenizer.json est ignorée : seule la limite du moteur compte."""
    for name in ("config.json", "model.safetensors"):
        shutil.copy(Path(folder) / name, tmp_path / name)
    spec = json.loads((Path(folder) / "tokenizer.json").read_text(encoding="utf-8"))
    spec["truncation"] = {"direction": "Right", "max_length": 10, "strategy": "LongestFirst", "stride": 0}
    (tmp_path / "tokenizer.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    a, b = NumpyClassifier(folder), NumpyClassifier(tmp_path)
    assert len(list(b.tokenizer.encode(LONG).ids)) > 64
    assert a.classify(LONG) == b.classify(LONG)


@pytest.mark.parametrize("threads", [True, False])
def test_the_three_most_likely(threads, monkeypatch) -> None:
    """Avec ou sans le paquet qui limite les fils de calcul, la réponse est la même."""
    if not threads:
        monkeypatch.setattr(engine, "ThreadpoolController", None)
    classifier = NumpyClassifier(MINI)
    found = classifier.classify("allume la lampe du salon")
    ids = list(classifier.tokenizer.encode("allume la lampe du salon").ids)
    p = classifier.model.probabilities(ids)
    assert ids == [5, 7, 9, 11, 13, 14, 6]
    assert [label for label, _ in found] == [classifier.labels[i] for i in np.argsort(-p)[:3]]
    assert [score for _, score in found] == pytest.approx(sorted(p, reverse=True)[:3])
