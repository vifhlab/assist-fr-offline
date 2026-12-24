<!-- 0.5.6 -->
L'assistant dit ce qu'il fait, et comprend mieux les demandes sans nom d'appareil.

- **Réponses** : après une commande, l'assistant dit ce qu'il fait, avec la valeur : « J'allume la lampe du salon. », « Je règle le thermostat sur 20,5 °C. », au lieu de « C'est fait : Lampe du salon. ». Pareil avant une action sensible : « J'ouvre le portail : tu confirmes ? ».
- **Deux nombres** : « passe le thermostat de la chambre 1 à 21 » règle sur 21 °C, et non plus sur 1 °C.
- **En bas, en haut** : « ferme les volets du bas », « éteins tout en haut » suivent les étages de Home Assistant. Sans étages renseignés, l'intégration demande au lieu d'agir partout.
- **Appareil unique** : « tonds la pelouse », « chanson suivante », « mets pause », « mets le volume à 30 % », « monte la température » trouvent l'appareil s'il n'y en a qu'un.
- **Température et chauffage** : dans une pièce sans thermostat, ces demandes n'agissent plus sur les lampes, les volets ou la porte du garage.
- **Lumière d'une pièce** : une enceinte qui porte le nom de la pièce ne gêne plus.
- **Fermée à clé** : la réponse vient de la serrure, jamais du capteur d'ouverture.
- **Présence** : une personne inconnue est annoncée comme telle, au lieu de donner la présence des autres.

Le modèle n'est pas à retélécharger.

[Détail des changements](https://github.com/vifhlab/assist-fr-offline/blob/main/CHANGELOG.md)

Joyeux Noël à toutes les maisons, connectées ou non ! 🎄
