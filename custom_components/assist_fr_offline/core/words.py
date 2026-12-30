"""Les mots : mise en forme, comparaison avec fautes tolérées, et noms courants des types d'appareils."""
from functools import lru_cache
import re
import unicodedata


@lru_cache(maxsize=4096)
def norm(s):
    s = unicodedata.normalize("NFD", s.lower().replace("’", "'"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", " ", s)
    s = re.sub(r"[^a-z0-9%,.' -]", " ", s)
    s = s.replace("'", " ").replace("-", " ")
    return " ".join(s.split())


STOP = set("le la les l un une des du de d dans au aux a en et ou sur pour par stp svp s il te plait merci please pls vite tout toute tous toutes moi me peux tu est ce que qui quel quelle quels quelles est-ce mets met allume allumes allumer eteins eteint eteindre ouvre ouvrir ferme fermer coupe ".split())
TYPE_WORDS = {
    "light": "lumiere lumieres lampe lampes eclairage plafonnier spot spots applique lampadaire ampoule guirlande led leds ruban bandeau veilleuse lustre suspension lum lumi",
    "cover": "volet volets store stores rideau rideaux persienne persiennes banne portail portails garage",
    "lock": "serrure serrures verrou verrous porte portes",
    "camera": "camera cameras",
    "siren": "sirene sirenes",
    "switch": "prise prises interrupteur multiprise",
    "climate": "clim climatisation climatiseur chauffage radiateur radiateurs thermostat pac chaudiere convecteur",
    "media_player": "tele tv television enceinte enceintes musique radio ampli chromecast sono son lecteur lecteurs",
    "fan": "ventilateur ventilo hotte vmc purificateur",
    "vacuum": "aspirateur robot aspi serpilliere",
    "valve": "vanne vannes robinet electrovanne arrivee arrosage",
    "lawn_mower": "tondeuse tondeuses",
    "button": "bouton boutons",
    "automation": "automatisation automatisations automation automations routine routines scenario",
    "number": "seuil valeur reglage",
}


def forms(words):
    """Chaque mot, au singulier et au pluriel."""
    return {f for w in words.split() for f in ((w,) if w.endswith("s") else (w, w + "s"))}


TYPE_OF = {w: d for d, ws in TYPE_WORDS.items() for w in forms(ws)}
TYPE_ALSO = {"button": {"input_button"}, "number": {"input_number"}, "switch": {"input_boolean"}}

# Catégories des volets motorisés qui ferment un accès : portail, garage, porte
ACCESS_CLASSES = ("gate", "garage", "door")


def tokens(s):
    return norm(s).split()


def names_of(thing):
    """Le nom et les alias d'un appareil, d'une pièce ou d'un étage."""
    return [thing["name"], *thing.get("aliases", [])]


def name_words(things):
    """Tous les mots des noms et des alias."""
    return {t for thing in things for n in names_of(thing) for t in tokens(n)}


def ratio(a, b):
    """Ressemblance de deux mots sur 100 : 200 x (plus longue sous-suite commune) / (longueur totale).

    Même formule que rapidfuzz.fuzz.ratio, écrite ici pour ne dépendre d'aucune bibliothèque.
    """
    if not a and not b:
        return 100.0
    prev = [0] * (len(b) + 1)
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b):
            cur.append(prev[j] + 1 if ca == cb else max(prev[j + 1], cur[j]))
        prev = cur
    return 200.0 * prev[-1] / (len(a) + len(b))


# Mots qui disent un état : « éteinte » n'est pas « enceinte » mal écrit
STATES = forms("eteint eteinte allume allumee ouvert ouverte ferme fermee")


@lru_cache(maxsize=16384)
def tok_match(a, b):
    if a == b:
        return 1.0
    if len(a) >= 4 and len(b) >= 4 and b not in STATES:
        r = ratio(a, b)
        if r >= 80:
            return r / 100
    return 0.0


def phrase_score(name, toks):
    """Part des mots significatifs du nom retrouvés dans le texte (avec fautes tolérées)."""
    nt = [t for t in tokens(name) if t not in STOP]
    if not nt:
        return 0.0
    used = set()
    tot = 0.0
    for w in nt:
        best, bi = 0.0, None
        for i, t in enumerate(toks):
            if i in used:
                continue
            m = tok_match(w, t)
            if m > best:
                best, bi = m, i
        if bi is not None and best > 0:
            used.add(bi)
            tot += best
    return tot / len(nt)
