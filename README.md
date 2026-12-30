# Zélie

[![Tests](https://github.com/vifhlab/assist-fr-offline/actions/workflows/tests.yml/badge.svg)](https://github.com/vifhlab/assist-fr-offline/actions/workflows/tests.yml)
[![Validation](https://github.com/vifhlab/assist-fr-offline/actions/workflows/validate.yml/badge.svg)](https://github.com/vifhlab/assist-fr-offline/actions/workflows/validate.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
[![Soutenir sur Ko-fi](https://img.shields.io/badge/Ko--fi-soutenir-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/vifhlab)

**Zélie, le français pour Home Assistant : commander sa maison à la voix ou à l'écrit, sans Internet, grâce à un mini modèle d'IA.**

*S'appelait « Assist FR hors ligne » jusqu'à la version 0.6.4.*

![Deux conversations dans Assist. À gauche : « il fait trop sombre dans le salon » allume la lampe, « monte le chauffage » règle le thermostat sur 21 °C, le pain est ajouté à la liste de courses, la fenêtre ouverte est nommée. À droite : l'agent demande confirmation avant d'ouvrir le portail et de déverrouiller la porte d'entrée.](docs/exemples.png)

*Captures de Home Assistant, dans une maison fictive.*

**[Essayer la démo dans le navigateur](https://huggingface.co/spaces/vifhlab/ha-intents-fr-demo)**, sans rien installer : l'intégration y répond et agit dans une maison fictive, et les phrases ne sont pas envoyées.

- **Des phrases de tous les jours** : lampes, volets, chauffage, listes, météo, présence, et bien plus de façons de les dire qu'avec Assist d'origine.
- **Les phrases sont comprises à la maison** : ni cloud, ni compte, ni abonnement. Internet ne sert qu'à télécharger le modèle.
- **Pas besoin de carte graphique** : un simple processeur suffit, avec des versions légères prévues pour le Raspberry Pi.
- **Des garde-fous** : confirmation avant d'ouvrir un portail ou de couper une alarme, et une question plutôt qu'une action quand un appareil est introuvable.

### Pourquoi elle existe

D'origine, Assist compare la phrase à des tournures écrites d'avance : dite un peu autrement, elle n'est souvent pas comprise. Les grandes IA généralistes, comme ChatGPT, s'en sortent mieux, mais elles demandent un service en ligne ou une machine puissante.

Zélie se place entre les deux, avec une petite IA entraînée uniquement à comprendre les demandes domotiques en français, pour 54 à 273 Mo à télécharger selon le modèle choisi. Ce n'est pas un chatbot : elle ne fait pas la conversation et n'invente pas de réponse. À la voix, c'est le moteur de transcription choisi dans Assist qui écoute ; l'intégration comprend la phrase et agit. Avec un moteur local, la voix ne sort pas non plus de la maison.

> **In English:** a Home Assistant custom integration that understands typed or transcribed voice commands in **French** and controls your home fully offline. Assist's built-in sentence matching misses many everyday phrasings, and a large language model needs a powerful machine or a cloud service. This sits in between: a small specialised AI model, [distilcamembert-ha-intents-fr](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr), that understands far more phrasings and runs on the CPU, with int8 variants meant for small machines such as a Raspberry Pi. It adds a conversation agent for Assist and an `assist_fr_offline.process` action. It only handles French, so the rest of this page is in French.

Elle ajoute trois choses à Home Assistant :

- un **agent de conversation** (« Zélie »), à choisir dans un assistant vocal ou textuel d'Assist ;
- une **action** `assist_fr_offline.process`, qui rend le plan calculé pour une phrase (les appels à faire, la réponse à dire ou la raison du refus), pour l'utiliser dans une automatisation ;
- une **action** `assist_fr_offline.missed_phrases`, qui rend le journal des phrases ratées, s'il est activé.

> Version 0.6.4. À utiliser en connaissance de cause, surtout devant une alarme, une serrure ou un portail (voir [Sécurité](#sécurité)).

## Ce qu'elle sait faire

Le modèle, [distilcamembert-ha-intents-fr](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr), reconnaît 53 intentions :

- allumer, éteindre, régler : lampes, prises, chauffage, ventilateurs, scènes, boutons, sélecteurs, nombres ;
- volets, stores, portail, vannes ;
- serrures et alarme ;
- lecture et volume des lecteurs multimédias ;
- robots aspirateurs et tondeuses ;
- activer ou désactiver une automatisation ;
- questions : état d'un appareil, température, humidité, capteurs, présence, sécurité, météo, ce qui est allumé ou ouvert (« tout est fermé ? »), bilan de la maison, heure, agenda ;
- listes : ajouter, cocher, lire ;
- aide, et refus de ce qui sort du champ (minuteurs, rappels, recherches…).

Avec plusieurs alarmes, il faut nommer celle dont on parle : « désarme l'alarme du jardin ». Sinon l'agent demande laquelle. Un appareil ou un thermomètre demandé qui ne répond pas est annoncé comme indisponible. Une question sur une porte, un portail ou une alarme que la maison n'a pas reçoit « Je n'ai pas trouvé de portail. ».

Les étages de Home Assistant sont reconnus (« ferme les volets à l'étage », « éteins tout en bas »), à condition que les pièces y soient rangées. « En bas » désigne le rez-de-chaussée, sans la cave ; « en haut », tout ce qui est au-dessus. Sans autre capteur dans la pièce, la température vient du thermostat.

Après une commande, l'agent dit ce qu'il fait et sur quels appareils : « Je règle le thermostat sur 20,5 °C. ». Une erreur de compréhension s'entend donc tout de suite.

Seules les **entités exposées à Assist** sont vues et pilotées (Paramètres > Assistants vocaux > Exposer).

## Ce qu'elle ne fait pas

- Pas de reconnaissance vocale : elle reçoit du texte. Dans Assist, c'est le moteur de transcription choisi dans l'assistant qui s'en charge.
- Pas de conversation libre : une phrase reçoit une seule intention. Deux actions différentes (« allume le salon et ferme les volets ») donnent « Une seule action à la fois », et rien n'est fait. Une même action sur plusieurs pièces (« ferme les volets du salon et de la chambre ») est comprise. Un réglage différent par pièce aussi (« mets la lampe du salon à 40 % et celle de la cuisine à 60 % »). Seules les questions de sécurité peuvent porter sur plusieurs choses (« la porte d'entrée et le garage sont fermés ? »).
- Pas d'action pour plus tard : « ferme les volets dans 10 minutes » ou « à 18 h » est refusé, et rien n'est fait. Une heure dite en passant bloque aussi (« il est 22 h, ferme les volets »). « Ce soir » n'est pas pris pour une heure : l'action est faite tout de suite.
- Français uniquement.
- Quand elle ne comprend pas, elle le dit et ne fait rien. Une option permet de laisser Home Assistant essayer à son tour (voir [Les façons de l'utiliser](#les-façons-de-lutiliser)).

<!-- ha-marketplace:exclude-start -->
## Installation

Il faut Home Assistant 2025.12 ou plus récent.

### Par le Marketplace (Home Assistant 2026.11 ou plus récent)

1. Ouvrir Paramètres > Marketplace.
2. Chercher « Zélie ».
3. L'installer, puis redémarrer Home Assistant.

Ce bouton ouvre directement sa page dans le Marketplace de votre Home Assistant :

[![Ouvrir ce dépôt dans le Marketplace de votre Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=vifhlab&repository=assist-fr-offline&category=integration)

### Par HACS (Home Assistant 2025.12 à 2026.10)

Avant la 2026.11, le Marketplace n'est pas intégré à Home Assistant : il faut avoir installé [HACS](https://www.hacs.xyz/). Y chercher « Zélie », l'installer, puis redémarrer Home Assistant.

Ce bouton ouvre directement sa page dans HACS :

[![Ouvrir ce dépôt dans HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vifhlab&repository=assist-fr-offline&category=integration)

L'intégration fonctionne de la même façon sur ces versions. Jusqu'à la 2026.2, elle n'a pas d'icône.

### À la main

1. Télécharger [`assist_fr_offline.zip`](https://github.com/vifhlab/assist-fr-offline/releases/latest/download/assist_fr_offline.zip), joint à chaque version depuis la 0.5.4.
2. Dans la configuration de Home Assistant, vider ou créer le dossier `custom_components/assist_fr_offline`, et y extraire le zip : `manifest.json` doit se trouver directement dedans.
3. Redémarrer Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

[![Ouvrir votre Home Assistant et commencer la configuration de l'intégration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=assist_fr_offline)

Paramètres > Appareils et services > Ajouter une intégration > « Zélie ». Six réglages :

| Réglage | Valeur par défaut | Rôle |
| --- | --- | --- |
| Modèle | Complet fp32 | Complet ou Petit, chacun en fp32 (précision complète), fp16 ou int8 (allégés) : voir [Le modèle](#le-modèle) |
| Version du modèle | 1.1 | La plus récente, ou une plus ancienne (1.0) : voir [Le modèle](#le-modèle) |
| Confiance minimale pour agir | 0,85 | En dessous, aucune action n'est exécutée |
| Demander confirmation avant une action sensible | Activé | L'agent demande « J'ouvre le portail : tu confirmes ? » et attend un « oui » (voir [Sécurité](#sécurité)) |
| Passer à Home Assistant les phrases non comprises | Désactivé | Home Assistant essaie à son tour ce que l'intégration n'a pas compris (voir [Les façons de l'utiliser](#les-façons-de-lutiliser)) |
| Garder un journal des phrases ratées | Activé | Note sur la machine les phrases non comprises, sans rien envoyer. Décocher la case pour ne rien noter (voir [Vie privée](#vie-privée)) |

Ces réglages se changent ensuite dans les options de l'intégration.

<img src="docs/reglages.png" alt="Options de l'intégration : choix parmi six modèles avec la mémoire de chacun, version du modèle, confiance minimale pour agir." width="380">

Une fois ajoutée, sa page dans Home Assistant montre le modèle en service :

<img src="docs/integration.png" alt="Page de l'intégration dans Home Assistant : version 0.6.3, modèle actif Complet int8, version 1.1." width="600">

L'intégration ajoute ensuite un assistant « Zélie » dans Paramètres > Assistants vocaux, sauf s'il en existe déjà un qui l'utilise. Il prend les moteurs de voix par défaut de Home Assistant, s'ils parlent français. Si ce sont ceux de Home Assistant Cloud, la voix passe donc par Internet ; la compréhension de la phrase, elle, reste sur la machine. L'assistant préféré ne change pas : pour utiliser celui-ci partout, le définir comme préféré dans son menu ⋮. S'il est supprimé, il ne revient pas. Quand l'intégration est supprimée, il reste dans la liste et répond avec l'agent de Home Assistant : le supprimer si besoin dans Paramètres > Assistants vocaux.

Pour garder un assistant existant, y choisir « Zélie » comme agent de conversation.

Installée avant le changement de nom, l'intégration garde ses réglages et ses anciens noms : l'assistant s'appelle toujours « Assist FR hors ligne » et l'agent `conversation.assist_fr_hors_ligne`. Rien n'est à refaire, et les automatisations continuent de marcher. Pour voir « Zélie » partout, renommer l'intégration dans Appareils et services et l'assistant dans Assistants vocaux.

## Les façons de l'utiliser

Le modèle, le choix des appareils et les refus sont les mêmes partout. Ce qui change :

| | Assist (fenêtre, application, voix) | Automatisation avec `conversation.process` | Automatisation avec `assist_fr_offline.process` |
| --- | --- | --- | --- |
| Pour quoi | L'usage de tous les jours | Envoyer une phrase et renvoyer la réponse, depuis une messagerie par exemple | Savoir ce qui serait fait, ou garder la main sur l'exécution |
| Ce qu'il faut régler | Choisir l'assistant « Zélie », ou le définir comme préféré | `agent_id: conversation.zelie` | Rien |
| Agit | Oui | Oui | Seulement avec `execute: true` |
| Demande confirmation avant une action sensible | Oui | Oui, avec le même `conversation_id` pour la réponse | Non, mais rend la question à poser |
| Peut passer la main à Home Assistant | Oui, avec l'option | Oui, avec l'option | Non, à faire dans l'automatisation |

L'action `conversation.process` ne suit pas l'assistant préféré : sans `agent_id`, c'est l'agent d'origine de Home Assistant qui répond. Si l'agent indiqué n'existe pas, l'action échoue et l'automatisation s'arrête, même avec `continue_on_error`.

```yaml
action: conversation.process
data:
  text: "{{ phrase }}"
  agent_id: conversation.zelie
  conversation_id: "{{ conversation }}"  # facultatif : le même d'une phrase à l'autre, pour pouvoir répondre « oui »
response_variable: reponse
```

La réponse à dire est dans `reponse.response.speech.plain.speech`. « J'allume la lampe du salon. » veut dire que l'ordre est parti sans erreur, pas que l'appareil a bougé : pour le savoir, demander son état.

### Avec les phrases d'origine de Home Assistant

Deux réglages permettent de garder aussi les phrases que Home Assistant connaît déjà, et celles ajoutées à la main :

| Réglage | Qui essaie en premier | Limite |
| --- | --- | --- |
| **Passer à Home Assistant les phrases non comprises** (options de l'intégration), conseillé | L'intégration | Home Assistant agit sans confirmation, mais ne reçoit jamais une action sur une alarme, une serrure, une porte, un portail, un garage, une caméra ou une sirène |
| **Préférer gérer les commandes localement** (réglages de l'assistant) | Home Assistant | Ce qu'il comprend échappe aux garde-fous de l'intégration : ni confirmation, ni refus de deux actions, ni journal |

Dans les deux cas, les phrases d'origine doivent être dites comme Home Assistant les attend. Une phrase que l'intégration refuse exprès (deux actions, une heure, un mot introuvable) n'est pas passée à Home Assistant. Les minuteurs ne marchent que sur un appareil vocal qui les gère.

Dans Assist, une automatisation déclenchée par une phrase passe toujours avant l'intégration, sans rien régler.

## Le modèle

Au premier démarrage, l'intégration télécharge le modèle depuis Hugging Face (une seule fois), vérifie l'empreinte SHA-256 de chaque fichier, puis n'a plus besoin d'Internet. Les empreintes sont revérifiées à chaque démarrage.

Quand une mise à jour de l'intégration apporte une nouvelle version des modèles, elle télécharge celle du modèle choisi (Complet int8 reste Complet int8) au redémarrage. La version précédente continue de répondre en attendant, y compris si le téléchargement échoue, sauf si elle ne convient plus à la nouvelle intégration. Un téléchargement raté est retenté toutes les heures.

Pour changer de modèle (de Complet à Petit, par exemple) ou de version, ouvrir les options de l'intégration : pas besoin de redémarrer. L'ancien modèle répond jusqu'à ce que le nouveau soit téléchargé, vérifié et chargé, puis il est effacé du disque. Revenir en arrière demande donc de la retélécharger. Pendant le passage de l'une à l'autre, les deux sont brièvement en mémoire.

**Version du modèle** : la 1.1 est proposée par défaut, et la 1.0 reste disponible, à l'installation comme dans les options. En gardant la plus récente, on reçoit aussi les suivantes avec les mises à jour. Une version plus ancienne choisie exprès reste en place, même après un redémarrage ou une mise à jour, jusqu'à ce qu'on en choisisse une autre. La 1.1 comprend mieux « monte la lampe de 10 % » (la 1.0 la réglait à 10 %), les alarmes qui portent un nom et les demandes sur le temps restant d'un minuteur, qu'elle laisse de côté au lieu de donner la météo.

Le modèle est rangé dans le cache de Home Assistant (`.cache/assist_fr_offline/` dans le dossier de configuration), donc hors des sauvegardes : il est retéléchargé après une restauration. Jusqu'à Home Assistant 2026.2, ce dossier fait partie des sauvegardes, qui grossissent de la taille du modèle.

La carte « Informations sur le service », sur la page de l'intégration, montre le modèle qui répond en ce moment et sa version, par exemple « Modèle actif : Complet fp32 (version 1.1) », puis la version de l'intégration. Pendant un changement, elle garde l'ancien jusqu'à ce que le nouveau soit en service. Tant qu'aucun modèle ne répond, elle n'indique que l'auteur et la version de l'intégration.

En cas de problème, « Télécharger les diagnostics », sur cette même carte, donne un fichier à joindre au ticket : versions, modèle choisi et sa version, modèle qui répond, seuil, réglages de la confirmation, du passage à Home Assistant et du journal, nombre de phrases ratées et dernière erreur de chargement. L'intégration n'y met ni phrase, ni nom d'appareil. Home Assistant y ajoute ses propres informations, dont le fuseau horaire et la liste des intégrations personnalisées installées.

### Quel modèle choisir

- **PC ou mini-PC avec de la mémoire libre** : Complet fp32, le réglage par défaut.
- **Raspberry Pi ou mémoire limitée** : Complet int8. Presque autant de réponses justes, pour environ deux fois moins de mémoire.
- **Mémoire très limitée** : Petit int8, le plus léger. Il se trompe un peu plus souvent avec une confiance élevée (en version 1.1, 26 phrases sur 5 163 classées à tort dans une action, contre 20 pour Complet fp32 et 19 pour Complet int8).

Les six modèles :

| Modèle | Téléchargement | Mémoire ajoutée | Pour qui |
| --- | --- | --- | --- |
| [Complet fp32](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr) | 273 Mo | 225 Mo | PC, mini-PC (par défaut) |
| [Complet fp16](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr) | 136 Mo | 165 Mo | Mêmes réponses, moins de mémoire, plus lent |
| **[Complet int8](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr-int8)** | 69 Mo | 100 Mo | **Raspberry Pi** |
| [Petit fp32](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr-small) | 216 Mo | 170 Mo | PC, calcul plus rapide |
| [Petit fp16](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr-small) | 108 Mo | 140 Mo | Mêmes réponses que Petit fp32, plus lent |
| [Petit int8](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr-small-int8) | 54 Mo | 90 Mo | Mémoire très limitée |

La mémoire est celle que le chargement du modèle ajoute à Home Assistant, mesurée sur un PC et arrondie. Pour les versions fp32, les trois quarts sont une simple lecture du fichier du modèle, que le système peut libérer s'il manque de place. Les fiches Hugging Face donnent des chiffres différents : elles comptent un programme entier avec ONNX Runtime, alors que l'intégration a son propre moteur de calcul.

Sur un Raspberry Pi 4, une version int8 devrait répondre en 0,1 à 0,2 seconde par phrase. C'est une estimation faite sur processeur émulé, pas encore mesurée sur un vrai Pi.

**Sans Internet** : copier les fichiers du modèle, dans la version choisie, depuis son dépôt dans `.cache/assist_fr_offline/<modèle>/` (`complet`, `complet-fp16`, `complet-int8`, `petit`, `petit-fp16` ou `petit-int8`), en gardant le rangement du dépôt, puis recharger l'intégration. Il faut `config.json`, `tokenizer.json` et le fichier de poids : `model.safetensors` pour fp32, `onnx/model_fp16.onnx` pour fp16, `onnx/model_int8.onnx` pour int8. Les fichiers sont acceptés si leurs empreintes sont les bonnes.

## L'action `assist_fr_offline.process`

```yaml
action: assist_fr_offline.process
data:
  text: "allume la lampe du salon"
response_variable: plan
```

| Champ | Rôle |
| --- | --- |
| `text` | La phrase (obligatoire) |
| `execute` | `true` pour exécuter aussi les appels du plan (`false` par défaut : l'action ne fait que calculer) |
| `threshold` | Confiance minimale pour cet appel (sinon celle de l'intégration) |

La réponse :

| Clé | Contenu |
| --- | --- |
| `text` | La phrase reçue |
| `intent`, `confidence`, `alternatives` | L'intention retenue, sa confiance, les deux suivantes |
| `handled` | `true` si la phrase a été comprise et qu'il y a quelque chose à faire ou à dire |
| `calls` | Les appels à faire : `service`, `entity_id`, `data` |
| `entities` | Les appareils retenus, pour les commandes d'appareils |
| `confirm` | Avec `calls` : la phrase qui dit l'action (« Je ferme le volet du salon. ») |
| `reply` | La réponse à une question |
| `ask` | `true` si `reply` est une question à la personne (« Précise : … ») |
| `unknown` | Les mots qui désignent un appareil ou un lieu introuvable. Dans ce cas, `calls` est absent |
| `suggestion` | Avec `unknown`, s'il n'y a qu'un appareil possible : les appels à faire si la personne dit oui |
| `confirm_question` | Pour une action sensible : la question à poser avant d'exécuter `calls` |
| `reason` | Pourquoi rien n'est fait, quand `handled` est `false` |
| `executed`, `failures` | Avec `execute: true` : ce qui a été exécuté et les échecs éventuels |

Cette action n'attend pas de réponse : avec `execute: true`, une action sensible est exécutée sans confirmation. Pour en demander une, l'appeler sans `execute` et poser soi-même `confirm_question`.

Exemple d'automatisation qui passe la main à l'agent d'origine de Home Assistant quand l'intégration ne comprend pas. Ici, rien n'écarte les actions sensibles, ni d'un côté ni de l'autre :

```yaml
actions:
  - action: assist_fr_offline.process
    data:
      text: "{{ phrase }}"
      execute: true
    response_variable: plan
  - if: "{{ not plan.handled }}"
    then:
      - action: conversation.process
        data:
          text: "{{ phrase }}"
          agent_id: conversation.home_assistant
        response_variable: secours
```

## Sécurité

Le classifieur se trompe parfois, y compris avec assurance (les chiffres sont dans la [fiche du modèle](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr#sécurité-et-limites)). L'intégration ajoute donc ses propres garde-fous :

- sous le seuil de confiance (0,85 par défaut), aucune action n'est exécutée ; les questions, qui ne changent rien dans la maison, sont acceptées à partir de 0,6 ;
- les actions sensibles (alarme, serrures, portail, garage) exigent une confiance d'au moins 0,95 **et** un verbe explicite dans la phrase ;
- avant une action sensible (alarme, déverrouillage, ouverture d'un portail ou d'un garage, arrêt d'une caméra, sirène), l'agent demande confirmation. Un « oui » dans la minute exécute l'action, une fois ; « non » ou toute autre phrase l'annule ;
- un mot qui désigne un appareil ou un lieu introuvable donne une question au lieu d'une action ;
- un appareil n'est pas pris pour un autre : sans télé dans la maison, « éteins la télé » n'éteint pas l'enceinte, et « ouvre les volets » n'ouvre ni portail ni garage ;
- une question n'exécute jamais rien ;
- seules les entités exposées à Assist sont concernées.

Ces garde-fous réduisent le risque, ils ne le suppriment pas. Défaut connu : un verbe comme « désactive » ou « arrête » suivi d'un mot inattendu (« désactive cambriolage ») peut être pris pour un ordre à l'alarme. L'intégration n'agit que si l'alarme est nommée : ici, elle ne fait rien. Avec la version 1.0 du modèle, une phrase qui lance un mode « vacances » en parlant de sécurité peut aussi être prise pour un armement de l'alarme. Le plus sûr est de ne pas exposer à Assist ce qui ne doit pas pouvoir être commandé par une simple phrase, ou de garder un code sur l'alarme.

La confirmation ne vaut que pour l'agent de conversation. Dans une automatisation, voir [Les façons de l'utiliser](#les-façons-de-lutiliser).

Autre limite connue : s'il n'y a qu'une lampe exposée, celle du salon, « allume la lampe du bureau » donne « Je n'ai pas trouvé « bureau ». Tu veux dire Lampe du salon ? ». Cette vérification se fonde sur la place des mots dans la phrase : elle peut poser une question de trop, ou laisser passer un mot inconnu placé ailleurs. Donner les bons noms, pièces et alias dans Home Assistant évite l'essentiel.

## Vie privée

Tout se passe sur la machine de Home Assistant. La seule connexion sortante de l'intégration est le téléchargement du modèle depuis Hugging Face. Aucune phrase n'est envoyée. L'intégration elle-même est téléchargée depuis GitHub, qui affiche publiquement combien de fois chaque version l'a été, sans dire par qui. Les phrases non comprises sont notées sur la machine si le journal des phrases ratées est activé, ce qui est le cas par défaut à l'installation ; au niveau de journalisation `debug`, l'intention, la confiance, les actions et leurs entités sont écrites dans le journal de Home Assistant, sans le texte de la phrase ni les codes d'alarme ou de serrure.

Le journal des phrases ratées aide à savoir ce qui n'a pas été compris. La case est cochée à l'installation et peut être décochée, sur le moment ou plus tard dans les options. Il reste éteint sur une installation d'avant la 0.5.0, tant qu'on ne l'active pas dans les options. Avec un assistant vocal, il peut aussi garder des bouts de conversation captés par erreur. Il garde les 500 dernières phrases non comprises, même si Home Assistant a pris le relais, ou avec un mot inconnu ou dont la confirmation a été refusée : date, texte, raison, intention et confiance. Celles reçues par l'action `process` y sont notées aussi, même sans `execute`. Les suites de quatre chiffres ou plus sont masquées, car ce peut être un code. Il reste sur la machine, dans le dossier `.storage` de Home Assistant, et fait donc partie de ses sauvegardes.

Pour le télécharger, ouvrir les options de l'intégration : le lien est en haut, réservé aux administrateurs et valable dix minutes. Ce fichier est séparé des diagnostics exprès, car il contient des phrases dites ou écrites dans la maison. Le relire avant de le partager, et ne pas le joindre tel quel à un ticket GitHub, qui est public.

Pour le lire dans une automatisation, ou l'effacer :

```yaml
action: assist_fr_offline.missed_phrases
data:
  clear: true  # facultatif : efface le journal après l'avoir rendu
response_variable: journal
```

Comme le lien de téléchargement, cette action est réservée aux administrateurs. Une automatisation qui se déclenche seule peut l'appeler.

Désactiver l'option arrête l'enregistrement sans effacer ce qui est déjà noté. Supprimer l'intégration efface le journal.

## Développement

Il faut Python 3.14 (3.13 pour tester avec Home Assistant 2025.12 à 2026.2). Les tests utilisent le greffon officiel `pytest-homeassistant`, qui porte le numéro de la version de Home Assistant qu'il installe ; le fichier de contraintes est celui de cette même version :

```bash
pip install -r requirements_test.txt -c https://raw.githubusercontent.com/home-assistant/core/2026.12.3/homeassistant/package_constraints.txt
ruff check .
pytest -q
```

Pour proposer une modification ou signaler un problème, voir [CONTRIBUTING.md](CONTRIBUTING.md). Les changements d'une version à l'autre sont dans [CHANGELOG.md](CHANGELOG.md), et la façon de signaler une faille dans [SECURITY.md](SECURITY.md).

### Comment le calcul est fait

Le calcul est fait en numpy : ONNX Runtime ne s'installe pas dans Home Assistant OS. Pour les versions fp32, il part des poids en précision complète ; sur les 5 163 phrases de test de la version 1.1, il donne exactement les mêmes réponses que le modèle ONNX de référence. Pour les versions fp16, l'intégration lit les poids en demi-précision dans le fichier ONNX publié et fait le même calcul. Pour les versions int8, elle lit directement le fichier ONNX publié et refait le calcul de la quantification dynamique : sur les mêmes phrases, 5 082 réponses justes pour le modèle complet (5 079 avec ONNX Runtime sur le même fichier, 5 085 en précision complète) et 5 067 pour le petit (5 068 et 5 076).

### Organisation du code

Le dossier `core/` ne dépend pas de Home Assistant. Une phrase y suit ce chemin :

| Fichier | Rôle |
| --- | --- |
| `brain.py` | écarte ce qui n'est pas sûr, puis choisit entre répondre et agir |
| `words.py`, `places.py` | mots, fautes tolérées, pièces et étages |
| `resolver.py` | trouve les appareils désignés |
| `answers.py`, `readers.py` | états, listes, capteurs, météo, agendas |
| `actions.py` | appels à envoyer à Home Assistant |
| `request.py`, `unknown.py` | demande en cours, confirmation, mots introuvables |
| `double.py`, `later.py` | demandes refusées : deux actions, ou une action plus tard |
| `speech.py` | phrase qui dit ce qui est fait |

En dehors de `core/`, `runtime.py` charge le modèle et exécute les appels. `engine.py` fait le calcul du réseau en numpy ; `engine_fp16.py` et `engine_int8.py` n'en changent que la lecture des poids et le produit par une matrice, à partir du fichier ONNX lu par `onnx_file.py` sans le paquet `onnx`.

`tests/test_engine.py` compare le calcul à des sorties PyTorch enregistrées (variable `ASSIST_FR_REF_MODEL` : dossier d'un modèle accompagné de `reference.json`). `tests/test_engine_int8.py` et `tests/test_engine_fp16.py` le comparent aux sorties d'ONNX Runtime sur de minuscules modèles aléatoires (`tests/fixtures/mini_int8/` et `mini_fp16/`, fabriqués par leur `fabrique.py`), et `tests/test_real_model.py` sur un modèle publié (variable `ASSIST_FR_INT8`, paquet `onnxruntime`).

## Licence et sources

Code sous licence MIT, © 2026 vifhlab.

- Modèle : [vifhlab/distilcamembert-ha-intents-fr](https://huggingface.co/vifhlab/distilcamembert-ha-intents-fr) (MIT), affiné à partir de [cmarkea/distilcamembert-base](https://huggingface.co/cmarkea/distilcamembert-base) (MIT, Delestre et Amar, CAp 2022).
- Données et scripts d'entraînement : [vifhlab/ha-intents-fr](https://huggingface.co/datasets/vifhlab/ha-intents-fr).

Ce projet n'est pas affilié à Home Assistant ni à Nabu Casa.

## Soutenir le projet

Ce projet est fait sur du temps libre. Pour encourager la suite : [Ko-fi](https://ko-fi.com/vifhlab).

On peut aussi aider sans rien donner. Une étoile sur [le dépôt GitHub](https://github.com/vifhlab/assist-fr-offline) aide les autres à trouver l'intégration : le Marketplace tient compte de leur nombre pour classer ses résultats. Autre moyen, laisser Home Assistant compter les installations : Paramètres > Système > Analytique, activer « Analytique de base » puis « Utilisation ». C'est Home Assistant qui envoie alors, de façon anonyme, la liste des intégrations utilisées, et le total est [public](https://analytics.home-assistant.io/custom_integrations.json). L'intégration, elle, n'envoie rien.
