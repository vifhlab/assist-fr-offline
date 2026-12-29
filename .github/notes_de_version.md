<!-- 0.6.3-beta.1 -->
Version bêta : des réponses plus fiables et moins de mémoire, après une relecture complète du code.

- **Ouvertures** : une fenêtre ouverte qui n'est rangée dans aucune pièce n'est plus oubliée.
- **Appareils indisponibles** : ils sont annoncés, au lieu d'un « J'allume… » sans effet.
- **Erreurs** : un appareil en panne n'empêche plus de commander les autres.
- **Énumérations** : ce qui n'est pas cité est compté.
- **Noms et réglages** : « règle la lampe du plafond » ne la met plus à 100 %, « allume les lampes » les allume toutes, et les vitesses d'un ventilateur sont les siennes.
- **Mémoire** : environ 160 Mo de moins avec le modèle Complet fp32, 105 Mo avec Petit fp32.
- **Rapidité** : les appareils d'une même demande sont commandés ensemble.

À savoir : les nombres des réponses ont maintenant une virgule (« 20,5 °C »).

[Détail des changements](https://github.com/vifhlab/assist-fr-offline/blob/beta/CHANGELOG.md)
