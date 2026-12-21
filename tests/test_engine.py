"""Le moteur numpy contre des sorties PyTorch enregistrées (modèle de base public + tête aléatoire)."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from custom_components.assist_fr_offline.engine import NumpyModel

REF = os.environ.get("ASSIST_FR_REF_MODEL")


@pytest.mark.skipif(not REF, reason="ASSIST_FR_REF_MODEL non défini (dossier d'un modèle + reference.json)")
def test_numpy_matches_pytorch() -> None:
    model = NumpyModel(REF)
    for row in json.loads((Path(REF) / "reference.json").read_text()):
        z = model.logits(row["ids"])
        assert np.abs(z - np.array(row["logits"])).max() < 1e-3
        assert int(z.argmax()) == int(np.argmax(row["logits"]))


@pytest.mark.skipif(not REF, reason="ASSIST_FR_REF_MODEL non défini (dossier d'un modèle + reference.json)")
def test_truncation_does_not_depend_on_tokenizer_file(tmp_path) -> None:
    """Une troncature inscrite dans tokenizer.json est ignorée : seule la limite du moteur compte."""
    import shutil

    from custom_components.assist_fr_offline.engine import NumpyClassifier

    for name in ("config.json", "model.safetensors"):
        shutil.copy(Path(REF) / name, tmp_path / name)
    spec = json.loads((Path(REF) / "tokenizer.json").read_text(encoding="utf-8"))
    spec["truncation"] = {"direction": "Right", "max_length": 48, "strategy": "LongestFirst", "stride": 0}
    (tmp_path / "tokenizer.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    long_text = "allume la lampe du salon et aussi " * 30
    a, b = NumpyClassifier(REF), NumpyClassifier(tmp_path)
    assert len(list(b.tokenizer.encode(long_text).ids)) > 64
    assert a.classify(long_text) == b.classify(long_text)
