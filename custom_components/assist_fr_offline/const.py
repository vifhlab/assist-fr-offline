"""Constantes de l'intégration Assist FR hors ligne."""
from __future__ import annotations

DOMAIN = "assist_fr_offline"
MANUFACTURER = "vifhlab"

CONF_MODEL = "model"
DATA_ASSISTANT = "assistant"  # identifiant de l'assistant vocal créé, ou None s'il y en avait déjà un
CONF_THRESHOLD = "threshold"
CONF_CONFIRM = "confirm_sensitive"
CONF_LOG_MISSED = "log_missed"
CONF_HAND_OVER = "hand_over"
DEFAULT_MODEL = "complet"
DEFAULT_THRESHOLD = 0.85
DEFAULT_CONFIRM = True
# Case cochée à l'installation. Sans choix enregistré (installation d'avant la 0.5.0), le journal reste éteint :
# personne n'est enregistré sans avoir vu la case.
DEFAULT_LOG_MISSED = True
UNSET_LOG_MISSED = False
DEFAULT_HAND_OVER = False
CONFIRM_DELAY = 60  # secondes pour répondre « oui » à une demande de confirmation
MAX_MISSED = 500  # phrases gardées dans le journal des phrases ratées
MAX_TOKENS = 64
RETRY_DELAY = 3600  # secondes avant un nouvel essai, après un téléchargement raté

HF_URL = "https://huggingface.co/{repo}/resolve/{revision}/{file}"

# Modèles utilisables par le moteur de calcul intégré : poids float32 au format safetensors (engine.py),
# fichier ONNX en demi-précision (engine_fp16.py) ou quantifié en int8 (engine_int8.py), lus directement.
# Chaque fichier est vérifié par son empreinte SHA-256 après téléchargement et à chaque démarrage.
# La révision est un commit précis du dépôt : une mise à jour du dépôt ne casse pas les versions déjà installées.
#
# « name » et « version » sont affichés sur la carte « Informations sur le service » ; « version » l'est aussi
# sous le menu de choix. « version » est le numéro publié sur Hugging Face (étiquette v1.0) : à changer avec
# la révision.
#
# « previous » (facultatif) : la version et les fichiers (« version », « files ») des modèles livrés par les versions
# précédentes de l'intégration, du plus récent au plus ancien. Pendant une mise à jour, un modèle de cette liste reste
# en service tant que le nouveau n'est pas téléchargé et vérifié. N'y mettre qu'un modèle essayé avec le code actuel :
# mêmes intentions, même format. Un modèle installé qui n'est pas dans la liste n'est jamais utilisé.
MODELS: dict[str, dict] = {
    "complet": {
        "name": "Complet fp32",
        "repo": "vifhlab/distilcamembert-ha-intents-fr",
        "revision": "41fa8ecdd27e20ac67970e8149e7dc572a6ddda8",
        "version": "1.0",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "model.safetensors": "0906a67059b74abda957b64e4a1cf7782bdfa3e15d990abd1fbffdcafe321a34",
        },
    },
    "complet-fp16": {
        "name": "Complet fp16",
        "repo": "vifhlab/distilcamembert-ha-intents-fr",
        "revision": "41fa8ecdd27e20ac67970e8149e7dc572a6ddda8",
        "version": "1.0",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "onnx/model_fp16.onnx": "666ead4903a1b6714c49825576b68462b220a9e1f2939f64052227b475adf4d6",
        },
    },
    "complet-int8": {
        "name": "Complet int8",
        "repo": "vifhlab/distilcamembert-ha-intents-fr-int8",
        "revision": "7a08eee7b0550f322d1a3b187c20bbe21840b11d",
        "version": "1.0",
        "files": {
            "config.json": "565d05abd57e20796d0abd2751c43f396adf756a575c25c0577b0c575d36283d",
            "tokenizer.json": "30e316d6bcd1ab9727c7d43c30c953a684151c06c576a11964c5af5852415832",
            "onnx/model_int8.onnx": "0506b6a84455fa2ff88e1807c1e9cefa296620f93d0144c27ad782376d9ce6f8",
        },
    },
    "petit": {
        "name": "Petit fp32",
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small",
        "revision": "9fbd8d1f1b9c17776421cb1451f847b1e610479f",
        "version": "1.0",
        "files": {
            "config.json": "9ff8c96021c5e399850fca60664b9619f5a96011df1348118100e273d2d9d414",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "model.safetensors": "ce54d92f1a13f06e07b85c1eb0ca7ec38771cd5493128e20a4a19dc4a5c32e30",
        },
    },
    "petit-fp16": {
        "name": "Petit fp16",
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small",
        "revision": "9fbd8d1f1b9c17776421cb1451f847b1e610479f",
        "version": "1.0",
        "files": {
            "config.json": "9ff8c96021c5e399850fca60664b9619f5a96011df1348118100e273d2d9d414",
            "tokenizer.json": "ec525301376d0e59e754490aa049d0f769cc1513508b3ab0c959eb63a63eb6bb",
            "onnx/model_fp16.onnx": "b0162b4725c32764c751db2bd53a05d4e6efa6582e7c819b8d3285765b681358",
        },
    },
    "petit-int8": {
        "name": "Petit int8",
        "repo": "vifhlab/distilcamembert-ha-intents-fr-small-int8",
        "revision": "0587d8c12e4dd2b57758e480a5377c86822ebbb3",
        "version": "1.0",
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
SERVICE_MISSED = "missed_phrases"
ATTR_CLEAR = "clear"
ATTR_TEXT = "text"
ATTR_EXECUTE = "execute"
ATTR_THRESHOLD = "threshold"
