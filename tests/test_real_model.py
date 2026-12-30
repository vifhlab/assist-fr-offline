"""Un vrai modèle publié, calculé pour de bon et comparé à ONNX Runtime sur le même fichier.

Les autres tests remplacent le modèle ou en prennent un minuscule. Celui-ci demande le dossier d'un modèle int8
(config.json, tokenizer.json, onnx/model_int8.onnx) dans ASSIST_FR_INT8 et le paquet onnxruntime : il est lancé par la
tâche « Tests » avant chaque publication.
"""
import os
from pathlib import Path

import numpy as np
import pytest

from custom_components.assist_fr_offline.engine import NumpyClassifier
from custom_components.assist_fr_offline.engine_int8 import ONNX_FILE

MODEL = os.environ.get("ASSIST_FR_INT8")
PHRASES = {
    "allume la lampe du salon": "turn_on", "éteins toutes les lumières": "turn_off", "ouvre les volets de la cuisine": "open",
    "ferme le store du bureau": "close", "arrête le volet": "stop", "mets le salon à 40 %": "set_brightness",
    "monte le son de la télé": "increase", "baisse un peu la lumière": "decrease", "règle le chauffage à 20 degrés": "set_temperature",
    "mets la clim en mode froid": "set_mode", "quelle température dans la chambre ?": "query_temperature",
    "quel est le taux d'humidité du salon ?": "query_humidity", "la lampe du bureau est allumée ?": "query_state",
    "quelles lumières sont allumées ?": "list_on", "tout est fermé ?": "list_off", "la porte d'entrée est ouverte ?": "query_security",
    "quel temps fera-t-il demain ?": "query_weather", "quelle heure est-il ?": "time", "lance l'aspirateur": "vacuum_start",
    "renvoie l'aspirateur à sa base": "vacuum_dock", "mets la musique en pause": "media_pause", "chanson suivante": "media_next",
    "ajoute du lait à la liste de courses": "todo_add", "qu'est-ce qu'il y a sur la liste de courses ?": "todo_list",
    "active l'alarme": "alarm_arm", "désarme l'alarme": "alarm_disarm", "verrouille la porte d'entrée": "lock",
    "déverrouille la porte d'entrée": "unlock", "mets la lampe en bleu": "set_color", "lance la scène cinéma": "activate",
    "qui est à la maison ?": "query_presence", "quels sont mes rendez-vous demain ?": "calendar_query",
    "fais-moi un résumé de la maison": "summary", "aide": "help", "raconte-moi une blague": "unknown",
}


@pytest.mark.skipif(not MODEL, reason="ASSIST_FR_INT8 non défini (dossier d'un modèle int8)")
def test_published_model_matches_onnxruntime() -> None:
    session = pytest.importorskip("onnxruntime").InferenceSession(Path(MODEL) / ONNX_FILE)
    classifier = NumpyClassifier(MODEL)
    for phrase, intent in PHRASES.items():
        assert classifier.classify(phrase)[0][0] == intent, phrase
        ids = list(classifier.tokenizer.encode(phrase).ids)
        expected = session.run(None, {"input_ids": np.array([ids], np.int64), "attention_mask": np.ones((1, len(ids)), np.int64)})[0][0]
        # ONNX Runtime arrondit parfois autrement une entrée à mi-chemin de deux entiers : quelques centièmes au plus
        assert np.abs(classifier.model.logits(ids) - expected).max() < 0.2, phrase
