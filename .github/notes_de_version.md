<!-- 0.6.3 -->
Des réponses plus fiables et moins de mémoire, après une relecture complète du code.

- **Portes et fenêtres** : « tout est fermé ? » et « qu'est-ce qui est ouvert ? » comptent toutes les ouvertures exposées à Assist. Avant, une porte ouverte pouvait être oubliée.
- **Appareils indisponibles** : ils sont annoncés, au lieu d'un « J'allume… » sans effet.
- **Erreurs** : un appareil en panne n'empêche plus de commander les autres, et la réponse dit ce qui a échoué.
- **Énumérations** : ce qui n'est pas cité est compté.
- **Noms et réglages** : « règle la lampe du plafond » ne la met plus à 100 %, « allume les lampes » les allume toutes, et les vitesses d'un ventilateur sont les siennes.
- **Mémoire** : environ 160 Mo de moins avec le modèle Complet fp32, 105 Mo avec Petit fp32.
- **Rapidité** : les appareils d'une même demande sont commandés ensemble.

À savoir : les nombres des réponses ont maintenant une virgule (« 20,5 °C »). Une automatisation qui lit un nombre dans la réponse est à adapter.

[Détail des changements](https://github.com/vifhlab/assist-fr-offline/blob/main/CHANGELOG.md)
