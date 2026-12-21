"""Moteur de calcul int8 : le modèle ONNX quantifié, lu et calculé en numpy pur.

ONNX Runtime n'existe pas pour Home Assistant OS. Ce module lit donc directement le fichier
onnx/model_int8.onnx publié (un petit lecteur protobuf, sans le paquet onnx) et refait le calcul
de la quantification dynamique : avant chaque produit de matrices, les activations sont ramenées
à des entiers sur 8 bits (DynamicQuantizeLinear), puis multipliées par les poids int8 (MatMulInteger).

Les poids restent en int8 en mémoire (environ quatre fois moins que le modèle float32) : c'est la
version à choisir sur une petite machine, un Raspberry Pi par exemple.

Les produits d'entiers sont faits en float32 par tranches assez courtes pour rester exacts
(toutes les sommes partielles sont des entiers inférieurs à 2^24).
"""
from __future__ import annotations

import json
import mmap
from pathlib import Path

import numpy as np

ONNX_FILE = "onnx/model_int8.onnx"
_EXACT = 1 << 24  # au-delà, un entier n'est plus toujours représentable en float32
# Types de tenseur ONNX utiles ici : FLOAT, UINT8, INT8, INT32, INT64.
_ONNX_DTYPES = {1: "<f4", 2: "u1", 3: "i1", 6: "<i4", 7: "<i8"}
# Coefficients de Tchebychev de erfc (Numerical Recipes, 3e édition, paragraphe 6.2).
_COF = (-1.3026537197817094, 6.4196979235649026e-1, 1.9476473204185836e-2, -9.561514786808631e-3,
        -9.46595344482036e-4, 3.66839497852761e-4, 4.2523324806907e-5, -2.0278578112534e-5,
        -1.624290004647e-6, 1.303655835580e-6, 1.5626441722e-8, -8.5238095915e-8, 6.529054439e-9,
        5.059343495e-9, -9.91364156e-10, -2.27365122e-10, 9.6467911e-11, 2.394038e-12, -6.886027e-12,
        8.94487e-13, 3.13092e-13, -1.12708e-13, 3.81e-16, 7.106e-15, -1.523e-15, -9.4e-17, 1.21e-16, -2.8e-17)


# --- Lecture du fichier ONNX (format protobuf), sans le copier en mémoire -------------------------------


def _varint(buf, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = buf[i]
        i += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, i
        shift += 7


def _fields(buf, start: int, end: int):
    """Parcourt un message protobuf : (numéro du champ, type de fil, valeur ou (début, fin))."""
    i = start
    while i < end:
        key, i = _varint(buf, i)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, i = _varint(buf, i)
            yield number, wire, value
        elif wire == 2:
            size, i = _varint(buf, i)
            yield number, wire, (i, i + size)
            i += size
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            yield number, wire, (i, i + size)
            i += size
        else:
            raise ValueError("fichier ONNX illisible")


def _text(buf, span: tuple[int, int]) -> str:
    return bytes(buf[span[0]:span[1]]).decode("utf-8")


def _varints(buf, span: tuple[int, int]) -> list[int]:
    out, i = [], span[0]
    while i < span[1]:
        value, i = _varint(buf, i)
        out.append(value)
    return out


def _tensor(buf, span: tuple[int, int]) -> tuple[str, dict]:
    """Décrit un TensorProto sans lire ses données."""
    info: dict = {"dims": [], "raw": None, "floats": None, "ints": None, "dtype": 0, "external": False}
    name = ""
    for number, wire, value in _fields(buf, *span):
        if number == 1:  # dims
            info["dims"] += _varints(buf, value) if wire == 2 else [value]
        elif number == 2:
            info["dtype"] = value
        elif number == 4 and wire == 2:  # float_data
            info["floats"] = value
        elif number in (5, 7):  # int32_data, int64_data
            info["ints"] = (info["ints"] or []) + (_varints(buf, value) if wire == 2 else [value])
        elif number == 8:
            name = _text(buf, value)
        elif number == 9:
            info["raw"] = value
        elif number == 14 and value == 1:  # données dans un fichier à part
            info["external"] = True
    return name, info


def _array(buf, info: dict) -> np.ndarray:
    if info["external"] or info["dtype"] not in _ONNX_DTYPES:
        raise ValueError("tenseur ONNX d'un type inattendu")
    dtype = np.dtype(_ONNX_DTYPES[info["dtype"]])
    if info["raw"] is not None:
        a, b = info["raw"]
        data = np.frombuffer(buf, dtype=dtype, count=(b - a) // dtype.itemsize, offset=a)
    elif info["floats"] is not None:
        a, b = info["floats"]
        data = np.frombuffer(buf, dtype="<f4", count=(b - a) // 4, offset=a)
    else:
        data = np.array(info["ints"] or [], dtype=np.int64).astype(dtype)
    return data.reshape(info["dims"])


def read_onnx_int8(path: str | Path) -> dict[str, np.ndarray]:
    """Rend les poids d'un modèle ONNX quantifié dynamiquement, sous des noms simples.

    Pour chaque couche dense « rôle » : rôle.q (int8), rôle.scale (une échelle par sortie), rôle.bias.
    Pour chaque table de plongements : embeddings.nom.q (uint8), .scale, .zp. Plus les LayerNorm.
    Les grandes matrices restent des vues sur le fichier (mmap) : le système les charge à la demande.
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
    producer = {o: node for node in nodes for o in node["out"]}
    consumers: dict[str, list[dict]] = {}
    for node in nodes:
        for i in node["in"]:
            consumers.setdefault(i, []).append(node)

    def get(name: str) -> np.ndarray:
        return _array(buf, init[name])

    out: dict[str, np.ndarray] = {}
    for node in nodes:
        if node["op"] != "MatMulInteger":
            continue
        # MatMulInteger -> Cast -> Mul (échelles) -> Add (biais)
        _, wq, _, wzp = node["in"]
        cast = consumers[node["out"][0]][0]
        mul = consumers[cast["out"][0]][0]
        add = consumers[mul["out"][0]][0]
        if (cast["op"], mul["op"], add["op"]) != ("Cast", "Mul", "Add"):
            raise ValueError("graphe ONNX inattendu")
        bias = next(i for i in add["in"] if i in init)
        scales = producer[next(i for i in mul["in"] if i != cast["out"][0])]
        wscale = next(i for i in scales["in"] if i in init)
        if get(wzp).any():
            raise ValueError("poids ONNX à point zéro non nul : non géré")
        role = bias[: -len(".bias")].replace("roberta.", "")
        out[role + ".q"] = get(wq)
        out[role + ".scale"] = np.array(get(wscale), dtype=np.float32)
        out[role + ".bias"] = np.array(get(bias), dtype=np.float32)
    for name in ("word_embeddings", "position_embeddings", "token_type_embeddings"):
        base = f"roberta.embeddings.{name}.weight"
        out[f"embeddings.{name}.q"] = get(base + "_quantized")
        out[f"embeddings.{name}.scale"] = np.array(get(base + "_scale"), dtype=np.float32).reshape(1)
        out[f"embeddings.{name}.zp"] = np.array(get(base + "_zero_point")).reshape(1)
    for name in init:
        if "LayerNorm" in name:
            out[name.replace("roberta.", "")] = np.array(get(name), dtype=np.float32)
    if "classifier.out_proj.q" not in out or "embeddings.LayerNorm.weight" not in out:
        raise ValueError("ce fichier ONNX n'est pas le modèle int8 attendu")
    return out


# --- Calcul ---------------------------------------------------------------------------------------------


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


def _layer_norm(x: np.ndarray, g: np.ndarray, b: np.ndarray, eps: np.float32) -> np.ndarray:
    m = x.mean(axis=-1, keepdims=True)
    v = ((x - m) ** 2).mean(axis=-1, keepdims=True)
    return ((x - m) / np.sqrt(v + eps) * g + b).astype(np.float32)


class Int8Model:
    """Le réseau quantifié seul : identifiants de jetons en entrée, scores par intention en sortie."""

    # Un seul fil de calcul : sur ces petites matrices, quatre fils font gagner 20 % de temps pour trois fois
    # plus de processeur, et cette version vise les petites machines.
    max_threads = 1

    def __init__(self, model_dir: str | Path) -> None:
        model_dir = Path(model_dir)
        c = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        self.config = c
        self.heads = int(c["num_attention_heads"])
        self.eps = np.float32(c.get("layer_norm_eps", 1e-5))
        self.pad = int(c.get("pad_token_id", 1))
        self.labels = [c["id2label"][str(i)] for i in range(len(c["id2label"]))]
        self.p = p = read_onnx_int8(model_dir / ONNX_FILE)
        self.layers = len({k.split(".")[2] for k in p if k.startswith("encoder.layer.")})
        roles = [k[:-2] for k in p if k.endswith(".q") and not k.startswith("embeddings.")]
        # Tranche maximale de lignes de W telle que 255 * max|w| * tranche < 2^24, calculée une fois.
        self.chunk = {}
        for role in roles:
            q = p[role + ".q"]
            worst = 255 * max(1, int(np.abs(q.astype(np.int16)).max()))
            self.chunk[role] = max(1, (_EXACT - 1) // worst)
        # Tampon réutilisé pour convertir une matrice int8 en float32 le temps d'un produit.
        self._buffer = np.empty(max(p[role + ".q"].size for role in roles), np.float32)

    def _dense(self, x: np.ndarray, role: str, pre: tuple[np.ndarray, np.float32] | None = None) -> np.ndarray:
        """x @ W + b. pre = entrée déjà quantifiée (les projections q, k et v partagent la leur)."""
        p = self.p
        a, scale = pre if pre is not None else _quantize(x)
        q = p[role + ".q"]
        w = self._buffer[: q.size].reshape(q.shape)
        np.copyto(w, q, casting="unsafe")
        k = self.chunk[role]
        if q.shape[0] <= k:
            y = a @ w  # entiers exacts en float32
        else:
            y = np.zeros(a.shape[:-1] + (q.shape[1],), np.float64)  # somme des tranches en float64
            for i in range(0, q.shape[0], k):
                y += a[..., i:i + k] @ w[i:i + k]
            y = y.astype(np.float32)
        return y * (scale * p[role + ".scale"]) + p[role + ".bias"]

    def _embedding(self, name: str, index: np.ndarray) -> np.ndarray:
        p = self.p
        q = np.asarray(p[f"embeddings.{name}.q"][index]).astype(np.int32) - int(p[f"embeddings.{name}.zp"][0])
        return q.astype(np.float32) * p[f"embeddings.{name}.scale"][0]

    def logits(self, ids: list[int]) -> np.ndarray:
        """Scores bruts pour une phrase déjà découpée en identifiants."""
        p = self.p
        ids_a = np.asarray(ids, dtype=np.int64)
        n = len(ids_a)
        # Positions à la façon RoBERTa : pad + 1, pad + 2, ... (aucun remplissage ici).
        pos = np.arange(self.pad + 1, self.pad + 1 + n)
        x = (
            self._embedding("word_embeddings", ids_a) + self._embedding("token_type_embeddings", np.zeros(n, np.int64))
        ) + self._embedding("position_embeddings", pos)
        x = _layer_norm(x, p["embeddings.LayerNorm.weight"], p["embeddings.LayerNorm.bias"], self.eps)
        d = x.shape[-1]
        h = self.heads
        dh = d // h
        c = np.float32(dh ** -0.25)  # 1 / racine(dh), réparti sur q et k comme dans le fichier ONNX
        for i in range(self.layers):
            b = f"encoder.layer.{i}."
            pre = _quantize(x)
            q = self._dense(x, b + "attention.self.query", pre).reshape(n, h, dh).transpose(1, 0, 2) * c
            k = self._dense(x, b + "attention.self.key", pre).reshape(n, h, dh).transpose(1, 2, 0) * c
            v = self._dense(x, b + "attention.self.value", pre).reshape(n, h, dh).transpose(1, 0, 2)
            s = q @ k
            s = s - s.max(axis=-1, keepdims=True)
            np.exp(s, out=s)
            s /= s.sum(axis=-1, keepdims=True)
            a = np.ascontiguousarray((s @ v).transpose(1, 0, 2)).reshape(n, d)
            a = self._dense(a, b + "attention.output.dense")
            x = _layer_norm(a + x, p[b + "attention.output.LayerNorm.weight"], p[b + "attention.output.LayerNorm.bias"], self.eps)
            f = _gelu(self._dense(x, b + "intermediate.dense"))
            f = self._dense(f, b + "output.dense")
            x = _layer_norm(f + x, p[b + "output.LayerNorm.weight"], p[b + "output.LayerNorm.bias"], self.eps)
        # Tête RoBERTa : jeton <s>, couche dense, tanh, projection.
        t = np.tanh(self._dense(x[0], "classifier.dense"))
        return self._dense(t, "classifier.out_proj")

    def probabilities(self, ids: list[int]) -> np.ndarray:
        z = self.logits(ids).astype(np.float64)
        z -= z.max()
        e = np.exp(z)
        return e / e.sum()
