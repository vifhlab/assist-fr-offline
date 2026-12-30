"""Repère une action demandée pour plus tard : « ferme les volets dans 10 minutes », « à 18 h », « demain matin ».

L'intégration ne sait agir que tout de suite. Sans ce contrôle, l'heure ou le délai serait ignoré et l'action faite aussitôt.
"""
import re

from .resolver import INTENT_DOMAINS
from .words import STOP, names_of, norm, tokens

COUNT = (r"(?:\d+(?:[.,]\d+)?|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|"
         r"quarante|cinquante|soixante|quelques|demi|demie|petite|bonne|quart d)")
SPAN = rf"{COUNT} ?(?:h|heures?|mn|min|minutes?|secondes?)(?: ?\d\d)?\b"
# « 18 h », « 10 minutes », « midi » ; un jour ; le soleil. Pas « ce soir » : « verrouille tout ce soir » se dit aussi pour maintenant
TIME = re.compile(
    rf"\b{SPAN}|\b(?:a|vers|avant|apres|jusqu a|des) (?:midi|minuit)\b"
    r"|\b(?:apres )?demain\b|\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)s?\b"
    r"|\b(?:tous les|toutes les|chaque) (?:jours?|matins?|midis?|soirs?|nuits?|heures?|semaines?)\b"
    r"|\b(?:coucher|lever) d[ue] (?:soleil|jour)\b")
# Une durée peut être la valeur demandée (« mets la durée à 10 minutes ») ou ne rien changer (« mets en pause deux minutes ») :
# pour ces intentions, seuls un délai ou un jour comptent
DELAY = re.compile(rf"\b(?:dans|d ici) (?:l |les )?{SPAN}|\b(?:apres )?demain\b")
VALUES = {"set_number", "select_option", "set_mode", "media_pause", "media_mute"}


def for_later(text, intent, entities):
    """Vrai si la phrase donne un moment ou une durée, sauf si ces mots sont le nom de ce qui est demandé (« Soirée de 20 h »)."""
    said = norm(re.sub(r"(\d) ?: ?(\d\d)\b", r"\1 h \2", text))
    domains = INTENT_DOMAINS.get(intent, ("scene", "script"))
    toks = set(tokens(said))
    for e in entities:
        if e["domain"] in domains:
            for name in names_of(e):
                words = [t for t in tokens(name) if t not in STOP]
                if words and set(words) <= toks:
                    said = said.replace(norm(name), " , ")
    return bool((DELAY if intent in VALUES else TIME).search(said))
