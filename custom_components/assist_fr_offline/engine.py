"""Moteur de calcul intégré : DistilCamemBERT (architecture RoBERTa) en numpy pur.

ONNX Runtime n'existe pas pour Home Assistant OS ; ce module refait donc le calcul du modèle
à partir du fichier model.safetensors (poids PyTorch en float32), avec numpy pour seule dépendance
de calcul. Les réponses sont les mêmes que celles de PyTorch ou d'ONNX Runtime en float32,
à l'arrondi près.

Les versions int8 du modèle sont calculées par engine_int8.py, les versions fp16 par engine_fp16.py ;
NumpyClassifier choisit le moteur d'après les fichiers présents dans le dossier du modèle.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import threading

import numpy as np

try:  # limite le nombre de fils de calcul : au-delà de quatre, les petites matrices n'y gagnent rien
    from threadpoolctl import ThreadpoolController
except ImportError:  # pragma: no cover - paquet facultatif
    ThreadpoolController = None

MAX_THREADS = 4
_DTYPES = {"F32": np.float32, "F16": np.float16, "I64": np.int64}


def read_safetensors(path: str | Path) -> dict[str, np.ndarray]:
    """Ouvre un fichier safetensors sans le copier en mémoire (np.memmap)."""
    path = Path(path)
    with path.open("rb") as f:
        (size,) = struct.unpack("<Q", f.read(8))
        if size > 100_000_000:
            raise ValueError("en-tête safetensors invalide")
        header = json.loads(f.read(size))
    raw = np.memmap(path, dtype=np.uint8, mode="r", offset=8 + size)
    weights = {}
    for name, info in header.items():
        if name == "__metadata__":
            continue
        a, b = info["data_offsets"]
        weights[name] = raw[a:b].view(_DTYPES[info["dtype"]]).reshape(info["shape"])
    return weights


def _erf(x: np.ndarray) -> np.ndarray:
    # Formule 7.1.26 d'Abramowitz et Stegun (erreur maximale 1,5e-7), en float32.
    f = np.float32
    a = np.abs(x)
    t = f(1.0) / (f(1.0) + f(0.3275911) * a)
    poly = t * (f(0.254829592) + t * (f(-0.284496736) + t * (f(1.421413741) + t * (f(-1.453152027) + t * f(1.061405429)))))
    return np.sign(x) * (f(1.0) - poly * np.exp(-a * a))


def _gelu(x: np.ndarray) -> np.ndarray:
    # GELU exact : x * 0,5 * (1 + erf(x / racine(2))).
    return np.float32(0.5) * x * (np.float32(1.0) + _erf(x * np.float32(0.7071067811865476)))


class NumpyModel:
    """Le réseau seul : identifiants de jetons en entrée, scores par intention en sortie.

    Le déroulé du calcul est le même pour les trois moteurs. Fp16Model et Int8Model ne changent que la lecture des poids
    et le produit par une matrice.
    """

    max_threads = MAX_THREADS
    p: dict[str, np.ndarray]  # les poids, sans le préfixe « roberta. »

    def __init__(self, model_dir: str | Path) -> None:
        model_dir = Path(model_dir)
        self.config = c = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        self.layers = int(c["num_hidden_layers"])
        self.heads = int(c["num_attention_heads"])
        self.eps = np.float32(c.get("layer_norm_eps", 1e-5))
        self.pad = int(c.get("pad_token_id", 1))
        self.labels = [c["id2label"][str(i)] for i in range(len(c["id2label"]))]
        self._load(model_dir)
        if len({k.split(".")[2] for k in self.p if k.startswith("encoder.layer.")}) != self.layers:
            raise ValueError("les poids et config.json ne décrivent pas le même modèle")

    # --- Ce qui dépend du format des poids ---

    def _load(self, model_dir: Path) -> None:
        """Lit les poids. Les matrices des couches sont rangées dans le sens du produit x @ W."""
        self.p = {}
        for name, v in read_safetensors(model_dir / "model.safetensors").items():
            # Transposées par une vue, sans copie : les poids restent dans le fichier, que le système relit à la demande.
            layer = name.endswith(".weight") and v.ndim == 2 and "embeddings" not in name
            self.p[name.removeprefix("roberta.")] = v.T if layer else v

    def _prepare(self, x: np.ndarray):
        """L'entrée d'une couche dense, dans la forme attendue par _product."""
        return x

    def _product(self, x, role: str) -> np.ndarray:
        """x @ W + b, pour une entrée déjà préparée."""
        return x @ self.p[role + ".weight"] + self.p[role + ".bias"]

    def _rows(self, name: str, index: np.ndarray) -> np.ndarray:
        """Lignes d'une table de plongements, en float32."""
        return np.asarray(self.p[f"embeddings.{name}.weight"][index])

    def _embed(self, ids: np.ndarray, positions: np.ndarray) -> np.ndarray:
        return self._rows("word_embeddings", ids) + self._rows("position_embeddings", positions) + self._rows("token_type_embeddings", np.zeros_like(ids))

    def _similarity(self, q: np.ndarray, k: np.ndarray) -> np.ndarray:
        return (q @ k) * np.float32(1.0 / np.sqrt(q.shape[-1]))

    _gelu = staticmethod(_gelu)

    # --- Calcul ---

    def _dense(self, x: np.ndarray, role: str) -> np.ndarray:
        return self._product(self._prepare(x), role)

    def _norm(self, x: np.ndarray, role: str) -> np.ndarray:
        m = x.mean(axis=-1, keepdims=True)
        v = ((x - m) ** 2).mean(axis=-1, keepdims=True)
        return (x - m) / np.sqrt(v + self.eps) * self.p[role + ".weight"] + self.p[role + ".bias"]

    def _attention(self, x: np.ndarray, layer: str) -> np.ndarray:
        n, d = x.shape
        shape = (n, self.heads, d // self.heads)
        ready = self._prepare(x)  # une seule fois pour les trois projections
        q = self._product(ready, layer + "attention.self.query").reshape(shape).transpose(1, 0, 2)
        k = self._product(ready, layer + "attention.self.key").reshape(shape).transpose(1, 2, 0)
        v = self._product(ready, layer + "attention.self.value").reshape(shape).transpose(1, 0, 2)
        s = self._similarity(q, k)
        s = s - s.max(axis=-1, keepdims=True)
        np.exp(s, out=s)
        s /= s.sum(axis=-1, keepdims=True)
        return self._dense((s @ v).transpose(1, 0, 2).reshape(n, d), layer + "attention.output.dense")

    def logits(self, ids: list[int]) -> np.ndarray:
        """Scores bruts pour une phrase déjà découpée en identifiants."""
        ids_a = np.asarray(ids, dtype=np.int64)
        # Positions à la façon RoBERTa : pad + 1, pad + 2, ... (aucun remplissage ici).
        x = self._norm(self._embed(ids_a, np.arange(self.pad + 1, self.pad + 1 + len(ids_a))), "embeddings.LayerNorm")
        for i in range(self.layers):
            layer = f"encoder.layer.{i}."
            x = self._norm(self._attention(x, layer) + x, layer + "attention.output.LayerNorm")
            f = self._dense(self._gelu(self._dense(x, layer + "intermediate.dense")), layer + "output.dense")
            x = self._norm(f + x, layer + "output.LayerNorm")
        # Tête RoBERTa : jeton <s>, couche dense, tanh, projection.
        return self._dense(np.tanh(self._dense(x[0], "classifier.dense")), "classifier.out_proj")

    def probabilities(self, ids: list[int]) -> np.ndarray:
        z = self.logits(ids).astype(np.float64)
        e = np.exp(z - z.max())
        return e / e.sum()


class NumpyClassifier:
    """Découpage du texte + réseau : rend les trois intentions les plus probables."""

    # Un calcul à la fois : les moteurs int8 et fp16 réutilisent un tampon, et la limite de fils vaut pour tout le
    # processus. Verrou commun à tous les modèles : deux peuvent être en service un court instant, lors d'un changement.
    _lock = threading.Lock()

    def __init__(self, model_dir: str | Path, max_tokens: int = 64, weights: str | None = None) -> None:
        from tokenizers import Tokenizer  # import tardif : paquet installé par Home Assistant

        tokenizer = Tokenizer.from_file(str(Path(model_dir) / "tokenizer.json"))
        # Le fichier peut porter sa propre troncature (48 jetons dans le dépôt du modèle) : on la retire, pour que
        # la seule limite soit max_tokens, comme dans les scripts d'évaluation du modèle.
        if hasattr(tokenizer, "no_truncation"):  # tokenizers 0.x
            tokenizer.no_truncation()
        else:  # tokenizers 1.x
            tokenizer.truncation = None
        # tokenizers 1.x : il faut compiler le tokenizer avant d'encoder ; 0.x : encode() direct.
        self.tokenizer = tokenizer.compile() if hasattr(tokenizer, "compile") else tokenizer
        # Le moteur est choisi d'après le fichier de poids : celui qu'on nomme, sinon celui qui est dans le dossier.
        from .engine_fp16 import ONNX_FILE as FP16_FILE, Fp16Model
        from .engine_int8 import ONNX_FILE as INT8_FILE, Int8Model

        engines = {"model.safetensors": NumpyModel, FP16_FILE: Fp16Model, INT8_FILE: Int8Model}
        if weights is None:
            weights = next((name for name in engines if (Path(model_dir) / name).is_file()), "model.safetensors")
        self.model = engines[weights](model_dir)
        self.max_tokens = max_tokens
        self._threads = ThreadpoolController() if ThreadpoolController else None

    @property
    def labels(self) -> list[str]:
        return self.model.labels

    def classify(self, text: str) -> list[tuple[str, float]]:
        ids = [int(i) for i in self.tokenizer.encode(text).ids][: self.max_tokens]
        with self._lock:
            if self._threads is not None:
                with self._threads.limit(limits=self.model.max_threads):
                    p = self.model.probabilities(ids)
            else:
                p = self.model.probabilities(ids)
        order = np.argsort(-p)[:3]
        return [(self.model.labels[int(i)], float(p[i])) for i in order]
