"""Résolution des appareils et construction de l'action, sans modèle.

Entrée : texte + intention (du classifieur) + registre d'entités.
Sortie : dict {intent, areas, types, entities, value, plural, by_name}.
"""
from itertools import pairwise
import re
import unicodedata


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
    "media_player": "tele tv television enceinte enceintes musique radio ampli chromecast sono son",
    "fan": "ventilateur ventilo hotte vmc purificateur",
    "vacuum": "aspirateur robot aspi serpilliere",
    "valve": "vanne vannes robinet electrovanne arrivee arrosage",
    "lawn_mower": "tondeuse tondeuses",
    "button": "bouton boutons",
    "automation": "automatisation automatisations automation automations routine routines scenario",
    "number": "seuil valeur reglage",
}


def _forms(words):
    """Chaque mot, au singulier et au pluriel."""
    return {f for w in words.split() for f in ((w,) if w.endswith("s") else (w, w + "s"))}


TYPE_OF = {w: d for d, ws in TYPE_WORDS.items() for w in _forms(ws)}
TYPE_ALSO = {"button": {"input_button"}, "number": {"input_number"}, "switch": {"input_boolean"}}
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
NEEDS_TARGET = {"lock", "unlock", "valve_open", "valve_close", "mower_start", "mower_dock", "press_button", "select_option", "set_number", "automation_on", "automation_off", "turn_on", "turn_off", "open", "close", "stop", "set_position", "set_brightness", "increase", "decrease", "set_temperature", "set_mode", "query_state", "vacuum_start", "vacuum_dock"}

SYN = [{"tele", "tv", "television"}, {"clim", "climatisation", "climatiseur"}, {"aspirateur", "aspi", "robot"}, {"enceinte", "enceintes"},
       {"store", "stores"}, {"volet", "volets"}, {"prise", "prises"}, {"lampe", "lampes"}, {"radiateur", "radiateurs"}, {"chauffage"}]
SYN = [_forms(" ".join(g)) for g in SYN]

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
KIND_OF = {w: (d, k) for d, kinds in KINDS.items() for k, ws in kinds.items() for w in _forms(ws)}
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


def tokens(s):
    return [t for t in norm(s).split() if t]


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
STATES = _forms("eteint eteinte allume allumee ouvert ouverte ferme fermee")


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


# Façons de dire un même étage : « premier étage » et « 1er étage », « RDC » et « rez-de-chaussée »
ORDINALS = {w: n for n, ws in enumerate((
    "1er premier", "2e 2eme 2nd deuxieme second", "3e 3eme troisieme", "4e 4eme quatrieme", "5e 5eme cinquieme"), 1) for w in ws.split()}


def floor_tokens(toks):
    out = []
    for t in toks:
        out += ["rez", "chaussee"] if t == "rdc" else [str(ORDINALS.get(t, t))]
    return out


def floor_words(floor):
    """Les mots de chaque nom de l'étage."""
    names = [{t for t in floor_tokens(tokens(n)) if t not in STOP} for n in [floor["name"], *floor.get("aliases", [])]]
    return [n for n in names if n]


def _find_floors(toks, areas, room_words):
    """Les étages nommés. « L'étage », sans numéro, désigne le seul étage dont le nom contient ce mot."""
    floors = {a["floor"]["id"]: a["floor"] for a in areas if a.get("floor")}
    # dans « la chambre 2 à l'étage », le 2 n'est pas un numéro d'étage
    near = [set(toks[max(0, i - 1):i + 2]) & {"etage", "niveau"} for i in range(len(toks))]
    said = floor_tokens([t for i, t in enumerate(toks) if near[i] or not t.isdigit()])
    free = [t for t in said if not any(tok_match(w, t) for w in room_words)]
    found = {}
    for fid, floor in floors.items():
        names = [n for n in floor_words(floor) if all(any(tok_match(w, t) for t in said) for w in n) and any(tok_match(w, t) for w in n for t in free)]
        if names:
            found[fid] = max(names, key=len)
    if not found and "etage" in free:
        at = said.index("etage")
        numbered = at and said[at - 1].isdigit() or at + 1 < len(said) and said[at + 1].isdigit()
        only = [fid for fid, floor in floors.items() if any("etage" in n for n in floor_words(floor))]
        return only if len(only) == 1 and not numbered else []
    return [fid for fid, words in found.items() if not any(words < other for other in found.values())]


def find_places(toks, areas):
    """Les pièces demandées, et l'étage s'il est nommé : (identifiants des pièces, nom de l'étage, étage laissé de côté)."""
    rooms = _find_rooms(toks, areas)
    named = {t for a in areas if a["id"] in rooms for n in [a["name"], *a.get("aliases", [])] for t in tokens(n) if t not in STOP}
    floors = _find_floors(toks, areas, named)
    there = [a["id"] for a in areas if a.get("floor") and a["floor"]["id"] in floors]
    name = next((a["floor"]["name"] for a in areas if a["id"] in there), None)
    if not rooms:
        return there, name, None
    # « la chambre à l'étage » précise la pièce, « le salon et l'étage » demande les deux. Une pièce qui n'est pas à cet
    # étage est une contradiction : on garde la pièce, et l'étage est dit introuvable.
    if there and "et" in toks and not set(rooms) <= set(there):
        return rooms + [i for i in there if i not in rooms], name, None
    return rooms, None, name if there and not set(rooms) <= set(there) else None


def find_areas(toks, areas):
    return find_places(toks, areas)[0]


def kinds_said(toks, domain):
    return {KIND_OF[t][1] for t in toks if KIND_OF.get(t, ("",))[0] == domain}


def kind_fit(e, toks, states):
    """1 si l'appareil est de la sorte demandée, -1 s'il est d'une autre sorte, 0 si rien ne le dit."""
    said = kinds_said(toks, e["domain"])
    if not said:
        return 0
    known = {k for n in [e["name"], *e.get("aliases", [])] for k in kinds_said(tokens(n), e["domain"])}
    attrs = states.get(e["entity_id"], {}).get("attributes", {})
    if e["domain"] == "cover" and attrs.get("device_class") in ("gate", "garage", "door"):
        known = {CLASS_KINDS[attrs["device_class"]]}  # la catégorie passe avant le nom : « Volet du garage » peut être la porte
    if said & known:
        return 1
    if e["domain"] == "climate":  # une clim réversible chauffe aussi : ce sont ses modes qui comptent, pas son nom
        known = {k for m in attrs.get("hvac_modes") or [] for k in HVAC_KINDS.get(str(m), ())}
    elif e["domain"] != "climate" and str(attrs.get("device_class")) in CLASS_KINDS:
        known = {CLASS_KINDS[str(attrs["device_class"])]}
    return 1 if said & known else -1 if known else 0


def _find_rooms(toks, areas):
    found = []
    for a in areas:
        for n in [a["name"]] + a.get("aliases", []):
            sc = phrase_score(n, toks)
            if sc >= 0.99 or (sc >= 0.85 and len(tokens(n)) == 1):
                found.append((sc, len(tokens(n)), a["id"], {t for t in tokens(n) if t not in STOP}))
                break
    if not found:
        return []
    # Les plus précises d'abord : dans « chambre d'amis », « chambre » ne désigne pas une autre pièce. Une pièce compte si
    # au moins un de ses mots ne sert pas déjà à une plus précise (« la chambre d'amis et la chambre », « ... et le salon »).
    found.sort(key=lambda x: (-x[1], -x[0]))
    kept, used = [], set()
    for f in found:
        at = {i for i, t in enumerate(toks) for w in f[3] if tok_match(w, t)}
        if at - used or any(f[3] == k[3] for k in kept):
            kept.append(f)
            own = [next((i for i in sorted(at - used) if tok_match(w, toks[i])), None) for w in f[3]]
            used |= {i for i in own if i is not None}
    best = max(f[0] for f in kept)
    return [f[2] for f in kept if f[0] >= best - 0.01]


def number(text, names=()):
    """Le nombre demandé et le mot qui le précède : (20.0, "a") pour « à 20 », (None, None) sans nombre.

    Un numéro qui fait partie d'un nom d'appareil ou de pièce (« lampe 2 ») ne compte pas. Un nombre suivi de « % »
    ou de « degrés » passe avant les autres, une heure ou une durée après.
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
            rank = 2 if re.match(r"(h|heures?|min|minutes?|secondes?)( |$)", after) else 1
        found.append((rank, i, float(t.replace(",", ".")), before))
    return min(found)[2:] if found else (None, None)


def resolve(text, intent, reg, states=None):
    states = states or {}
    toks = tokens(text)
    areas = reg["areas"]
    ents = [e for e in reg["entities"] if e.get("exposed", True)]
    area_ids, floor, floor_aside = find_places(toks, areas)
    if intent in ("vacuum_start", "vacuum_dock", "mower_start", "mower_dock"):
        area_ids = []  # la pièce = où nettoyer/tondre, pas où est l'appareil
    types = {TYPE_OF[t] for t in toks if t in TYPE_OF}
    doms = INTENT_DOMAINS.get(intent, [])
    types |= {x for t in list(types) for x in TYPE_ALSO.get(t, ())}
    if intent in ("list_on", "list_off"):
        doms = doms + sorted(types & LIST_NAMED)
    places = {t for a in areas if a["id"] in area_ids for n in [a["name"], *a.get("aliases", [])] for t in tokens(n)}

    def named(ds):
        return any(e["domain"] in ds and max(phrase_score(n, toks) for n in [e["name"]] + e.get("aliases", [])) >= 0.8 for e in ents)

    if intent in ANY_TYPE and any(t in TYPE_OF and t not in places for t in toks) and not types & set(doms) and not named(doms):
        doms = []  # « arrête l'aspirateur » ne désigne pas un volet, même si seuls les volets savent s'arrêter
    if types & set(doms):
        typed = [d for d in doms if d in types]
        # le mot de type (« chaudière ») ne doit pas cacher un appareil d'un autre domaine nommé exactement (« Mode chaudière »)
        if named(typed) or not named(doms):
            doms = typed
    cands = [e for e in ents if e["domain"] in doms]
    # 1) correspondance par nom ou alias
    scored = []
    area_words = set()
    rooms = {a["id"]: {t for t in tokens(a["name"]) if t not in STOP} for a in areas}
    for a in areas:
        if a["id"] in area_ids:
            for n in [a["name"]] + a.get("aliases", []):
                area_words |= set(tokens(n))
            if floor and a.get("floor"):
                area_words |= {t for n in [a["floor"]["name"], *a["floor"].get("aliases", [])] for t in tokens(n)}
    for e in cands:
        best = 0.0
        for n in [e["name"]] + e.get("aliases", []):
            nt = [t for t in tokens(n) if t not in STOP]
            # un nom fait uniquement de mots de type/pièce ("Volet cuisine") compte, mais un nom générique seul ("Chambre") non
            sc = phrase_score(n, toks)
            if all(t in TYPE_OF or t in area_words for t in nt) and not any(t in TYPE_OF for t in nt):
                sc = 0.0
            best = max(best, sc)
        # « Volet chambre », dans la pièce Chambre, n'est pas « le volet de la chambre d'amis »
        elsewhere = area_ids and e.get("area") in rooms and e["area"] not in area_ids and rooms[e["area"]] <= set(tokens(e["name"]))
        if best >= 0.8 and not elsewhere:
            scored.append((best, e))
    picked = []
    if scored:
        top = max(s for s, _ in scored)
        picked = [e for s, e in scored if s >= top - 0.05]
        if area_ids:
            inarea = [e for e in picked if e.get("area") in area_ids]
            picked = inarea or picked
            # « Volet chambre » ne dit qu'un type et une pièce : « les volets du salon et de la chambre » ne le nomme pas
            plain = [e for e in picked if any(all(t in TYPE_OF or t in area_words or t in STOP for t in tokens(n))
                                              for n in [e["name"]] + e.get("aliases", []))]
            many = any(t.endswith("s") and t in TYPE_OF for t in toks)
            if len(plain) == len(picked) and (many or (len(area_ids) > 1 and not floor)):
                wanted = [e["entity_id"] for e in picked]
                for a in area_ids:
                    if many or not any(e.get("area") == a for e in picked):
                        wanted += [e["entity_id"] for e in cands if e.get("area") == a]
                picked = [e for e in cands if e["entity_id"] in wanted]
        # même nom sur plusieurs domaines (lampe + son relais) : garder le domaine préféré
        first = {}
        for e in picked:
            k = norm(e["name"])
            first[k] = min(first.get(k, len(doms)), doms.index(e["domain"]))
        picked = [e for e in picked if doms.index(e["domain"]) == first[norm(e["name"])]]
    elif area_ids:
        picked = [e for e in cands if e.get("area") in area_ids]
        if not types and intent in ("turn_on", "turn_off"):
            picked = [e for e in picked if e["domain"] == "light"]  # "allume le salon" = lumières
        if not picked and types and any(t in TYPE_OF for a in areas if a["id"] in area_ids for t in tokens(a["name"])):
            # le nom de pièce est aussi un mot d'appareil (« garage ») : on cherche l'appareil partout, sans effet de groupe
            aw = {t for a in areas if a["id"] in area_ids for t in tokens(a["name"])}
            picked = [e for e in cands if any(set(tokens(n)) & aw for n in [e["name"]] + e.get("aliases", []))]
            area_ids = []
    elif types:
        picked = cands
    # un mot de type précis (télé, clim, store…) : garder les appareils qui le portent dans leur nom ou alias
    tw = {t for t in toks if t in TYPE_OF}
    for g in SYN:
        if tw & g and len(picked) > 1:
            named_g = [e for e in picked if any(set(tokens(n)) & g for n in [e["name"]] + e.get("aliases", []))]
            # pièce par pièce : « les volets du salon et de la chambre » prend les stores de celle qui n'a que des stores
            served = {e.get("area") for e in named_g}
            if named_g:
                picked = [e for e in picked if e in named_g or (e.get("area") in area_ids and e.get("area") not in served)]
    # la sorte d'appareil (télé, enceinte, clim…), d'après son nom, sa catégorie ou ses modes
    fits = {e["entity_id"]: kind_fit(e, [t for t in toks if t not in places], states) for e in picked}
    if len(set(fits.values())) > 1:
        served = {e.get("area") for e in picked if fits[e["entity_id"]] == 1}
        picked = [e for e in picked if fits[e["entity_id"]] == 1
                  or (fits[e["entity_id"]] == 0 and (not served or (e.get("area") in area_ids and e.get("area") not in served)))]
    if not picked and not area_ids and not types and "tout" in toks and intent in ("turn_on", "turn_off"):
        picked = [e for e in cands if e["domain"] == "light"]
    if not picked and not area_ids and not types and intent in ("list_on", "list_off"):
        picked = [e for e in cands if e["domain"] in ("light", "cover")]
    names = [n for x in [*picked, *(a for a in areas if a["id"] in area_ids)] for n in [x["name"], *x.get("aliases", [])]]
    value, before = number(text, names)
    return {
        "intent": intent, "areas": area_ids, "types": sorted(types), "entities": [e["entity_id"] for e in picked],
        "value": value, "value_after": before,
        "plural": any(t in ("les", "tous", "toutes", "tout") for t in toks) or any(t.endswith("s") and t in TYPE_OF for t in toks),
        "by_name": bool(scored), "floor": floor, "floor_aside": floor_aside,
        "other_kind": bool(picked) and all(fits.get(e["entity_id"]) == -1 for e in picked),
    }
