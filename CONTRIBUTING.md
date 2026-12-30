# Contribuer

Merci de l'intérêt porté au projet. Il est fait sur du temps libre : les réponses peuvent prendre quelques jours. Les échanges suivent le [code de conduite](CODE_OF_CONDUCT.md).

## Signaler un problème

Les tickets se créent depuis l'onglet [Issues](https://github.com/vifhlab/zelie/issues), avec le modèle qui convient :

- **Phrase mal comprise** : la phrase, ce qui était attendu, et le plan rendu par l'action `assist_fr_offline.process` ;
- **Bogue** : installation, démarrage, téléchargement du modèle, plantage ;
- **Idée ou demande** : intention manquante, type d'appareil non géré.

Une faille de sécurité ne se signale pas par un ticket public : voir [SECURITY.md](SECURITY.md).

**Vie privée.** Les tickets sont publics. Remplacer les prénoms, les adresses et les noms d'appareils trop particuliers par des noms neutres, et relire les journaux avant de les coller. Ne pas joindre le journal des phrases ratées en entier : copier seulement la phrase concernée.

## Ce qui se décide où

- Ce dépôt contient l'intégration : la résolution des appareils, les réponses, les garde-fous, le calcul du modèle.
- Le modèle lui-même (intentions, données d'entraînement, scores) vit sur Hugging Face : [modèle](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr) et [données et scripts](https://huggingface.co/datasets/vifhlab/ha-intents-fr). Une phrase mal comprise signalée ici peut donc demander un nouvel entraînement, qui ne suit pas le rythme des versions de l'intégration.

## Proposer une modification

1. Pour un changement qui dépasse une petite correction, ouvrir d'abord un ticket pour en parler.
2. Partir de la branche `main`, dans une branche à part.
3. Installer l'environnement de test (Python 3.14) :

   ```bash
   pip install -r requirements_test.txt -c https://raw.githubusercontent.com/home-assistant/core/2026.12.3/homeassistant/package_constraints.txt
   ```

   Le fichier de contraintes doit être celui de la version de Home Assistant que `pytest-homeassistant` installe (le numéro est le même).
4. Vérifier avant d'envoyer :

   ```bash
   ruff check .
   pytest -q --cov
   ```

   Les tests doivent exécuter au moins 95 % du code, sinon la commande échoue.

5. Ajouter un test pour ce qui change, et mettre à jour le README et [CHANGELOG.md](CHANGELOG.md) si le comportement change.

Quelques règles :

- Le code, les commentaires et la documentation sont en français ; les noms dans le code sont en anglais.
- Aucune donnée personnelle dans le code, les tests ou les exemples : pas de vrai nom d'appareil, de pièce inhabituelle, de personne ou de lieu.
- Les garde-fous de sécurité (seuils, verbe explicite et confirmation pour les actions sensibles, entités exposées seulement) ne s'assouplissent pas sans discussion préalable dans un ticket.
- Les fichiers `engine.py`, `engine_fp16.py`, `engine_int8.py` et `onnx_file.py` ont été comparés phrase par phrase aux modèles ONNX de référence. Un changement dans le calcul doit redonner les mêmes réponses ; le dire dans la proposition.
- Pour livrer un nouveau modèle, changer `version`, `revision` et `files` dans `const.py` pour les six modèles, et mettre les anciens en tête de `previous` si l'ancienne version marche encore avec le code (mêmes intentions, même format) : elle reste ainsi en service pendant le téléchargement, et proposée dans les options. Ne jamais supprimer ni recréer un dépôt Hugging Face : les versions déjà publiées y prennent leur modèle.
- Pour publier une version, passer par la tâche « Préparer une version » : elle crée un brouillon avec `assist_fr_offline.zip`, que le Marketplace et HACS installent. Une version publiée sans ce fichier ne s'installerait pas, et ne pourrait plus être corrigée. Écrire avant les notes dans `.github/notes_de_version.md`.
- Le dossier `core/` ne dépend pas de Home Assistant et doit le rester.

Les contributions sont publiées sous la licence du projet (MIT).
