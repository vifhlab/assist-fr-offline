"""Moteur de calcul fp16 : le modèle ONNX en demi-précision, lu et calculé en numpy pur.

Le fichier onnx/model_fp16.onnx publié contient les mêmes poids que le modèle complet, arrondis sur
16 bits. numpy ne sait pas calculer vite en demi-précision : les poids restent donc sur 16 bits en
mémoire (des vues sur le fichier), et chaque matrice est convertie en float32 dans un tampon
réutilisé, le temps de son produit. Le calcul lui-même est celui du moteur float32 (engine.py).

Résultat : les réponses du modèle en précision complète, pour environ moitié moins de mémoire.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .engine import NumpyModel
from .onnx_file import OnnxGraph, layer_role

ONNX_FILE = "onnx/model_fp16.onnx"


def read_onnx_fp16(path: str | Path) -> dict[str, np.ndarray]:
    """Rend les poids d'un modèle ONNX en demi-précision, sous les noms du modèle d'origine.

    Les matrices des couches denses (nom.weight) sont rendues dans le sens du produit x @ W, en float16 :
    ce sont des vues sur le fichier (mmap). Les biais et les LayerNorm, petits, sont convertis en float32.
    """
    graph = OnnxGraph(path)
    out: dict[str, np.ndarray] = {}
    for node in graph.nodes:
        if node.op == "MatMul" and len(node.inputs) == 2 and node.inputs[1] in graph.weights:
            # MatMul (poids, déjà dans le sens x @ W) -> Add (biais, qui porte le nom de la couche)
            add = graph.after(node)
            weight, bias = graph.array(node.inputs[1]), graph.weight_of(add)
            if add.op != "Add" or bias is None:
                raise ValueError("graphe ONNX inattendu")
        elif node.op == "Gemm":
            # Gemm (tête de classification) : poids rangés sorties x entrées, donc transposés ici
            weight, bias = graph.array(node.inputs[1]).T, node.inputs[2]
        else:
            continue
        role = layer_role(bias)
        out[role + ".weight"] = weight
        out[role + ".bias"] = graph.float32(bias)
    for name in graph.weights:
        if "LayerNorm" in name:
            out[name.replace("roberta.", "")] = graph.float32(name)
        elif name.startswith("roberta.embeddings.") and name.endswith("_embeddings.weight"):
            out[name.replace("roberta.", "")] = graph.array(name)
    tables = [f"embeddings.{name}_embeddings.weight" for name in ("word", "position", "token_type")]
    if not {*tables, "classifier.out_proj.weight", "embeddings.LayerNorm.weight"} <= set(out):
        raise ValueError("ce fichier ONNX n'est pas le modèle fp16 attendu")
    if any(v.dtype != np.float16 for k, v in out.items() if k.endswith(".weight") and v.ndim == 2):
        raise ValueError("ce fichier ONNX n'est pas en demi-précision")
    return out


class Fp16Model(NumpyModel):
    """Le réseau en demi-précision : même calcul que NumpyModel, poids gardés sur 16 bits en mémoire."""

    # Un seul fil de calcul : la conversion des poids, faite sur un fil, domine ; quatre fils ne font rien gagner.
    max_threads = 1

    def _load(self, model_dir: Path) -> None:
        self.p = read_onnx_fp16(model_dir / ONNX_FILE)
        # Tampon réutilisé pour convertir une matrice en float32 le temps d'un produit.
        self._buffer = np.empty(max(v.size for k, v in self.p.items() if v.ndim == 2 and "embeddings" not in k), np.float32)

    def _product(self, x: np.ndarray, role: str) -> np.ndarray:
        half = self.p[role + ".weight"]
        w = self._buffer[: half.size].reshape(half.shape)
        np.copyto(w, half)
        return x @ w + self.p[role + ".bias"]

    def _rows(self, name: str, index: np.ndarray) -> np.ndarray:
        return super()._rows(name, index).astype(np.float32)
