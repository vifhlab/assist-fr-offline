"""Repère une phrase qui demande deux actions différentes : « éteins la cuisine et allume le salon ».

Le modèle ne rend qu'une intention par phrase. Sans ce contrôle, elle serait appliquée à tout ce que la phrase nomme :
le salon et la cuisine seraient allumés. Mieux vaut ne rien faire et le dire.
"""
import re

from .resolver import norm, tokens

# Un verbe par ligne, à l'impératif puis à l'infinitif, sans accents
VERBS = {form: forms.split()[0] for forms in (
    "allume rallume allumes allumer rallumer", "eteins eteint eteindre", "ouvre rouvre ouvres ouvrir rouvrir",
    "ferme referme fermes fermer refermer", "verrouille verrouiller", "deverrouille deverrouiller", "arme armer", "desarme desarmer",
    "active activer reactive reactiver", "desactive desactiver", "coupe coupes couper", "arrete arretes arreter stoppe stopper",
    "lance lances lancer relance relancer", "demarre demarrer", "monte montes monter remonte remonter augmente augmenter",
    "baisse baisses baisser descends descendre diminue diminuer", "tamise tamiser", "mets met mettre remets remettre", "regle regles regler",
    "passe passer", "renvoie renvoyer",
) for form in forms.split()}
# Ce qui peut précéder le verbe sans rien changer à la demande : « est-ce que tu peux », « il faut »…
BEFORE = re.compile(r"(?:(?:s il (?:te|vous) plait|stp|svp|merci|de|d|apres|aussi|alors|ok|bon|bonjour|bonsoir|salut|est ce que|"
                    r"il (?:faut|faudrait)|(?:tu |vous )?(?:peux|pourrais|veux|pouvez|pourriez)(?: tu| vous)?|je (?:veux|voudrais|aimerais)|moi) )+")
# « allume la lampe et mets-la à 50 % » : la même lampe, avec son réglage. Le trait d'union est souvent oublié
AGAIN = re.compile(r"-(?:la|le|les)\b|\w (?:la|le|les)(?= (?:à|a|en|sur)\b)", re.I)
SETTINGS = {"mets", "regle", "passe", "monte", "baisse", "tamise"}  # mais « ouvre le portail et ferme-le » : deux actions
SAME = {"pause"}  # « arrête la musique et mets en pause » : la même chose dite deux fois


def spoken(part):
    """Les mots à partir du verbe, sans la politesse."""
    said = " ".join(tokens(part)) + " "
    start = BEFORE.match(said)
    return said[start.end() if start else 0:].split()


# « à 40 % », « à 20 degrés », « à fond », mais pas « à 18 h » ni « dans 5 minutes »
VALUE = re.compile(r"\b(?:a|au)(?: la)? (?:\d+(?:[.,]\d+)?(?![.,]?\d| ?(?:h|heures?|min|minutes?)\b)(?: ?(?:%|degres?|pourcents?|pour cents?))?"
                   r"|fond|moitie|maximum|max|minimum)")


def settings(text):
    """« le salon à 40 % et la cuisine à 60 % » : un morceau de phrase par réglage, puis ce qui suit le dernier."""
    said = norm(text.replace("°", " degres "))
    ends = [m.end() for m in VALUE.finditer(said)]
    return [said[a:b] for a, b in zip([0, *ends], [*ends, len(said)], strict=True)]


def two_actions(text, several=False):
    """Vrai si deux morceaux de la phrase commencent par des verbes d'action différents.

    « several » : chaque réglage est lu à part, le même verbe peut donc revenir (« mets… à 40 % et mets… à 60 % »).
    """
    seen = []
    for part in re.split(r"[;:!?]|[,.](?!\d)|\b(?:et|puis|ensuite)\b", text, flags=re.I):
        toks = spoken(part)
        done = re.search(r"\w+", part)  # « verrouillé » décrit un état
        if not toks or toks[0] not in VERBS or SAME & set(toks) or done.group().lower().endswith("é"):
            continue
        verb = VERBS[toks[0]]
        if seen and verb in SETTINGS and AGAIN.search(part):
            continue
        # « mets la clim à 20 et mets la lampe à 50 % » : le même verbe, mais deux réglages
        if seen and (verb not in seen or (verb in ("mets", "regle", "passe") and not several)):
            return True
        seen.append(verb)
    return False
