"""Résolution des appareils, sans modèle : quels appareils de la maison une phrase désigne, et quel nombre elle donne."""
from itertools import pairwise
import re

from .places import find_places
from .words import ACCESS_CLASSES, STOP, TYPE_ALSO, TYPE_OF, forms, name_words, names_of, norm, phrase_score, tokens

INTENT_DOMAINS = {
    "turn_on": ["light", "switch", "fan", "media_player", "climate", "input_boolean", "camera", "siren"],
    "turn_off": ["light", "switch", "fan", "media_player", "climate", "input_boolean", "camera", "siren"],
    "open": ["cover", "lock"], "close": ["cover", "lock"], "lock": ["lock"], "unlock": ["lock"], "stop": ["cover"],
    "set_position": ["cover", "light"], "set_brightness": ["light", "cover"],
    "increase": ["light", "media_player", "climate", "cover"], "decrease": ["light", "media_player", "climate", "cover"],
    "set_temperature": ["climate"], "set_mode": ["climate", "select", "input_select"],
    "query_state": ["light", "switch", "fan", "media_player", "climate", "cover", "vacuum", "binary_sensor", "lock", "camera", "siren",
                    "valve", "lawn_mower"],
    "list_on": ["light", "switch", "fan", "media_player", "cover"], "list_off": ["light", "switch", "fan", "media_player", "cover"],
    "vacuum_start": ["vacuum"], "vacuum_dock": ["vacuum"], "media_pause": ["media_player"], "media_resume": ["media_player"],
    "media_next": ["media_player"], "media_previous": ["media_player"], "set_volume": ["media_player"],
    "valve_open": ["valve"], "valve_close": ["valve"], "mower_start": ["lawn_mower"], "mower_dock": ["lawn_mower"],
    "press_button": ["button", "input_button"], "select_option": ["select", "input_select", "climate"], "set_number": ["number", "input_number"],
    "automation_on": ["automation"], "automation_off": ["automation"],
}
# Mots qui ne nomment pas l'appareil mais ne peuvent parler que de lui : « tonds la pelouse », « monte la température ».
# Lus pour ces intentions seulement, et si la phrase ne nomme aucun appareil qu'elles concernent.
HINTS = {
    "climate": "temperature chaleur degre",
    "media_player": "volume chanson morceau piste titre lecture pause playlist album podcast",
    "light": "luminosite",
    "lawn_mower": "tonds tond tondre tonte pelouse gazon",
    "vacuum": "aspire aspirer menage",
}
HINT_OF = {f: d for d, ws in HINTS.items() for w in ws.split() for f in (w, w + "s")}
HINT_INTENTS = {"increase", "decrease", "set_temperature", "set_brightness", "set_position", "set_volume", "media_pause", "media_resume",
                "media_next", "media_previous", "vacuum_start", "vacuum_dock", "mower_start", "mower_dock"}

SYN = [{"tele", "tv", "television"}, {"clim", "climatisation", "climatiseur"}, {"aspirateur", "aspi", "robot"}, {"enceinte", "enceintes"},
       {"store", "stores"}, {"volet", "volets"}, {"prise", "prises"}, {"lampe", "lampes"}, {"radiateur", "radiateurs"}, {"chauffage"}]
SYN = [forms(" ".join(g)) for g in SYN]

NO_PLACE = {"vacuum_start", "vacuum_dock", "mower_start", "mower_dock"}  # la pièce citée = où nettoyer ou tondre, pas où est l'appareil

# Intentions qui valent pour plusieurs sortes d'appareils : c'est alors le mot dit qui les départage
ANY_TYPE = {"turn_on", "turn_off", "open", "close", "stop", "set_position", "set_brightness", "increase", "decrease", "set_temperature",
            "query_state", "list_on", "list_off"}
# Types qu'une liste (« quels radiateurs sont allumés ») ne regarde que s'ils sont nommés
LIST_NAMED = {"climate", "valve", "vacuum", "lawn_mower", "siren", "automation", "input_boolean"}

# Sortes d'appareils d'un même domaine qu'on ne prend pas l'une pour l'autre : une enceinte n'est pas une télé
KINDS = {
    # « ouvre les volets du rez-de-chaussée » ne doit jamais ouvrir la porte de garage qui s'y trouve
    "cover": {"shutter": "volet store rideau persienne banne", "gate": "portail", "garage": "garage"},
    "media_player": {"tv": "tele tv television", "speaker": "enceinte enceintes", "receiver": "ampli"},
    "climate": {"cool": "clim climatisation climatiseur", "heat": "chauffage radiateur radiateurs convecteur chaudiere"},
    "fan": {"fan": "ventilateur ventilo", "hood": "hotte", "extractor": "vmc", "purifier": "purificateur"},
    "light": {"ceiling": "plafonnier lustre suspension", "spot": "spot spots", "wall": "applique", "floor": "lampadaire",
              "garland": "guirlande", "strip": "ruban bandeau", "night": "veilleuse"},
}
KIND_OF = {w: (d, k) for d, kinds in KINDS.items() for k, ws in kinds.items() for w in forms(ws)}
CLASS_KINDS = {"gate": "gate", "garage": "garage", "door": "garage", "tv": "tv", "speaker": "speaker", "receiver": "receiver",
               **dict.fromkeys(("shutter", "blind", "curtain", "awning", "shade"), "shutter")}
HVAC_KINDS = {"heat": {"heat"}, "cool": {"cool"}, "heat_cool": {"heat", "cool"}, "auto": {"heat", "cool"}, "dry": {"cool"}}

# Modes de climatisation, tels qu'on les dit (à lire avec hvac_mode)
MODES = {"chauffage": "heat", "chaud": "heat", "froid": "cool", "clim": "cool", "auto": "auto", "automatique": "auto", "deshum": "dry",
         "deshumidification": "dry", "sec": "dry", "ventilation": "fan_only", "ventil": "fan_only", "off": "off", "arret": "off"}


def hvac_mode(text):
    """Le mode demandé, sans le confondre avec l'appareil : « mets la clim en chauffage » demande le chauffage."""
    toks = norm(text).split()
    after = [b for a, b in pairwise(toks) if a in ("en", "sur", "mode")]
    said = [w for w in after if w in MODES] or [w for w in toks if w in MODES and w not in TYPE_OF]
    if said:
        return MODES[said[0]]
    if "mode" in toks or any(w not in STOP and w not in TYPE_OF for w in after):
        return None  # un mode est demandé, mais il n'est pas connu : ne pas en choisir un autre
    return next((MODES[w] for w in toks if w in MODES), None)


def kinds_said(toks, domain):
    return {KIND_OF[t][1] for t in toks if KIND_OF.get(t, ("",))[0] == domain}


def kind_fit(e, toks, states):
    """1 si l'appareil est de la sorte demandée, -1 s'il est d'une autre sorte, 0 si rien ne le dit."""
    said = kinds_said(toks, e["domain"])
    if not said:
        return 0
    known = {k for n in names_of(e) for k in kinds_said(tokens(n), e["domain"])}
    attrs = states.get(e["entity_id"], {}).get("attributes", {})
    if e["domain"] == "cover" and attrs.get("device_class") in ACCESS_CLASSES:
        known = {CLASS_KINDS[attrs["device_class"]]}  # la catégorie passe avant le nom : « Volet du garage » peut être la porte
    if said & known:
        return 1
    if e["domain"] == "climate":  # une clim réversible chauffe aussi : ce sont ses modes qui comptent, pas son nom
        known = {k for m in attrs.get("hvac_modes") or [] for k in HVAC_KINDS.get(str(m), ())}
    elif str(attrs.get("device_class")) in CLASS_KINDS:
        known = {CLASS_KINDS[str(attrs["device_class"])]}
    return 1 if said & known else -1 if known else 0


def number(text, names=()):
    """Le nombre demandé et le mot qui le précède : (20.0, "a") pour « à 20 », (None, None) sans nombre.

    Un numéro qui fait partie d'un nom d'appareil ou de pièce (« lampe 2 ») ne compte pas. Un nombre suivi de « % »
    ou de « degrés » passe avant les autres, puis celui qui suit « à », « sur » ou « de » (« la chambre 1 à 21 »), une
    heure ou une durée en dernier.
    """
    toks = norm(re.sub(r"(\d)\s*(%|°)", r"\1 \2 ", text).replace("°", " degres ")).split()
    known = [tokens(n) for n in names]
    found = []
    for i, t in enumerate(toks):
        if not re.fullmatch(r"\d+(?:[.,]\d+)?", t):
            continue
        before, after = toks[i - 1] if i else None, " ".join(toks[i + 1:i + 3])
        if re.match(r"(%|degres?|pourcent|pour cent)( |$)", after):
            rank = 0
        elif any((before, t) in pairwise(n) for n in known):
            continue
        else:
            rank = 3 if re.match(r"(h|heures?|min|minutes?|secondes?)( |$)", after) else 1 if before in ("a", "au", "sur", "de") else 2
        found.append((rank, i, float(t.replace(",", ".")), before))
    return min(found)[2:] if found else (None, None)


def _types_said(toks, intent, places):
    """Les types d'appareils nommés, ceux qui le sont ailleurs que dans un nom de pièce, et les mots qui en tiennent lieu."""
    said = {TYPE_OF[t] for t in toks if t in TYPE_OF}
    # « le chauffage dans le garage » : le garage est ici un lieu. « La porte du garage » reste la porte de garage.
    besides = {TYPE_OF[t] for t in toks if t in TYPE_OF and t not in places} - {"lock"}
    types = set(besides or said)
    hints = set()
    doms = INTENT_DOMAINS.get(intent, [])
    if intent in HINT_INTENTS and not types & set(doms):
        hints = {t for t in toks if HINT_OF.get(t) in doms and t not in places}
        types |= {HINT_OF[t] for t in hints}
    types |= {x for t in list(types) for x in TYPE_ALSO.get(t, ())}
    return types, besides, hints


def _domains(toks, intent, types, places, ents):
    """Les domaines où chercher, dans l'ordre de préférence. Aucun si la phrase nomme un type que l'intention ne concerne pas."""
    doms = INTENT_DOMAINS.get(intent, [])
    if intent in ("list_on", "list_off"):
        doms = doms + sorted(types & LIST_NAMED)

    def says(name):  # une enceinte appelée « Chambre » n'est pas nommée par « la lumière de la chambre »
        return any(t not in places or t in TYPE_OF for t in tokens(name) if t not in STOP) and phrase_score(name, toks) >= 0.8

    def named(ds):
        return any(e["domain"] in ds and any(says(n) for n in names_of(e)) for e in ents)

    typed = [d for d in doms if d in types]
    if typed:
        # le mot de type (« chaudière ») ne doit pas cacher un appareil d'un autre domaine nommé exactement (« Mode chaudière »)
        return typed if named(typed) or not named(doms) else doms
    if intent in ANY_TYPE and any(t in TYPE_OF and t not in places for t in toks) and not named(doms):
        return []  # « arrête l'aspirateur » ne désigne pas un volet, même si seuls les volets savent s'arrêter
    return doms


def _name_score(e, toks, area_words, many):
    """À quel point la phrase nomme cet appareil, de 0 à 1."""
    best = 0.0
    for n in names_of(e):
        words = [t for t in tokens(n) if t not in STOP]
        typed = any(t in TYPE_OF for t in words)
        # un nom fait uniquement de mots de type/pièce ("Volet cuisine") compte, mais un nom générique seul ("Chambre") non
        if not typed and all(t in area_words for t in words):
            continue
        # « les lampes » les demande toutes, et pas seulement celle qui s'appelle « Lampe »
        if many and all(t in TYPE_OF and t not in toks for t in words):
            continue
        best = max(best, phrase_score(n, toks))
    return best


def _by_name(toks, cands, areas, area_ids, area_words, floor, doms, many):
    """Les appareils que la phrase nomme."""
    rooms = {a["id"]: {t for t in tokens(a["name"]) if t not in STOP} for a in areas}
    scored = []
    for e in cands:
        # « Volet chambre », dans la pièce Chambre, n'est pas « le volet de la chambre d'amis »
        elsewhere = area_ids and e.get("area") in rooms and e["area"] not in area_ids and rooms[e["area"]] <= set(tokens(e["name"]))
        if not elsewhere and (score := _name_score(e, toks, area_words, many)) >= 0.8:
            scored.append((score, e))
    if not scored:
        return []
    top = max(s for s, _ in scored)
    picked = [e for s, e in scored if s >= top - 0.05]
    if area_ids:
        picked = [e for e in picked if e.get("area") in area_ids] or picked
        # « Volet chambre » ne dit qu'un type et une pièce : « les volets du salon et de la chambre » ne le nomme pas
        plain = all(any(all(t in TYPE_OF or t in area_words or t in STOP for t in tokens(n)) for n in names_of(e)) for e in picked)
        if plain and (many or (len(area_ids) > 1 and not floor)):
            served = {e.get("area") for e in picked}
            picked = [e for e in cands if e in picked or (e.get("area") in area_ids and (many or e["area"] not in served))]
    # même nom sur plusieurs domaines (lampe + son relais) : garder le domaine préféré
    first = {}
    for e in picked:
        k = norm(e["name"])
        first[k] = min(first.get(k, len(doms)), doms.index(e["domain"]))
    return [e for e in picked if doms.index(e["domain"]) == first[norm(e["name"])]]


def _keep_kind(toks, picked, area_ids, places, states):
    """Parmi plusieurs appareils, ceux de la sorte dite (télé, clim, store…). Rend aussi ce que vaut chacun (voir kind_fit).

    Pièce par pièce : « les volets du salon et de la chambre » prend les stores de celle qui n'a que des stores.
    """
    def unserved(e, served):
        return e.get("area") in area_ids and e.get("area") not in served

    # d'après le mot dit, présent dans le nom ou un alias
    said = {t for t in toks if t in TYPE_OF}
    for same in SYN:
        if said & same and len(picked) > 1:
            named = [e for e in picked if any(set(tokens(n)) & same for n in names_of(e))]
            if named:
                served = {e.get("area") for e in named}
                picked = [e for e in picked if e in named or unserved(e, served)]
    # d'après le nom, la catégorie ou les modes
    fits = {e["entity_id"]: kind_fit(e, [t for t in toks if t not in places], states) for e in picked}
    if len(set(fits.values())) > 1:
        served = {e.get("area") for e in picked if fits[e["entity_id"]] == 1}
        picked = [e for e in picked if fits[e["entity_id"]] == 1 or (fits[e["entity_id"]] == 0 and (not served or unserved(e, served)))]
    return picked, fits


def resolve(text, intent, reg, states=None):
    """Les appareils désignés par la phrase pour cette intention, avec ce qui a servi à les trouver."""
    states = states or {}
    toks = tokens(text)
    areas = reg["areas"]
    ents = [e for e in reg["entities"] if e.get("exposed", True)]
    said = toks
    if intent in ("open", "close", "stop", "set_position") and not any(t in TYPE_OF for t in toks):
        said = [t for t in toks if t not in ("bas", "haut")]  # « tout en haut », sans dire quoi : un sens, pas un étage
    area_ids, floor, floor_aside = find_places(said, areas)
    if intent in NO_PLACE:
        area_ids = []
    there = [a for a in areas if a["id"] in area_ids]
    places = name_words(there)
    area_words = places | name_words(a["floor"] for a in there if floor and a.get("floor"))
    types, besides, hints = _types_said(toks, intent, places)
    doms = _domains(toks, intent, types, places, ents)
    cands = [e for e in ents if e["domain"] in doms]
    many = any(t.endswith("s") and t in TYPE_OF for t in toks)

    picked = _by_name(toks, cands, areas, area_ids, area_words, floor, doms, many)
    by_name = bool(picked)
    if by_name:
        pass
    elif area_ids:
        picked = [e for e in cands if e.get("area") in area_ids]
        if not types and intent in ("turn_on", "turn_off"):
            picked = [e for e in picked if e["domain"] == "light"]  # "allume le salon" = lumières
        room_words = {t for a in there for t in tokens(a["name"])}
        if not picked and types and not besides and any(t in TYPE_OF for t in room_words):
            # le nom de pièce est aussi un mot d'appareil (« garage ») : on cherche l'appareil partout, sans effet de groupe
            picked = [e for e in cands if name_words([e]) & room_words]
            area_ids = []
    elif types:
        picked = cands
    picked, fits = _keep_kind(toks, picked, area_ids, places, states)
    if not picked and not area_ids and not types:  # « éteins tout », « tout est fermé ? »
        if "tout" in toks and intent in ("turn_on", "turn_off"):
            picked = [e for e in cands if e["domain"] == "light"]
        elif intent in ("list_on", "list_off"):
            picked = [e for e in cands if e["domain"] in ("light", "cover")]
    value, before = number(text, [n for x in [*picked, *(a for a in areas if a["id"] in area_ids)] for n in names_of(x)])
    return {
        "intent": intent, "areas": area_ids, "types": sorted(types), "entities": [e["entity_id"] for e in picked],
        "value": value, "value_after": before,
        "plural": many or any(t in ("les", "tous", "toutes", "tout") for t in toks),
        "by_name": by_name, "hints": hints, "floor": floor, "floor_aside": floor_aside,
        "other_kind": bool(picked) and all(fits.get(e["entity_id"]) == -1 for e in picked),
    }
