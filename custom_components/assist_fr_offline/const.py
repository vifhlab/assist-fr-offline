"""Constantes de l'intégration Assist FR hors ligne."""
from __future__ import annotations

DOMAIN = "assist_fr_offline"

CONF_MODEL = "model"
CONF_THRESHOLD = "threshold"
DEFAULT_MODEL = "complet"
DEFAULT_THRESHOLD = 0.85
MAX_TOKENS = 64

HF_URL = "https://huggingface.co/{repo}/resolve/{revision}/{file}"

# Modèles utilisables par le moteur de calcul intégré : poids float32 au format safetensors (engine.py),
# fichier ONNX en demi-précision (engine_fp16.py) ou quantifié en int8 (engine_int8.py), lus directement.
# Chaque fichier est vérifié par son empreinte SHA-256 après téléchargement et à chaque démarrage.
# La révision est un commit précis du dépôt : une mise à jour du dépôt ne casse pas les versions déjà installées.
MODELS: dict[str, dict] = {
    "complet": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr",
        "revision": "c04bbc4f68f55d5bb8b4352b4bc88dabd6d919ee",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "model.safetensors": "0906a67059b74abda957b64e4a1cf7782bdfa3e15d990abd1fbffdcafe321a34",
        },
    },
    "petit": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small",
        "revision": "bcafac614ff2580a51d7a2c421be505928fda222",
        "files": {
            "config.json": "9ff8c96021c5e399850fca60664b9619f5a96011df1348118100e273d2d9d414",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "model.safetensors": "ce54d92f1a13f06e07b85c1eb0ca7ec38771cd5493128e20a4a19dc4a5c32e30",
        },
    },
    "complet-fp16": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr",
        "revision": "c04bbc4f68f55d5bb8b4352b4bc88dabd6d919ee",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "onnx/model_fp16.onnx": "666ead4903a1b6714c49825576b68462b220a9e1f2939f64052227b475adf4d6",
        },
    },
    "petit-fp16": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small",
        "revision": "bcafac614ff2580a51d7a2c421be505928fda222",
        "files": {
            "config.json": "9ff8c96021c5e399850fca60664b9619f5a96011df1348118100e273d2d9d414",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "onnx/model_fp16.onnx": "b0162b4725c32764c751db2bd53a05d4e6efa6582e7c819b8d3285765b681358",
        },
    },
    "complet-int8": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr-int8",
        "revision": "8b819eaa8b429da31262f191ed4c2c74171818a9",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "30e316d6bcd1ab9727c7d43c30c953a684151c06c576a11964c5af5852415832",
            "onnx/model_int8.onnx": "0506b6a84455fa2ff88e1807c1e9cefa296620f93d0144c27ad782376d9ce6f8",
        },
    },
    "petit-int8": {
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small-int8",
        "revision": "5079b4b132cb456529b3636f85f063378973378a",
        "files": {
            "config.json": "9ff8c96021c5e399850fca60664b9619f5a96011df1348118100e273d2d9d414",
            "tokenizer.json": "30e316d6bcd1ab9727c7d43c30c953a684151c06c576a11964c5af5852415832",
            "onnx/model_int8.onnx": "c1cc4dc853735607534adad4584e114bd9534ef51b8df693c330cf7ebfb2a38d",
        },
    },
}

# Domaines pilotables ou lisibles par le résolveur (le reste sert aux lectures : capteurs, météo, listes…).
DOMAINS = {
    "light", "switch", "cover", "climate", "media_player", "vacuum", "fan", "binary_sensor", "valve", "lawn_mower",
    "button", "input_button", "select", "input_select", "number", "input_number", "input_boolean", "automation",
    "lock", "camera", "siren",
}

SERVICE_PROCESS = "process"
ATTR_TEXT = "text"
ATTR_EXECUTE = "execute"
ATTR_THRESHOLD = "threshold"
