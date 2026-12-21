"""Moteur de calcul fp16 : le modèle ONNX en demi-précision, lu et calculé en numpy pur.

Le fichier onnx/model_fp16.onnx publié contient les mêmes poids que le modèle complet, arrondis sur
16 bits. numpy ne sait pas calculer vite en demi-précision : les poids restent donc sur 16 bits en
mémoire (des vues sur le fichier), et chaque matrice est convertie en float32 dans un tampon
réutilisé, le temps de son produit. Le calcul lui-même est celui du moteur float32 (engine.py).

Résultat : les réponses du modèle en précision complète, pour environ moitié moins de mémoire.
"""
from __future__ import annotations

import mmap
from pathlib import Path

import numpy as np

from .engine import NumpyModel
from .engine_int8 import _array, _fields, _tensor, _text

ONNX_FILE = "onnx/model_fp16.onnx"
_FLOAT16 = 10  # type de tenseur ONNX


def _array16(buf, info: dict) -> np.ndarray:
    if info["dtype"] != _FLOAT16:
        return _array(buf, info)
    if info["external"]:
        raise ValueError("tenseur ONNX d'un type inattendu")
    if info["raw"] is not None:
        a, b = info["raw"]
        data = np.frombuffer(buf, dtype="<f2", count=(b - a) // 2, offset=a)
    else:  # sans données brutes, la demi-précision est rangée bit à bit dans des entiers
        data = np.array(info["ints"] or [], dtype=np.uint16).view(np.float16)
    return data.reshape(info["dims"])


def read_onnx_fp16(path: str | Path) -> dict[str, np.ndarray]:
    """Rend les poids d'un modèle ONNX en demi-précision, sous les noms du modèle d'origine.

    Les matrices des couches denses (nom.weight) sont rendues dans le sens du produit x @ W, en float16 :
    ce sont des vues sur le fichier (mmap). Les biais et les LayerNorm, petits, sont convertis en float32.
    """
    with Path(path).open("rb") as f:
        buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    graph = next((v for n, w, v in _fields(buf, 0, len(buf)) if n == 7 and w == 2), None)
    if graph is None:
        raise ValueError("fichier ONNX sans graphe")
    init: dict[str, dict] = {}
    nodes = []
    for number, wire, value in _fields(buf, *graph):
        if number == 5 and wire == 2:  # initializer
            name, info = _tensor(buf, value)
            init[name] = info
        elif number == 1 and wire == 2:  # node
            node = {"in": [], "out": [], "op": ""}
            for n, w, v in _fields(buf, *value):
                if n == 1:
                    node["in"].append(_text(buf, v))
                elif n == 2:
                    node["out"].append(_text(buf, v))
                elif n == 4:
                    node["op"] = _text(buf, v)
            nodes.append(node)
    consumers: dict[str, list[dict]] = {}
    for node in nodes:
        for i in node["in"]:
            consumers.setdefault(i, []).append(node)

    def get(name: str) -> np.ndarray:
        return _array16(buf, init[name])

    def small(name: str) -> np.ndarray:
        return np.array(get(name), dtype=np.float32)

    out: dict[str, np.ndarray] = {}
    for node in nodes:
        if node["op"] == "MatMul" and len(node["in"]) == 2 and node["in"][1] in init:
            # MatMul (poids, déjà dans le sens x @ W) -> Add (biais, qui porte le nom de la couche)
            add = consumers[node["out"][0]][0]
            bias = next((i for i in add["in"] if i in init), None)
            if add["op"] != "Add" or bias is None or not bias.endswith(".bias"):
                raise ValueError("graphe ONNX inattendu")
            role = bias[: -len(".bias")].replace("roberta.", "")
            out[role + ".weight"] = get(node["in"][1])
            out[role + ".bias"] = small(bias)
        elif node["op"] == "Gemm":
            # Gemm (tête de classification) : poids rangés sorties x entrées, donc transposés ici
            _, weight, bias = node["in"]
            role = bias[: -len(".bias")].replace("roberta.", "")
            out[role + ".weight"] = get(weight).T
            out[role + ".bias"] = small(bias)
    for name in ("word_embeddings", "position_embeddings", "token_type_embeddings"):
        if f"roberta.embeddings.{name}.weight" not in init:
            raise ValueError("ce fichier ONNX n'est pas le modèle fp16 attendu")
        out[f"embeddings.{name}.weight"] = get(f"roberta.embeddings.{name}.weight")
    for name in init:
        if "LayerNorm" in name:
            out[name.replace("roberta.", "")] = small(name)
    if "classifier.out_proj.weight" not in out or "embeddings.LayerNorm.weight" not in out:
        raise ValueError("ce fichier ONNX n'est pas le modèle fp16 attendu")
    if any(v.dtype != np.float16 for k, v in out.items() if k.endswith(".weight") and v.ndim == 2):
        raise ValueError("ce fichier ONNX n'est pas en demi-précision")
    return out


class Fp16Model(NumpyModel):
    """Le réseau en demi-précision : même calcul que NumpyModel, poids gardés sur 16 bits en mémoire."""

    # Un seul fil de calcul : la conversion des poids, faite sur un fil, domine ; quatre fils ne font rien gagner.
    max_threads = 1

    def _load(self, model_dir: Path) -> None:
        self.p = p = read_onnx_fp16(Path(model_dir) / ONNX_FILE)
        self.prefix = ""
        self.w = {k: v for k, v in p.items() if k.endswith(".weight") and v.ndim == 2 and "embeddings" not in k}
        if len({k.split(".")[2] for k in p if k.startswith("encoder.layer.")}) != self.layers:
            raise ValueError("le fichier ONNX et config.json ne décrivent pas le même modèle")
        # Tampon réutilisé pour convertir une matrice en float32 le temps d'un produit.
        self._buffer = np.empty(max(v.size for v in self.w.values()), np.float32)

    def _weight(self, name: str) -> np.ndarray:
        half = self.w[name]
        w = self._buffer[: half.size].reshape(half.shape)
        np.copyto(w, half)
        return w

    def _rows(self, name: str, index) -> np.ndarray:
        return np.asarray(self.p[name][index]).astype(np.float32)
