"""Résolution des appareils et construction de l'action, sans modèle.

Entrée : texte + intention (du classifieur) + registre d'entités.
Sortie : dict {intent, areas, types, entities, value, plural, by_name}.
"""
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
TYPE_OF = {w: d for d, ws in TYPE_WORDS.items() for w in ws.split()}
TYPE_ALSO = {"button": {"input_button"}, "number": {"input_number"}, "switch": {"input_boolean"}}
INTENT_DOMAINS = {
    "turn_on": ["light", "switch", "fan", "media_player", "climate", "input_boolean", "camera", "siren"],
    "turn_off": ["light", "switch", "fan", "media_player", "climate", "input_boolean", "camera", "siren"],
    "open": ["cover", "lock"], "close": ["cover", "lock"], "lock": ["lock"], "unlock": ["lock"], "stop": ["cover"],
    "set_position": ["cover", "light"], "set_brightness": ["light", "cover"],
    "increase": ["light", "media_player", "climate", "cover"], "decrease": ["light", "media_player", "climate", "cover"],
    "set_temperature": ["climate"], "set_mode": ["climate", "select", "input_select"],
    "query_state": ["light", "switch", "fan", "media_player", "climate", "cover", "vacuum", "binary_sensor", "lock", "camera", "siren"],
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

# Modes de climatisation, tels qu'on les dit
MODES = {"chauffage": "heat", "chaud": "heat", "froid": "cool", "clim": "cool", "auto": "auto", "automatique": "auto", "deshum": "dry",
         "deshumidification": "dry", "sec": "dry", "ventilation": "fan_only", "ventil": "fan_only", "off": "off", "arret": "off"}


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


def tok_match(a, b):
    if a == b:
        return 1.0
    if len(a) >= 4 and len(b) >= 4:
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


def find_areas(toks, areas):
    found = []
    for a in areas:
        for n in [a["name"]] + a.get("aliases", []):
            sc = phrase_score(n, toks)
            if sc >= 0.99 or (sc >= 0.85 and len(tokens(n)) == 1):
                found.append((sc, len(tokens(n)), a["id"]))
                break
    if not found:
        return []
    # garder les zones les plus spécifiques (chambre d'amis > chambre)
    found.sort(key=lambda x: (-x[1], -x[0]))
    best = found[0]
    return [f[2] for f in found if f[1] == best[1] and f[0] >= best[0] - 0.01]


def number(text):
    m = re.search(r"(\d+(?:[.,]\d+)?)", text)
    return float(m.group(1).replace(",", ".")) if m else None


def resolve(text, intent, reg):
    toks = tokens(text)
    areas = reg["areas"]
    ents = [e for e in reg["entities"] if e.get("exposed", True)]
    area_ids = find_areas(toks, areas)
    if intent in ("vacuum_start", "vacuum_dock", "mower_start", "mower_dock"):
        area_ids = []  # la pièce = où nettoyer/tondre, pas où est l'appareil
    types = {TYPE_OF[t] for t in toks if t in TYPE_OF}
    doms = INTENT_DOMAINS.get(intent, [])
    types |= {x for t in list(types) for x in TYPE_ALSO.get(t, ())}
    if types & set(doms):
        typed = [d for d in doms if d in types]

        def named(ds):
            return any(e["domain"] in ds and max(phrase_score(n, toks) for n in [e["name"]] + e.get("aliases", [])) >= 0.8 for e in ents)

        # le mot de type (« chaudière ») ne doit pas cacher un appareil d'un autre domaine nommé exactement (« Mode chaudière »)
        if named(typed) or not named(doms):
            doms = typed
    cands = [e for e in ents if e["domain"] in doms]
    # 1) correspondance par nom ou alias
    scored = []
    area_words = set()
    for a in areas:
        if a["id"] in area_ids:
            for n in [a["name"]] + a.get("aliases", []):
                area_words |= set(tokens(n))
    for e in cands:
        best = 0.0
        for n in [e["name"]] + e.get("aliases", []):
            nt = [t for t in tokens(n) if t not in STOP]
            # un nom fait uniquement de mots de type/pièce ("Volet cuisine") compte, mais un nom générique seul ("Chambre") non
            sc = phrase_score(n, toks)
            if all(t in TYPE_OF or t in area_words for t in nt) and not any(t in TYPE_OF for t in nt):
                sc = 0.0
            best = max(best, sc)
        if best >= 0.8:
            scored.append((best, e))
    picked = []
    if scored:
        top = max(s for s, _ in scored)
        picked = [e for s, e in scored if s >= top - 0.05]
        if area_ids:
            inarea = [e for e in picked if e.get("area") in area_ids]
            picked = inarea or picked
        # même nom sur plusieurs domaines (lampe + son relais) : garder le domaine préféré
        byname = {}
        for e in picked:
            k = norm(e["name"])
            if k not in byname or doms.index(e["domain"]) < doms.index(byname[k]["domain"]):
                byname[k] = e
        picked = list(byname.values())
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
            if named_g:
                picked = named_g
    if not picked and not area_ids and not types and "tout" in toks and intent in ("turn_on", "turn_off"):
        picked = [e for e in cands if e["domain"] == "light"]
    if not picked and not area_ids and not types and intent in ("list_on", "list_off"):
        picked = [e for e in cands if e["domain"] in ("light", "cover")]
    return {
        "intent": intent, "areas": area_ids, "types": sorted(types), "entities": [e["entity_id"] for e in picked],
        "value": number(text),
        "plural": any(t in ("les", "tous", "toutes", "tout") for t in toks) or any(t.endswith("s") and t in TYPE_OF for t in toks),
        "by_name": bool(scored),
    }
