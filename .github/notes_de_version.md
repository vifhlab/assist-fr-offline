<!-- 0.6.1-beta.1 -->
Version bêta : les corrections demandées par la relecture du catalogue HACS.

- **Phrases simultanées** : deux phrases reçues au même instant pouvaient se fausser l'une l'autre avec les modèles int8 et fp16. Elles sont maintenant calculées l'une après l'autre.
- **Codes d'alarme et de serrure** : ils ne sont plus écrits dans le journal de Home Assistant quand le débogage est activé. Si tu l'as déjà activé, relis ce journal avant de le partager.
- **Démarrage** : le moteur de calcul est chargé sans bloquer Home Assistant.
- **Suppression de l'intégration** : l'assistant vocal qu'elle a créé reste dans la liste et répond avec l'agent de Home Assistant. Tu peux le supprimer dans Paramètres > Assistants vocaux.

[Détail des changements](https://github.com/vifhlab/assist-fr-offline/blob/beta/CHANGELOG.md)
