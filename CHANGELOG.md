# Journal des modifications

Les changements notables de chaque version. Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et les numéros suivent le [versionnage sémantique](https://semver.org/lang/fr/). Tant que la version commence par 0, un changement de comportement peut arriver dans une version mineure ; il est alors signalé en tête de la version.

## [Non publié]

## [0.7.1] - 2026-12-31

### Modifié

- Les textes des réglages et des messages emploient un ton neutre, sans s'adresser directement à l'utilisateur. Les réponses de l'agent ne changent pas.

## [0.7.0] - 2026-12-30

### Modifié

- L'intégration s'appelle maintenant **Zélie**, au lieu de « Assist FR hors ligne ». Seul le nom affiché change : l'identifiant `assist_fr_offline`, les actions et les réglages restent les mêmes. Sur une installation existante, l'assistant et l'agent `conversation.assist_fr_hors_ligne` gardent leur nom, et les automatisations continuent de marcher. Sur une nouvelle installation, l'agent est `conversation.zelie`.
- Le dépôt GitHub s'appelle maintenant `vifhlab/zelie`. Les anciens liens y mènent toujours.

## [0.6.4] - 2026-12-30

Essayée d'abord en version bêta, 0.6.4-beta.1.

Rangement du code, sans changement voulu dans ce que l'intégration comprend, répond ou commande.

### Modifié

- La recherche des appareils et la préparation de la réponse sont plus rapides : environ 1 ms au lieu de 7 dans une maison de 240 appareils, sur un PC. L'essentiel de l'attente reste le calcul du modèle.
- Les longues fonctions sont découpées et le code répété est regroupé, dans `core/` et dans les trois moteurs de calcul.
- Avant chaque publication, un modèle publié est calculé pour de bon et comparé à ONNX Runtime.

### Corrigé

- L'action `process` ne rend plus une clé interne, `sec_check`, avec certaines phrases du type « ouvre ».

## [0.6.3] - 2026-12-30

Essayée d'abord en deux versions bêta, 0.6.3-beta.1 et 0.6.3-beta.2.

### Corrigé

- « Tout est fermé ? » et « qu'est-ce qui est ouvert ? » ne regardaient que les volets et les lampes : la réponse pouvait être « Oui, tout est éteint ou fermé. » avec une porte ouverte. Les portes, fenêtres et autres ouvertures exposées à Assist comptent maintenant, dans toute la maison ou dans la pièce dite, et les lampes n'y sont plus citées. Un capteur qui ne répond pas est nommé.
- « Tout est verrouillé ? » et « tout est fermé à clé ? » se lisent sur les serrures.
- Une porte ou une fenêtre ouverte qui n'est rangée dans aucune pièce était ignorée dès qu'une autre avait une pièce : la réponse pouvait être « Oui, tout est fermé. » à tort. Tous les capteurs d'ouverture exposés à Assist comptent maintenant, y compris ceux d'un véhicule.
- Un appareil indisponible n'est plus annoncé comme commandé : « Indisponible : Lampe du salon. Je n'ai rien fait. ». S'il y en a d'autres, ils sont commandés, et celui qui manque est nommé.
- Les énumérations coupées disent combien il en reste (ouvertures, articles d'une liste, rendez-vous). Les alertes de fumée, de gaz ou de fuite sont toutes citées dans le résumé.
- L'erreur imprévue d'un appareil n'empêche plus de commander les suivants ni de répondre. La réponse dit ce qui est fait et ce qui a échoué. Une liste de tâches qui ne répond pas ne bloque plus la réponse non plus.
- Un moteur de calcul impossible à charger est signalé dans Réparations, au lieu d'un « en cours de chargement » sans fin.
- « Fond », « milieu », « max »… dans le nom d'un appareil ne sont plus pris pour un réglage : « règle la lampe du plafond » la mettait à 100 %. De même pour une couleur dans un nom.
- « Allume les lampes » n'allume plus seulement celle qui s'appelle « Lampe ».
- « Vitesse 2 » d'un ventilateur est la deuxième vitesse de cet appareil, d'après le nombre de vitesses qu'il annonce. La vitesse 4 pouvait être plus lente que la 3.

### Modifié

- Les modèles fp32 ajoutent environ 160 Mo de mémoire en moins (Complet) et 105 Mo en moins (Petit), avec les mêmes réponses.
- Les appareils d'une même demande sont commandés en même temps, et non plus l'un après l'autre.
- Les nombres sont écrits avec une virgule dans toutes les réponses : « 20,5 °C ». Une automatisation qui lit le nombre dans la réponse est à adapter.

## [0.6.2] - 2026-12-29

Aucun changement dans le fonctionnement de l'intégration.

### Modifié

- Nouvelle icône : une bulle de dialogue avec une onde de voix bleu, blanc, rouge.
- Présentation refaite, avec des captures d'écran, et installation par la recherche dans le Marketplace ou HACS, sans ajouter de dépôt personnalisé.

## [0.6.1] - 2026-12-29

Essayée d'abord en version bêta, 0.6.1-beta.1.

### Corrigé

- Au niveau de journalisation `debug`, le code d'une alarme ou d'une serrure dit dans la phrase était écrit en clair dans le journal de Home Assistant. Seuls l'intention, la confiance, les actions et leurs entités y sont maintenant écrits.
- Deux phrases reçues au même instant pouvaient fausser le résultat l'une de l'autre avec les modèles int8 et fp16. Elles sont maintenant calculées l'une après l'autre.
- Le moteur de calcul est chargé sans bloquer Home Assistant au démarrage.
- Le journal des phrases ratées est effacé en premier quand l'intégration est supprimée.

### Modifié

- Quand l'intégration est supprimée, l'assistant vocal qu'elle a créé reste dans la liste et répond avec l'agent de Home Assistant. Il peut être supprimé dans Paramètres > Assistants vocaux.

## [0.6.0] - 2026-12-26

Essayée d'abord en version bêta, 0.6.0-beta.1.

### Modifié

- Les six modèles passent en version 1.1. La mise à jour garde le modèle choisi (Complet ou Petit, en fp32, fp16 ou int8) et télécharge sa version 1.1 au redémarrage, une seule fois, de 54 à 273 Mo. La 1.0 répond en attendant.
- « Monte la lampe du salon de 10 % » ajoute 10 % au lieu de régler à 10 %. Pareil pour « baisse le volet de 20 % » et « baisse le son de la télé de 10 ».
- « Combien de temps reste-t-il ? » n'est plus pris pour une question sur la météo, ni « lance le mode vacances pour la sécurité » pour un ordre à l'alarme. « Désarme l'alarme » suivi de son nom est mieux compris.

### Ajouté

- Choix de la version du modèle, à l'installation et dans les options : 1.1 par défaut, ou 1.0. En gardant la plus récente, on reçoit aussi les suivantes avec les mises à jour ; une version plus ancienne choisie exprès reste en place.
- Les diagnostics donnent la version choisie.

### Connu

- « Mode de la maison : invités » est pris pour une scène à lancer au lieu d'un choix d'option.
- Avec les modèles Petit, « allume le toasteur » est pris pour un départ de la tondeuse.

## [0.5.6] - 2026-12-24

Essayée d'abord en version bêta, 0.5.6-beta.1 et 0.5.6-beta.2.

### Modifié

- La réponse à une commande dit l'action et sa valeur, pour toutes les actions : « J'allume la lampe du salon. », « Je règle le thermostat sur 20,5 °C. », « Je renvoie l'aspirateur à sa base. », au lieu de « C'est fait : Lampe du salon. ». Elle est écrite d'après les ordres envoyés, donc une erreur de compréhension s'entend tout de suite.
- La question posée avant une action sensible suit la même forme : « J'ouvre le portail : tu confirmes ? », au lieu de « Ouvrir Portail : tu confirmes ? ».
- L'action `process` remplit `confirm` pour toutes les commandes, et non plus seulement pour les listes, les scènes, les scripts et l'alarme. Le texte de `confirm` et de `confirm_question` change : une automatisation qui compare ce texte est à adapter.

### Ajouté

- « En bas » et « en haut » désignent les étages de Home Assistant : le rez-de-chaussée sans la cave, et tout ce qui est au-dessus. « Ferme les volets du bas » et « éteins tout en bas » agissaient dans toute la maison. Sans étages renseignés, l'intégration demande au lieu d'agir. « Descends les volets en bas » reste un sens, pas un lieu.
- Les mots qui ne peuvent parler que d'un type d'appareil : « tonds la pelouse », « chanson suivante », « mets pause », « mets le volume à 30 % », « monte la température » trouvent l'appareil s'il n'y en a qu'un, et demandent lequel sinon.

### Corrigé

- « Monte la température de la chambre », dans une pièce sans thermostat, agissait sur la lampe et le volet.
- « Monte le chauffage dans le garage » proposait d'ouvrir la porte du garage.
- « Allume la lumière de la chambre » demandait de choisir entre les lampes et les enceintes quand une enceinte porte le nom de la pièce.
- « La porte d'entrée est fermée à clé ? » lit la serrure, même si elle s'appelle « Porte d'entrée ». Sans serrure, la réponse le dit, au lieu de donner l'état du capteur d'ouverture.
- « Zoé est rentrée ? », pour une personne que la maison ne suit pas, donnait la présence des autres. La réponse est maintenant « Je n'ai pas trouvé « Zoé ». ».
- « Salon à 30 % » réglait les lampes et les volets : l'intégration demande lesquels.
- « et 1 autres » devient « et 1 autre ».
- « Passe le thermostat de la chambre 1 à 21 » réglait sur 1 °C quand la pièce s'appelle seulement « Chambre » : la valeur est maintenant le nombre qui suit « à », « sur » ou « de ».

## [0.5.5] - 2026-12-23

Essayée d'abord en version bêta, 0.5.5-beta.1.

### Changement de comportement

L'intégration ne répond plus, et n'agit plus, sur autre chose que ce qui est demandé.

- Un appareil d'une autre sorte n'est plus pris à la place de celui qui manque. Dans une maison qui n'a qu'une enceinte, « éteins la télé » éteignait l'enceinte. La réponse est maintenant « Je n'ai pas trouvé « télé ». Tu veux dire Enceinte ? ». Cela vaut aussi entre clim et chauffage (d'après les modes de l'appareil), entre ventilateur, hotte, VMC et purificateur, et entre volets, portail et porte de garage : « ouvre les volets » n'ouvre plus un portail ou un garage sans le demander.
- Un type d'appareil que l'action ne concerne pas n'est plus ignoré : « arrête l'aspirateur » n'arrête plus les volets.
- Une question sur une pièce que la maison n'a pas (« quelle température dans la véranda ? », « les lumières sont allumées sur le balcon ? ») reçoit « Je n'ai pas trouvé « véranda ». », au lieu de l'état de toute la maison.

### Ajouté

- Les étages de Home Assistant : « ferme les volets à l'étage », « éteins les lumières au rez-de-chaussée », « quels volets sont ouverts au premier étage ? ». Une pièce doit être rangée dans un étage pour en faire partie.
- Les listes de portes, de fenêtres et de serrures : « quelles fenêtres sont ouvertes ? », « quelles portes sont verrouillées ? ». La question donnait les lampes allumées et les volets ouverts. Un capteur qui ne répond pas est annoncé.
- La température et l'humidité mesurées par un thermostat, pour une pièce sans autre capteur.

### Corrigé

- « La lampe est éteinte ? » pouvait donner l'état d'une enceinte, « éteinte » étant pris pour « enceinte » mal écrit.
- Les pluriels « ampoules », « télés », « plafonniers »… sont reconnus comme leur singulier.
- Une réponse trop longue pour tout citer compte le reste (« et 2 autres ») au lieu de le passer sous silence.

## [0.5.4] - 2026-12-23

Essayée d'abord en version bêta, 0.5.4-beta.1.

### Changé

- L'intégration est livrée dans un fichier joint à la version, `assist_fr_offline.zip`, au lieu d'être prise dans le code du dépôt. Les fichiers installés sont les mêmes. GitHub compte ainsi les téléchargements de chaque version ; ce nombre est public et ne dit rien de qui télécharge.
- Le Marketplace et HACS ne proposent plus d'installer la branche principale, seulement les versions publiées.
- L'installation à la main part de ce même fichier.

## [0.5.3] - 2026-12-23

Essayée d'abord en version bêta, 0.5.3-beta.1.

### Ajouté

- L'intégration s'installe à partir de Home Assistant 2025.12, au lieu de 2026.11. Elle fonctionne de la même façon sur ces versions. Jusqu'à la 2026.2, elle n'a pas d'icône et le modèle fait partie des sauvegardes. Avant la 2026.11, l'installation passe par HACS.

## [0.5.2] - 2026-12-23

Essayée d'abord en deux versions bêta, 0.5.2-beta.1 et 0.5.2-beta.2.

### Changement de comportement

- Une phrase qui demande deux actions différentes (« éteins la cuisine et allume le salon ») ne fait plus rien, et la réponse le dit. Avant, la première ou la seconde action pouvait être appliquée à tout ce que la phrase nommait : ici, les deux pièces étaient allumées.
- Une action demandée pour plus tard ou pour une durée (« ferme les volets dans 10 minutes », « à 18 h », « demain matin ») ne fait plus rien, et la réponse le dit. Avant, l'heure était ignorée et l'action faite aussitôt.

### Ajouté

- Un assistant « Assist FR hors ligne » apparaît tout seul dans Paramètres > Assistants vocaux, sauf s'il en existe déjà un qui utilise l'intégration. L'assistant préféré ne change pas. S'il est supprimé, il ne revient pas.
- Une option « Passer à Home Assistant les phrases non comprises », désactivée par défaut : l'intégration essaie d'abord, puis Home Assistant avec ses propres phrases. Il agit sans confirmation, donc une action sur une alarme, une serrure, une porte, un portail, un garage, une caméra ou une sirène ne lui est jamais passée.
- Le README compare les façons d'utiliser l'intégration (Assist, `conversation.process`, `assist_fr_offline.process`) et leurs limites.

### Corrigé

- « ferme les volets du salon et de la chambre » pouvait oublier une pièce sans le dire, quand un seul des volets portait le nom de sa pièce (« Volet chambre »). De même, « éteins les lampes du salon » n'éteignait que la « Lampe salon » et laissait la « Lampe bleue » de la même pièce.
- « quelle température dans le salon et la cuisine » ne donnait que les pièces qui ont un thermomètre, sans rien dire des autres. La réponse le dit maintenant, pour la température comme pour l'humidité.
- « mets la lampe du salon à 40 % et celle de la cuisine à 60 % » mettait les deux à 40 %. Chaque réglage est appliqué à ce qu'il vise ; si l'un d'eux n'est pas compris, rien n'est fait.
- Une pièce au nom long faisait oublier les autres : « la chambre d'amis et le salon » ne prenait que la chambre d'amis.
- « le volet de la chambre d'amis » pouvait désigner le « Volet chambre » d'une autre pièce, et de deux appareils du même nom dans deux pièces, un seul était pris.
- Le thermomètre d'un bureau était écarté des températures, à cause des lettres « eau » de son nom.
- Une question de sécurité sur deux choses pouvait encore n'avoir qu'une réponse : « la fenêtre et la porte d'entrée sont fermées ? », « y a-t-il une fuite ou du gaz ? ». « la fenêtre du garage » donnait aussi la porte de garage, et « la porte du bureau », sans porte dans cette pièce, donnait toutes les autres.

## [0.5.1] - 2026-12-23

Essayée d'abord en quatre versions bêta, de 0.5.1-beta.1 à 0.5.1-beta.4.

### Corrigé

- Climatisation : « mets la clim en chauffage » (ou en auto, sur off…) la mettait en froid, et « mets le chauffage en auto » en chauffage. Le nom de l'appareil était pris pour le mode. Un mode inconnu ne change plus rien.
- « baisse la clim de 2 degrés » ne la baissait que de 1 : le nombre de degrés demandé est respecté.
- « mets la lampe 2 à 50 % » la réglait à 2 % : le numéro d'un appareil ou d'une pièce n'est plus pris pour la valeur.
- « quel temps après-demain » donnait demain, et « samedi » aujourd'hui, pour la météo comme pour l'agenda. Sans prévision pour le jour demandé, la réponse le dit.
- « température extérieure » donnait celle des pièces. C'est maintenant un capteur dont le nom ou la pièce dit « extérieur » ou « dehors », sinon la météo.
- « la porte de garage est fermée ? » dans une maison qui n'en a pas donnait l'état de la porte d'entrée.
- Une question sur une porte, un portail, une fenêtre, une serrure, une alarme ou un détecteur que la maison n'a pas répond « Je n'ai pas trouvé de portail. » au lieu de « Pas compris ». De même pour la météo et les personnes suivies.
- « la porte d'entrée et la porte de garage sont fermées ? » ne donnait que l'une des deux. Chaque chose nommée a maintenant sa réponse. De même pour l'alarme demandée avec une porte.
- Un portail qui n'était rangé dans aucune pièce était oublié, et le bilan de la maison ne signalait ni garage ni portail ouvert. Un portail ou une porte de garage suivis par un simple capteur d'ouverture sont maintenant reconnus.
- Après un redémarrage de Home Assistant, qui remet toutes les dates à zéro, une alarme était annoncée « déclenchée depuis 1 min » même si elle l'était depuis des jours. La durée n'est plus donnée tant que l'état n'a pas changé depuis le démarrage.
- « ajoute des œufs aux courses », « note d'acheter du beurre » : seul l'article est noté.
- « agenda travail demain » lisait tous les agendas au lieu de celui qui est nommé.

## [0.5.0] - 2026-12-22

Essayée d'abord en sept versions bêta, de 0.5.0-beta.1 à 0.5.0-beta.7.

### Changement de comportement

- L'agent de conversation demande confirmation avant une action sensible : alarme, déverrouillage, ouverture d'un portail ou d'un garage, arrêt d'une caméra, sirène. Une automatisation qui appelle l'agent en une seule fois doit désactiver cette option. L'action `assist_fr_offline.process` n'est pas concernée.
- Un mot qui désigne un appareil ou un lieu introuvable donne une question au lieu d'une action, dans l'agent comme dans l'action `process`. Avant, « allume la lampe du bureau » allumait la seule lampe exposée, même ailleurs, et « allume toutes les lampes du bureau » les allumait toutes si aucune pièce « bureau » n'existait.

### Ajouté

- Réglage « Demander confirmation avant une action sensible », coché, à l'installation et dans les options.
- Journal local des phrases ratées : la case est cochée à l'installation et peut être décochée. Il reste éteint sur une installation existante, tant qu'on ne l'active pas dans les options.
- Lien pour télécharger ce journal, en haut des options de l'intégration. Le fichier est séparé des diagnostics, pour ne pas joindre ces phrases à un ticket public sans y penser.
- Action `assist_fr_offline.missed_phrases`, pour lire et effacer ce journal, réservée aux administrateurs.
- Dans la réponse de `process` : `unknown`, `suggestion` et `confirm_question`.

### Modifié

- Les diagnostics indiquent si la confirmation et le journal sont activés, et combien de phrases le journal contient, jamais les phrases.
- Quand une question propose plus de cinq appareils, elle dit combien il en reste (« ou 2 autres »).

### Corrigé

- Avec plusieurs alarmes, il était impossible de donner le code : « désarme l'alarme du jardin 1234 » redemandait toujours laquelle. L'alarme est maintenant choisie d'après les noms donnés dans Home Assistant.
- Une alarme appelée par son nom entier est reconnue même sans le mot « alarme » : « active vigie jardin ».
- « ouvre le portail », sans portail exposé, dit qu'il est introuvable. Avant, un volet pouvait être proposé, ou même ouvert s'il était seul.
- Un thermomètre ou un hygromètre demandé qui ne répond pas est annoncé comme indisponible. Avant, l'agent ne trouvait rien à lire, ou l'oubliait quand la question portait sur plusieurs pièces.
- Une porte, une alarme ou une présence sans état donne « indisponible » ou « état inconnu », au lieu du mot anglais de Home Assistant.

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

[Non publié]: https://github.com/vifhlab/zelie/compare/0.7.1...HEAD
[0.7.1]: https://github.com/vifhlab/zelie/compare/0.7.0...0.7.1
[0.7.0]: https://github.com/vifhlab/zelie/compare/0.6.4...0.7.0
[0.6.4]: https://github.com/vifhlab/zelie/compare/0.6.3...0.6.4
[0.6.3]: https://github.com/vifhlab/zelie/compare/0.6.2...0.6.3
[0.6.2]: https://github.com/vifhlab/zelie/compare/0.6.1...0.6.2
[0.6.1]: https://github.com/vifhlab/zelie/compare/0.6.0...0.6.1
[0.6.0]: https://github.com/vifhlab/zelie/compare/0.5.6...0.6.0
[0.5.6]: https://github.com/vifhlab/zelie/compare/0.5.5...0.5.6
[0.5.5]: https://github.com/vifhlab/zelie/compare/0.5.4...0.5.5
[0.5.4]: https://github.com/vifhlab/zelie/compare/0.5.3...0.5.4
[0.5.3]: https://github.com/vifhlab/zelie/compare/0.5.2...0.5.3
[0.5.2]: https://github.com/vifhlab/zelie/compare/0.5.1...0.5.2
[0.5.1]: https://github.com/vifhlab/zelie/compare/0.5.0...0.5.1
[0.5.0]: https://github.com/vifhlab/zelie/compare/0.4.4...0.5.0
[0.4.4]: https://github.com/vifhlab/zelie/compare/0.4.3...0.4.4
[0.4.3]: https://github.com/vifhlab/zelie/compare/0.4.2...0.4.3
[0.4.2]: https://github.com/vifhlab/zelie/compare/0.4.1...0.4.2
[0.4.1]: https://github.com/vifhlab/zelie/compare/0.4.0...0.4.1
[0.4.0]: https://github.com/vifhlab/zelie/releases/tag/0.4.0
