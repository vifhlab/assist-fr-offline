"""Repère, dans une commande, le complément que rien ne reconnaît : « bureau » dans « allume la lampe du bureau ».

Le résolveur ignore les mots qu'il ne connaît pas. S'il n'y a qu'une lampe, il la choisit donc même quand la phrase en
désigne une autre. Ici, on ne cherche pas à comprendre toute la phrase (« il fait froid, monte le chauffage » doit
passer), seulement les mots placés là où l'on désigne un appareil ou un lieu : après « du », « dans la », « chez »…, ou
juste après le mot qui nomme l'appareil (« lampe bureau »). Ce qui suit la commande et l'explique (« ... il y a trop de
bruit dans la rue ») est ignoré.
"""
import re

from .resolver import MODES, STOP, TYPE_ALSO, TYPE_OF, floor_tokens, floor_words, tok_match, tokens

LINK = set("de du des d dans ds a au aux sur sous chez en vers devant derriere cote pres entre".split())
ARTICLES = set("le la les l un une ce cet cette ces mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs".split())
# Mots courants qui ne désignent ni un appareil ni un lieu. Liste établie en relisant les phrases publiques du projet.
COMMON = set(
    # mots outils, politesse, conversation
    "je j t tu il elle on nous vous ils elles se s y n ne pas plus moins trop tres peu beaucoup assez bien mal si car donc mais or ni "
    "c ca cela ceci cet celle celui qu quoi quand comme comment ou avec sans apres avant pendant depuis jusqu jusque afin puis "
    "encore deja aussi meme juste seulement uniquement vraiment stp svp slt salut bonjour bonsoir merci ok oui non hop allez allo hey "
    "possible besoin envie faute urgence urgent priere prie grace accord cas coup truc chose fois maison domotique partout "
    # temps, vitesse
    "maintenant instant moment suite soir soiree matin midi nuit jour journee demain hier aujourd hui aujourdhui heure heures minute "
    "minutes min seconde secondes week end tot tard bientot vite rapidement rapide rapido immediatement immediat doucement lentement "
    "asap now fast urgence dormir sommeil dodo coucher reveil lever depart retour repas diner dejeuner "
    # quantités et réglages
    "fond moitie mi milieu hauteur maximum max maximale minimum mini minimale quart quarts tiers cran crans niveau degre degres deg "
    "pourcent pourcents pour cent zero deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize vingt "
    "trente quarante cinquante soixante quatre-vingt demi % c haut bas position puissance intensite luminosite temperature consigne "
    "volume vitesse chaleur fraicheur clarte lumineux eau courant "
    # médias
    "lecture pause play stop mute muet sourdine silence chanson titre morceau piste film video episode podcast musique album "
    "playlist audio streaming diffusion emission dessin anime dispositif appareil "
    "track song next suivant suivante precedent precedente prochain prochaine debut pub serie "
    # états et couleurs
    "marche arret off veille mode auto automatique manuel eco confort couleur blanc blanche rouge bleu bleue vert verte jaune rose "
    "violet violette orange cyan turquoise magenta chaud chaude froid froide clair tamise tamisee doux douce fort forte faible "
    "allume allumee allumes allumees eteint eteinte eteints eteintes ouvert ouverte ouverts ouvertes ferme fermee fermes fermees "
    "completement entierement totalement legerement ensemble total complet base station dock socle recharge charge "
    # raisons données après la commande : « ferme les volets à cause du soleil »
    "cause soleil bruit vent pluie air calme noir ete hiver printemps automne vacances noel lecture ambiance route cle clef gel "
    # mots qui décrivent l'appareil ou la demande sans en désigner un autre
    "appoint roulant roulants electrique electriques connecte connectee piece zone coin petit poil chouia plein pleine peine nouveau "
    "sinon hors dry heat cool partiel actuel actuelle cours place reduire supplementaire bascule chauffe systeme serait vol "
    # verbes fréquents juste après l'appareil
    "est es soit etre fait faire fais va aller vais doit dois faut faudrait peux peut veux voudrais aimerais marcher tourne tourner "
    "train commence arrete arreter monte monter descend descends descendre baisse baisser augmente augmenter remets mets met mettre passe "
    "passer regle regler change lance lancer relance demarre demarrer coupe couper remonte remonter laisse vient reste reviens "
    "verrouille deverrouille verrouiller deverrouiller active activer desactive desactiver ouvre ferme eteins eteindre "
    "stp go start on open close up down the to of".split()
)

# Mots qui, après l'appareil, commencent une explication : « ouvre le portail la voiture est là », « ... il fait chaud »
CLAUSE = set("j je il elle on c ca car parce puisque ya y pour afin avant apres".split())


# Rangés avec les volets par le résolveur, mais « ouvre le portail » ne doit pas proposer d'ouvrir un volet
OPENINGS = {"portail", "portails", "garage"}


def _command_tokens(text, hints=()):
    """Mots de la commande, sans les explications qui l'entourent."""
    kept = []
    seen = False  # le nom de l'appareil a été lu
    for part in re.split(r"[;:!?]|[,.](?!\d)", text):
        toks = tokens(part)
        typed = any(t in TYPE_OF or t in hints for t in toks)
        if not typed and not (toks and toks[0] in LINK and len(toks) <= 5):
            continue
        if seen and not (toks[0] in LINK):
            continue  # « ferme le volet, la lumière me gêne »
        for i, word in enumerate(toks):
            # « s'il te plaît » n'est pas une explication
            if seen and word in CLAUSE and not (word == "il" and i and toks[i - 1] == "s"):
                break
            seen = seen or word in TYPE_OF or word in hints
            kept.append(word)
        kept.append("|")  # coupure : ce qui suit ne complète pas le mot d'avant
    return kept


def _infinitive(word):  # « avant de dormir »
    return len(word) > 3 and word.endswith(("er", "ir", "re"))


def unknown_words(text, entities, areas, extra=(), question=False, hints=()):
    """Mots qui désignent quelque chose d'introuvable. `entities` : les appareils retenus ; `areas` : les pièces reconnues.

    Un mot est reconnu s'il figure dans une pièce reconnue ou dans le nom de TOUS les appareils retenus : s'il n'en
    désigne que quelques-uns, il faut aussi demander lesquels. Dans une question, le mot qui suit l'appareil est souvent
    un verbe (« les lampes restées allumées ») : seuls comptent les mots après « du », « dans la »…
    `hints` : les mots qui tiennent lieu d'appareil (« température » dans « règle la température de la véranda »).
    """
    toks = _command_tokens(text, hints)
    named = [{t for n in [e["name"], *e.get("aliases", [])] for t in tokens(n)} for e in entities]
    places = {t for a in areas for n in [a["name"], *a.get("aliases", [])] for t in tokens(n)}
    floors = {t for a in areas if a.get("floor") for n in floor_words(a["floor"]) for t in n}
    domains = {e["domain"] for e in entities}

    def known(word):
        if word in places or word in extra or any(tok_match(word, p) for p in places) or set(floor_tokens([word])) <= floors:
            return True
        return bool(named) and all(any(tok_match(word, n) for n in names) for names in named)

    found = []
    expected = False  # le mot suivant désigne un appareil ou un lieu
    after_type = False  # ... parce qu'on vient de lire le nom d'un type d'appareil
    linked = False
    for i, word in enumerate(toks):
        if word in LINK:
            expected = linked = True
            continue
        if word in ARTICLES:
            continue
        if word in hints:
            expected = after_type = True
            linked = False
            continue
        if word in TYPE_OF:
            kinds = {TYPE_OF[word]} | TYPE_ALSO.get(TYPE_OF[word], set())
            # « la lampe du garage » : ici « garage » est un lieu, pas l'appareil à piloter
            if (word in OPENINGS or (linked and not kinds & domains)) and not known(word):
                found.append(word)
            expected = after_type = not question
            linked = False
            continue
        if expected and word != "|" and word not in STOP and word not in COMMON and word not in MODES and not any(c.isdigit() for c in word):
            verb = _infinitive(word) and toks[i - 1] in LINK and not after_type
            if not verb and not known(word):
                found.append(word)
        expected = after_type = linked = False
    return list(dict.fromkeys(found))


def as_written(word, text):
    """Le mot tel qu'il est écrit dans la phrase, avec ses accents."""
    return next((w for w in re.findall(r"\w+(?:-\w+)*", text) if word in tokens(w)), word)


def lost_places(text):
    """Dans une question, les mots placés là où l'on dit un lieu (« dans la véranda », « du grenier ») et qui ne sont pas courants."""
    toks = tokens(re.sub(r"\b[aA]\b", "|", text))  # « a sonné » n'est pas « à la cave »
    found = []
    for i, word in enumerate(toks):
        before = [t for t in toks[:i] if t not in ARTICLES][-1:]
        if before and before[0] in LINK and word not in LINK | ARTICLES | STOP | COMMON | set(MODES) and word not in TYPE_OF and not (
                (toks[i - 1] in ("de", "d", "a") and _infinitive(word)) or any(c.isdigit() for c in word)):
            found.append(as_written(word, text))
    return list(dict.fromkeys(found))
