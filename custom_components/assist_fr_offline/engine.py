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


def _layer_norm(x: np.ndarray, g: np.ndarray, b: np.ndarray, eps: float) -> np.ndarray:
    m = x.mean(axis=-1, keepdims=True)
    v = ((x - m) ** 2).mean(axis=-1, keepdims=True)
    return (x - m) / np.sqrt(v + np.float32(eps)) * g + b


class NumpyModel:
    """Le réseau seul : identifiants de jetons en entrée, scores par intention en sortie."""

    def __init__(self, model_dir: str | Path) -> None:
        model_dir = Path(model_dir)
        self.config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        c = self.config
        self.layers = int(c["num_hidden_layers"])
        self.heads = int(c["num_attention_heads"])
        self.eps = float(c.get("layer_norm_eps", 1e-5))
        self.pad = int(c.get("pad_token_id", 1))
        self.labels = [c["id2label"][str(i)] for i in range(len(c["id2label"]))]
        self._load(model_dir)

    def _load(self, model_dir: Path) -> None:
        """Lit les poids : self.p (tous les tenseurs), self.prefix, self.w (matrices des couches, prêtes pour x @ W)."""
        p = read_safetensors(model_dir / "model.safetensors")
        self.p = p
        self.prefix = "roberta." if any(k.startswith("roberta.") for k in p) else ""
        # Transposées par une vue, sans copie : les poids restent dans le fichier, que le système relit à la demande.
        self.w = {
            name: v.T
            for name, v in p.items()
            if name.endswith(".weight") and v.ndim == 2 and "embeddings" not in name
        }

    def _weight(self, name: str) -> np.ndarray:
        """Matrice d'une couche dense, en float32, prête pour x @ W."""
        return self.w[name]

    def _rows(self, name: str, index) -> np.ndarray:
        """Lignes d'une table de plongements, en float32."""
        return np.asarray(self.p[name][index])

    def logits(self, ids: list[int]) -> np.ndarray:
        """Scores bruts pour une phrase déjà découpée en identifiants."""
        p, pre, w = self.p, self.prefix, self._weight
        ids_a = np.asarray(ids, dtype=np.int64)
        n = len(ids_a)
        # Positions à la façon RoBERTa : pad + 1, pad + 2, ... (aucun remplissage ici).
        pos = np.arange(self.pad + 1, self.pad + 1 + n)
        e = pre + "embeddings."
        x = (
            self._rows(e + "word_embeddings.weight", ids_a)
            + self._rows(e + "position_embeddings.weight", pos)
            + self._rows(e + "token_type_embeddings.weight", 0)
        )
        x = _layer_norm(x, p[e + "LayerNorm.weight"], p[e + "LayerNorm.bias"], self.eps)
        d = x.shape[-1]
        h = self.heads
        dh = d // h
        scale = np.float32(1.0 / np.sqrt(dh))
        for i in range(self.layers):
            b = f"{pre}encoder.layer.{i}."
            q = x @ w(b + "attention.self.query.weight") + p[b + "attention.self.query.bias"]
            k = x @ w(b + "attention.self.key.weight") + p[b + "attention.self.key.bias"]
            v = x @ w(b + "attention.self.value.weight") + p[b + "attention.self.value.bias"]
            q = q.reshape(n, h, dh).transpose(1, 0, 2)
            k = k.reshape(n, h, dh).transpose(1, 2, 0)
            v = v.reshape(n, h, dh).transpose(1, 0, 2)
            s = (q @ k) * scale
            s = s - s.max(axis=-1, keepdims=True)
            np.exp(s, out=s)
            s /= s.sum(axis=-1, keepdims=True)
            a = (s @ v).transpose(1, 0, 2).reshape(n, d)
            a = a @ w(b + "attention.output.dense.weight") + p[b + "attention.output.dense.bias"]
            x = _layer_norm(a + x, p[b + "attention.output.LayerNorm.weight"], p[b + "attention.output.LayerNorm.bias"], self.eps)
            f = _gelu(x @ w(b + "intermediate.dense.weight") + p[b + "intermediate.dense.bias"])
            f = f @ w(b + "output.dense.weight") + p[b + "output.dense.bias"]
            x = _layer_norm(f + x, p[b + "output.LayerNorm.weight"], p[b + "output.LayerNorm.bias"], self.eps)
        # Tête RoBERTa : jeton <s>, couche dense, tanh, projection.
        t = np.tanh(x[0] @ w("classifier.dense.weight") + p["classifier.dense.bias"])
        return t @ w("classifier.out_proj.weight") + p["classifier.out_proj.bias"]

    def probabilities(self, ids: list[int]) -> np.ndarray:
        z = self.logits(ids).astype(np.float64)
        z -= z.max()
        e = np.exp(z)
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
                with self._threads.limit(limits=getattr(self.model, "max_threads", MAX_THREADS)):
                    p = self.model.probabilities(ids)
            else:
                p = self.model.probabilities(ids)
        order = np.argsort(-p)[:3]
        return [(self.model.labels[int(i)], float(p[i])) for i in order]
