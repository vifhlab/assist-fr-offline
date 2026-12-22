# Sécurité

## Versions suivies

Seule la dernière version publiée reçoit des corrections.

## Signaler une faille

Merci de **ne pas ouvrir de ticket public**. Utiliser le signalement privé de GitHub : onglet **Security** du dépôt, bouton **Report a vulnerability** ([lien direct](https://github.com/vifhlab/assist-fr-offline/security/advisories/new)). Le signalement n'est visible que par les mainteneurs.

Indiquer la version de l'intégration, celle de Home Assistant, et de quoi reproduire le problème. Le projet est fait sur du temps libre : la réponse peut prendre quelques jours.

## Ce qui relève d'une faille

- Une action exécutée alors que les garde-fous auraient dû l'empêcher : confiance sous le seuil, action sensible (alarme, serrure, portail, garage) sans verbe explicite ou sous 0,95, entité non exposée à Assist.
- Une action sensible exécutée par l'agent de conversation sans confirmation, alors que l'option est activée.
- Le journal des phrases ratées lu ou effacé par un compte qui n'est pas administrateur de Home Assistant.
- Un fichier de modèle accepté alors que son empreinte SHA-256 ne correspond pas, ou un fichier écrit hors du dossier prévu pendant le téléchargement.
- Une phrase ou une donnée de la maison qui sortirait de la machine.

## Ce qui n'en est pas une

Le classifieur se trompe parfois, y compris avec assurance : c'est une limite connue, décrite dans le README et dans la fiche du modèle. Une phrase mal comprise se signale par un ticket ordinaire (modèle « Phrase mal comprise »), sauf si elle fait passer une action sensible à travers les garde-fous ci-dessus.
