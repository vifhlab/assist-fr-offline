"""Moteur de calcul int8 : le modèle ONNX quantifié, lu et calculé en numpy pur.

ONNX Runtime n'existe pas pour Home Assistant OS. Ce module lit donc directement le fichier
onnx/model_int8.onnx publié (voir onnx_file.py) et refait le calcul
de la quantification dynamique : avant chaque produit de matrices, les activations sont ramenées
à des entiers sur 8 bits (DynamicQuantizeLinear), puis multipliées par les poids int8 (MatMulInteger).

Les poids restent en int8 en mémoire (environ quatre fois moins que le modèle float32) : c'est la
version à choisir sur une petite machine, un Raspberry Pi par exemple.

Les produits d'entiers sont faits en float32 par tranches assez courtes pour rester exacts
(toutes les sommes partielles sont des entiers inférieurs à 2^24).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .engine import NumpyModel
from .onnx_file import OnnxGraph, layer_role

ONNX_FILE = "onnx/model_int8.onnx"
_EXACT = 1 << 24  # au-delà, un entier n'est plus toujours représentable en float32
# Coefficients de Tchebychev de erfc (Numerical Recipes, 3e édition, paragraphe 6.2).
_COF = (-1.3026537197817094, 6.4196979235649026e-1, 1.9476473204185836e-2, -9.561514786808631e-3,
        -9.46595344482036e-4, 3.66839497852761e-4, 4.2523324806907e-5, -2.0278578112534e-5,
        -1.624290004647e-6, 1.303655835580e-6, 1.5626441722e-8, -8.5238095915e-8, 6.529054439e-9,
        5.059343495e-9, -9.91364156e-10, -2.27365122e-10, 9.6467911e-11, 2.394038e-12, -6.886027e-12,
        8.94487e-13, 3.13092e-13, -1.12708e-13, 3.81e-16, 7.106e-15, -1.523e-15, -9.4e-17, 1.21e-16, -2.8e-17)


def read_onnx_int8(path: str | Path) -> dict[str, np.ndarray]:
    """Rend les poids d'un modèle ONNX quantifié dynamiquement, sous des noms simples.

    Pour chaque couche dense « rôle » : rôle.q (int8), rôle.scale (une échelle par sortie), rôle.bias.
    Pour chaque table de plongements : embeddings.nom.q (uint8), .scale, .zp. Plus les LayerNorm.
    Les grandes matrices restent des vues sur le fichier (mmap) : le système les charge à la demande.
    """
    graph = OnnxGraph(path)
    producer = {o: node for node in graph.nodes for o in node.outputs}
    out: dict[str, np.ndarray] = {}
    for node in graph.nodes:
        if node.op != "MatMulInteger":
            continue
        # MatMulInteger -> Cast -> Mul (échelles) -> Add (biais)
        _, weight, _, zero = node.inputs
        cast = graph.after(node)
        mul = graph.after(cast)
        add = graph.after(mul)
        if (cast.op, mul.op, add.op) != ("Cast", "Mul", "Add"):
            raise ValueError("graphe ONNX inattendu")
        scales = producer[next(i for i in mul.inputs if i != cast.outputs[0])]
        bias, scale = graph.weight_of(add), graph.weight_of(scales)
        if bias is None or scale is None:
            raise ValueError("graphe ONNX inattendu")
        if graph.array(zero).any():
            raise ValueError("poids ONNX à point zéro non nul : non géré")
        role = layer_role(bias)
        out[role + ".q"] = graph.array(weight)
        out[role + ".scale"] = graph.float32(scale)
        out[role + ".bias"] = graph.float32(bias)
    for name in ("word_embeddings", "position_embeddings", "token_type_embeddings"):
        base = f"roberta.embeddings.{name}.weight"
        if base + "_quantized" not in graph.weights:
            raise ValueError("ce fichier ONNX n'est pas le modèle int8 attendu")
        out[f"embeddings.{name}.q"] = graph.array(base + "_quantized")
        out[f"embeddings.{name}.scale"] = graph.float32(base + "_scale").reshape(1)
        out[f"embeddings.{name}.zp"] = np.array(graph.array(base + "_zero_point")).reshape(1)
    for name in graph.weights:
        if "LayerNorm" in name:
            out[name.replace("roberta.", "")] = graph.float32(name)
    if "classifier.out_proj.q" not in out or "embeddings.LayerNorm.weight" not in out:
        raise ValueError("ce fichier ONNX n'est pas le modèle int8 attendu")
    return out


def _erf(x: np.ndarray) -> np.ndarray:
    """erf en double précision (erreur de l'ordre de 1e-16), sur un tableau."""
    z = np.abs(x).astype(np.float64)
    t = 2.0 / (2.0 + z)
    ty = 4.0 * t - 2.0
    d = np.zeros_like(z)
    dd = np.zeros_like(z)
    for c in _COF[:0:-1]:
        d, dd = ty * d - dd + c, d
    r = 1.0 - t * np.exp(-z * z + 0.5 * (_COF[0] + ty * d) - dd)
    return np.where(x < 0, -r, r)


def _gelu(x: np.ndarray) -> np.ndarray:
    e = _erf(x / np.float32(1.4142135381698608)).astype(np.float32)
    return x * (e + np.float32(1)) * np.float32(0.5)


def _quantize(x: np.ndarray) -> tuple[np.ndarray, np.float32]:
    """DynamicQuantizeLinear : uint8 sur [min(0, min x), max(0, max x)]. Rend les entiers centrés et l'échelle."""
    low = min(np.float32(0), x.min())
    high = max(np.float32(0), x.max())
    scale = np.float32((high - low) / np.float32(255))
    if scale == 0:
        return np.zeros(x.shape, np.float32), np.float32(1)
    zero = np.clip(np.rint(-low / scale), 0, 255)
    q = np.clip(np.rint(x / scale) + zero, 0, 255)
    return (q - zero).astype(np.float32), scale


class Int8Model(NumpyModel):
    """Le réseau quantifié : même déroulé que NumpyModel, avec des produits d'entiers."""

    # Un seul fil de calcul : sur ces petites matrices, quatre fils font gagner 20 % de temps pour trois fois
    # plus de processeur, et cette version vise les petites machines.
    max_threads = 1
    _gelu = staticmethod(_gelu)

    def _load(self, model_dir: Path) -> None:
        self.p = p = read_onnx_int8(model_dir / ONNX_FILE)
        roles = [k[:-2] for k in p if k.endswith(".q") and not k.startswith("embeddings.")]
        # Tranche maximale de lignes de W telle que 255 * max|w| * tranche < 2^24, calculée une fois.
        self.chunk = {}
        for role in roles:
            worst = 255 * max(1, int(np.abs(p[role + ".q"].astype(np.int16)).max()))
            self.chunk[role] = max(1, (_EXACT - 1) // worst)
        # Tampon réutilisé pour convertir une matrice int8 en float32 le temps d'un produit.
        self._buffer = np.empty(max(p[role + ".q"].size for role in roles), np.float32)

    def _prepare(self, x: np.ndarray) -> tuple[np.ndarray, np.float32]:
        return _quantize(x)

    def _product(self, x: tuple[np.ndarray, np.float32], role: str) -> np.ndarray:
        a, scale = x
        q = self.p[role + ".q"]
        w = self._buffer[: q.size].reshape(q.shape)
        np.copyto(w, q, casting="unsafe")
        k = self.chunk[role]
        if q.shape[0] <= k:
            y = a @ w  # entiers exacts en float32
        else:
            y = np.zeros((*a.shape[:-1], q.shape[1]), np.float64)  # somme des tranches en float64
            for i in range(0, q.shape[0], k):
                y += a[..., i:i + k] @ w[i:i + k]
            y = y.astype(np.float32)
        return y * (scale * self.p[role + ".scale"]) + self.p[role + ".bias"]

    def _rows(self, name: str, index: np.ndarray) -> np.ndarray:
        q = np.asarray(self.p[f"embeddings.{name}.q"][index]).astype(np.int32) - int(self.p[f"embeddings.{name}.zp"][0])
        return q.astype(np.float32) * self.p[f"embeddings.{name}.scale"][0]

    # L'ordre des opérations de ces deux calculs est celui du fichier ONNX, pour les mêmes arrondis.

    def _embed(self, ids: np.ndarray, positions: np.ndarray) -> np.ndarray:
        return self._rows("word_embeddings", ids) + self._rows("token_type_embeddings", np.zeros_like(ids)) + self._rows("position_embeddings", positions)

    def _similarity(self, q: np.ndarray, k: np.ndarray) -> np.ndarray:
        c = np.float32(q.shape[-1] ** -0.25)  # 1 / racine(dh), réparti sur q et k
        return (q * c) @ (k * c)
