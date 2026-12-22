# Journal des modifications

Les changements notables de chaque version. Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et les numéros suivent le [versionnage sémantique](https://semver.org/lang/fr/). Tant que la version commence par 0, un changement de comportement peut arriver dans une version mineure ; il est alors signalé en tête de la version.

## [Non publié]

## [0.5.0-beta.6] - 2026-12-22

### Corrigé

- Un thermomètre ou un hygromètre demandé qui ne répond pas est annoncé comme indisponible. Avant, l'agent ne trouvait rien à lire, ou l'oubliait quand la question portait sur plusieurs pièces.
- Une porte, une alarme ou une présence sans état donne « indisponible » ou « état inconnu », au lieu du mot anglais de Home Assistant.

## [0.5.0-beta.5] - 2026-12-22

### Modifié

- Les diagnostics indiquent si la confirmation et le journal sont activés, et combien de phrases le journal contient, jamais les phrases.

## [0.5.0-beta.4] - 2026-12-22

### Corrigé

- Une alarme appelée par son nom entier est reconnue même sans le mot « alarme » : « active vigie jardin ».

## [0.5.0-beta.3] - 2026-12-22

### Ajouté

- Lien pour télécharger le journal des phrases ratées, en haut des options de l'intégration. Le fichier est séparé des diagnostics, pour ne pas joindre ces phrases à un ticket public sans y penser.

### Modifié

- Le choix entre plusieurs alarmes ne se fonde plus que sur les noms donnés dans Home Assistant, sans liste de mots.

## [0.5.0-beta.2] - 2026-12-22

### Corrigé

- Avec plusieurs alarmes, il était impossible de donner le code : « désarme l'alarme du jardin 1234 » redemandait toujours laquelle.
- « ouvre le portail », sans portail exposé, dit qu'il est introuvable. Avant, un volet pouvait être proposé, ou même ouvert s'il était seul.
- Quand une question propose plus de cinq appareils, elle dit combien il en reste (« ou 2 autres »).

## [0.5.0-beta.1] - 2026-12-22

### Changement de comportement

- L'agent de conversation demande confirmation avant une action sensible : alarme, déverrouillage, ouverture d'un portail ou d'un garage, arrêt d'une caméra, sirène. Une automatisation qui appelle l'agent en une seule fois doit désactiver cette option. L'action `assist_fr_offline.process` n'est pas concernée.
- Un mot qui désigne un appareil ou un lieu introuvable donne une question au lieu d'une action, dans l'agent comme dans l'action `process`. Avant, « allume la lampe du bureau » allumait la seule lampe exposée, même ailleurs, et « allume toutes les lampes du bureau » les allumait toutes si aucune pièce « bureau » n'existait.

### Ajouté

- Réglage « Demander confirmation avant une action sensible », coché, à l'installation et dans les options.
- Journal local des phrases ratées : la case est cochée à l'installation et peut être décochée. Il reste éteint sur une installation existante, tant qu'on ne l'active pas dans les options.
- Action `assist_fr_offline.missed_phrases`, pour lire et effacer ce journal local.
- Dans la réponse de `process` : `unknown`, `suggestion` et `confirm_question`.

## [0.4.4] - 2026-12-22

Essayée d'abord sous le numéro 0.4.4-beta.1, au contenu identique.

### Ajouté

- La carte « Informations sur le service » montre le modèle qui répond en ce moment et sa version, par exemple « Modèle actif : Complet fp32 (version 1.0) », ainsi que l'auteur et la version de l'intégration.
- La version des modèles est indiquée sous le menu de choix, à l'installation et dans les options.
- Diagnostics téléchargeables depuis la page de l'intégration, à joindre à un ticket : versions, modèle choisi, modèle qui répond, seuil et dernière erreur de chargement, sans phrase ni nom d'appareil.

## [0.4.3] - 2026-12-22

### Ajouté

- Changement de modèle sans coupure : quand une mise à jour apporte un nouveau modèle, le précédent reste en service jusqu'à ce que le nouveau soit téléchargé et vérifié. Si le téléchargement échoue, il continue de répondre et un avertissement s'affiche dans Home Assistant. Un téléchargement interrompu reprend aux fichiers manquants.
- Nouvel essai automatique toutes les heures quand le téléchargement du modèle échoue à cause de la connexion ou du serveur, y compris à la première installation.
- Changement de version dans les options (de Complet à Petit, par exemple) sans coupure : l'ancienne version répond jusqu'à ce que la nouvelle soit prête.

### Modifié

- Une seule version du modèle est gardée sur le disque : les autres sont effacées dès que celle choisie est en service, y compris celles laissées par les versions précédentes de l'intégration. Revenir à une version effacée demande de la retélécharger.
- Changer le seuil de confiance ne recharge plus le modèle.
- Choix du modèle : noms plus courts (Complet ou Petit, en fp32, fp16 ou int8), versions rangées dans le même ordre que dans le README, mémoire ajoutée à Home Assistant affichée à la place de la taille du téléchargement. Le modèle déjà choisi ne change pas.

## [0.4.2] - 2026-12-22

Première version publiée depuis l'ouverture du dépôt au public, après la validation HACS. Le fonctionnement est identique à celui de la 0.4.1.

## [0.4.1] - 2026-12-22

### Corrigé

- Téléchargement du modèle : les dépôts Hugging Face ont été recréés, les révisions épinglées pointent maintenant vers les nouveaux commits. Les fichiers et leurs empreintes SHA-256 ne changent pas. Avec la version 0.4.0, le téléchargement échoue (le modèle déjà téléchargé continue de marcher).

## [0.4.0] - 2026-12-21

Première version sous forme d'intégration. Essayée sur Home Assistant OS avec Home Assistant 2026.12.3 (amd64) et le modèle complet allégé en int8.

### Ajouté

- Agent de conversation « Assist FR hors ligne » pour Assist, en français, sans Internet.
- Action `assist_fr_offline.process`, qui rend le plan calculé pour une phrase et peut l'exécuter.
- Six versions du modèle au choix (complet ou petit, en précision complète, en demi-précision fp16 ou allégé en int8), calculées en numpy à partir des fichiers publiés sur Hugging Face, sans ONNX Runtime.
- Téléchargement du modèle au premier démarrage, avec révision épinglée et vérification de l'empreinte SHA-256 de chaque fichier ; copie manuelle possible sans Internet.
- Garde-fous : seuil de confiance, confiance d'au moins 0,95 et verbe explicite pour les actions sensibles, entités exposées à Assist seulement.

[Non publié]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.6...HEAD
[0.5.0-beta.6]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.5...0.5.0-beta.6
[0.5.0-beta.5]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.4...0.5.0-beta.5
[0.5.0-beta.4]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.3...0.5.0-beta.4
[0.5.0-beta.3]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.2...0.5.0-beta.3
[0.5.0-beta.2]: https://github.com/vifhlab/assist-fr-offline/compare/0.5.0-beta.1...0.5.0-beta.2
[0.5.0-beta.1]: https://github.com/vifhlab/assist-fr-offline/compare/0.4.4...0.5.0-beta.1
[0.4.4]: https://github.com/vifhlab/assist-fr-offline/compare/0.4.3...0.4.4
[0.4.3]: https://github.com/vifhlab/assist-fr-offline/compare/0.4.2...0.4.3
[0.4.2]: https://github.com/vifhlab/assist-fr-offline/compare/0.4.1...0.4.2
[0.4.1]: https://github.com/vifhlab/assist-fr-offline/compare/0.4.0...0.4.1
[0.4.0]: https://github.com/vifhlab/assist-fr-offline/releases/tag/0.4.0
