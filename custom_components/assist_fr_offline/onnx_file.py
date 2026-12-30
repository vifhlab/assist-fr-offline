"""Lecture d'un fichier ONNX (format protobuf), sans le paquet onnx et sans copier le fichier en mémoire."""
from __future__ import annotations

from dataclasses import dataclass, field
import mmap
from pathlib import Path

import numpy as np

_FLOAT16 = 10
# Types de tenseur ONNX utiles ici : FLOAT, UINT8, INT8, INT32, INT64, FLOAT16.
_DTYPES = {1: "<f4", 2: "u1", 3: "i1", 6: "<i4", 7: "<i8", _FLOAT16: "<f2"}


def _varint(buf, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = buf[i]
        i += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, i
        shift += 7


def fields(buf, start: int, end: int):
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
    for number, wire, value in fields(buf, *span):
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


@dataclass
class Node:
    """Une opération du graphe, et le nom de ses entrées et de ses sorties."""

    op: str = ""
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)


class OnnxGraph:
    """Les opérations et les poids d'un fichier ONNX. Les poids sont des vues sur le fichier, chargées à la demande."""

    def __init__(self, path: str | Path) -> None:
        with Path(path).open("rb") as f:
            self._buf = buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        graph = next((v for n, w, v in fields(buf, 0, len(buf)) if n == 7 and w == 2), None)
        if graph is None:
            raise ValueError("fichier ONNX sans graphe")
        self.weights: dict[str, dict] = {}
        self.nodes: list[Node] = []
        for number, wire, value in fields(buf, *graph):
            if number == 5 and wire == 2:  # initializer
                name, info = _tensor(buf, value)
                self.weights[name] = info
            elif number == 1 and wire == 2:  # node
                node = Node()
                for n, _, v in fields(buf, *value):
                    if n == 1:
                        node.inputs.append(_text(buf, v))
                    elif n == 2:
                        node.outputs.append(_text(buf, v))
                    elif n == 4:
                        node.op = _text(buf, v)
                self.nodes.append(node)
        self._users: dict[str, list[Node]] = {}
        for node in self.nodes:
            for name in node.inputs:
                self._users.setdefault(name, []).append(node)

    def after(self, node: Node) -> Node:
        """L'opération qui utilise le résultat de celle-ci."""
        return self._users[node.outputs[0]][0]

    def weight_of(self, node: Node) -> str | None:
        """Le nom du premier poids que l'opération utilise."""
        return next((name for name in node.inputs if name in self.weights), None)

    def array(self, name: str) -> np.ndarray:
        """Un poids, tel qu'il est rangé dans le fichier."""
        info = self.weights[name]
        if info["external"] or info["dtype"] not in _DTYPES:
            raise ValueError("tenseur ONNX d'un type inattendu")
        dtype = np.dtype(_DTYPES[info["dtype"]])
        if (span := info["raw"] or info["floats"]) is not None:
            data = np.frombuffer(self._buf, dtype=dtype, count=(span[1] - span[0]) // dtype.itemsize, offset=span[0])
        elif info["dtype"] == _FLOAT16:  # sans données brutes, la demi-précision est rangée bit à bit dans des entiers
            data = np.array(info["ints"] or [], dtype=np.uint16).view(np.float16)
        else:
            data = np.array(info["ints"] or [], dtype=np.int64).astype(dtype)
        return data.reshape(info["dims"])

    def float32(self, name: str) -> np.ndarray:
        """Un petit poids, copié en float32."""
        return np.array(self.array(name), dtype=np.float32)


def layer_role(bias: str) -> str:
    """Le nom d'une couche dense, d'après celui de son biais : « encoder.layer.0.output.dense »."""
    if not bias.endswith(".bias"):
        raise ValueError("graphe ONNX inattendu")
    return bias.removesuffix(".bias").replace("roberta.", "")
