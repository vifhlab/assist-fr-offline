"""Réponses aux demandes de lecture (capteurs, sécurité en lecture seule, météo, présence, résumé, heure, listes)
et construction des actions simples hors résolveur (scènes, couleurs, ventilateurs, son, listes).

Aucune donnée personnelle : tout vient du registre et des états de Home Assistant à l'exécution.
"""
import re
from datetime import datetime, timedelta, timezone

from .resolver import phrase_score, STOP, find_areas, find_places, floor_tokens, floor_words, norm, tok_match, tokens
from .unknown import ARTICLES, COMMON, LINK, as_written

READ_STOP = STOP | set("""quel quelle quels quelles combien niveau valeur pourcentage taux donne dis moi montre affiche
 c est ca y a t il elle ils elles on actuel actuelle actuellement maintenant en ce moment etat statut svp stp mon ma mes notre nos
 son sa ses leur leurs vaut fait faire indique lecture lire capteur capteurs sonde sondes""".split())

DC_WORDS = {
    "battery": "batterie batteries charge pile piles", "power": "puissance consommation consomme conso watt watts",
    "energy": "energie consommation conso kwh", "voltage": "tension volt volts", "current": "intensite courant amperes",
    "carbon_dioxide": "co2 dioxyde carbone air", "pm25": "particules pm2 pm25 air", "pm10": "particules pm10 air",
    "aqi": "qualite air", "volatile_organic_compounds": "cov air", "volatile_organic_compounds_parts": "cov air",
    "illuminance": "luminosite lumiere lux", "pressure": "pression", "atmospheric_pressure": "pression",
    "temperature": "temperature", "humidity": "humidite", "signal_strength": "signal", "wind_speed": "vent",
    "precipitation": "pluie precipitations", "precipitation_intensity": "pluie", "sound_pressure": "bruit son",
    "duration": "duree autonomie", "gas": "gaz", "water": "eau", "volume": "volume niveau", "distance": "distance niveau",
    "moisture": "humidite sol", "speed": "vitesse", "frequency": "frequence", "irradiance": "soleil ensoleillement",
}
SYNONYMS = {"onduleur": ["ups"], "onduleurs": ["ups"], "ups": ["onduleur"], "frigo": ["refrigerateur", "fridge"],
            "lave": ["washing"], "electricite": ["linky", "compteur"], "compteur": ["linky"], "box": ["freebox", "livebox", "bbox"],
            "voiture": ["car"], "nas": ["nas"], "imprimante": ["printer"]}
UNIT_FR = {"°C": " °C", "%": " %", "W": " W", "kWh": " kWh", "V": " V", "A": " A", "s": " s", "ppm": " ppm", "lx": " lx"}

SEC_DC = {"door": "porte", "garage_door": "porte de garage", "window": "fenêtre", "opening": "ouverture", "lock": "serrure",
          "smoke": "fumée", "gas": "gaz", "moisture": "fuite", "carbon_monoxide": "CO", "safety": "sécurité", "tamper": "sabotage"}
SEC_WORDS = {"porte": {"door", "garage_door", "opening"}, "portes": {"door", "garage_door", "opening"}, "garage": {"garage_door"},
             "fenetre": {"window"}, "fenetres": {"window"}, "baie": {"window", "door"}, "velux": {"window"}, "ouverture": {"opening", "door", "window"},
             "ouvertures": {"opening", "door", "window"}, "fumee": {"smoke"}, "incendie": {"smoke"}, "feu": {"smoke"}, "gaz": {"gas"},
             "fuite": {"moisture"}, "eau": {"moisture"}, "inondation": {"moisture"}, "co": {"carbon_monoxide"}, "monoxyde": {"carbon_monoxide"},
             "baies": {"window", "door"}, "serrure": {"lock"}, "serrures": {"lock"}, "verrou": {"lock"}, "verrous": {"lock"},
             "verrouillee": {"lock"}, "portail": {"gate"}, "portails": {"gate"}, "boite": {"opening"}}
# Comment nommer ce qui a été demandé et que la maison n'a pas
SEC_NAMES = {"portail": "portail", "porte": "porte", "portes": "porte", "garage": "porte de garage", "fenetre": "fenêtre",
             "fenetres": "fenêtre", "baie": "baie vitrée", "baies": "baie vitrée", "velux": "velux", "serrure": "serrure",
             "serrures": "serrure", "verrou": "serrure", "verrous": "serrure", "portails": "portail", "ouvertures": "capteur d'ouverture",
             "fumee": "détecteur de fumée", "incendie": "détecteur de fumée", "gaz": "détecteur de gaz", "fuite": "détecteur de fuite",
             "inondation": "détecteur de fuite", "monoxyde": "détecteur de monoxyde de carbone"}
SEC_STATE = set("ouvert ouverte ouverts ouvertes ferme fermee fermes fermees activee active armee sont bien cle clef".split())
GARAGE_DOOR = re.compile(r"\bportes? (de |du |d )?garages?\b")
NO_STATE = {"unavailable": "indisponible", "unknown": "état inconnu"}
ALARM_FR = {**NO_STATE, "disarmed": "désarmée", "armed_away": "armée (absence)", "armed_home": "armée (présence)", "armed_night": "armée (nuit)",
            "armed_vacation": "armée (vacances)", "armed_custom_bypass": "armée (perso)", "triggered": "DÉCLENCHÉE", "pending": "en attente",
            "arming": "en cours d'armement", "disarming": "en cours de désarmement"}
WEATHER_FR = {**NO_STATE, "clear-night": "nuit claire", "cloudy": "nuageux", "fog": "brouillard", "hail": "grêle", "lightning": "orage",
              "lightning-rainy": "orage et pluie", "partlycloudy": "partiellement nuageux", "pouring": "averses", "rainy": "pluie",
              "snowy": "neige", "snowy-rainy": "neige et pluie", "sunny": "ensoleillé", "windy": "venteux", "windy-variant": "venteux et nuageux",
              "exceptional": "exceptionnel"}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
COLORS = {"rouge": [255, 0, 0], "vert": [0, 255, 0], "verte": [0, 255, 0], "bleu": [0, 0, 255], "bleue": [0, 0, 255], "jaune": [255, 255, 0],
          "orange": [255, 140, 0], "violet": [148, 0, 211], "violette": [148, 0, 211], "mauve": [180, 120, 220], "rose": [255, 105, 180],
          "cyan": [0, 255, 255], "turquoise": [64, 224, 208], "magenta": [255, 0, 255], "ambre": [255, 191, 0], "or": [255, 200, 60],
          "dore": [255, 200, 60], "indigo": [75, 0, 130], "lavande": [200, 160, 255], "corail": [255, 127, 80]}
WHITE_K = {"chaud": 2700, "chaude": 2700, "froid": 6500, "froide": 6500, "neutre": 4000, "naturel": 4000, "naturelle": 4000, "jour": 5500}
HELP = "Ex : allume X, ferme le volet, température, batterie onduleur, conso, porte, alarme, météo, scène, liste, qui est là, heure"


# Le temps laissé aux appareils pour donner leur état après un démarrage
STARTUP = timedelta(minutes=5)
OUTSIDE = {"dehors", "exterieur", "exterieure", "exterieurs", "exterieures"}


def day_asked(text, now):
    """Le jour demandé : (nombre de jours à partir d'aujourd'hui, libellé), ou (None, None) si aucun n'est dit.

    Un jour de la semaine est toujours le prochain : « mardi », dit un mardi, est dans sept jours.
    """
    t = norm(text)
    if "apres demain" in t:
        return 2, "après-demain"
    toks = t.split()
    if "demain" in toks:
        return 1, "demain"
    if "aujourd" in toks:
        return 0, "aujourd'hui"
    for i, name in enumerate(JOURS):
        if name in toks:
            return (i - now.weekday() - 1) % 7 + 1, name
    return None, None


def fmt_val(s):
    st = s.get("state")
    u = s.get("attributes", {}).get("unit_of_measurement") or ""
    try:
        f = float(st)
        if u == "s" and f >= 60:
            return f"{int(f // 60)} min"
        st = decimal(f"{f:.1f}".removesuffix(".0")) if abs(f) < 1000 else str(round(f))
    except (TypeError, ValueError):
        return {"on": "oui", "off": "non", "unavailable": "indisponible", "unknown": "inconnu", "Online": "sur secteur", "OL": "sur secteur",
                "On Battery": "SUR BATTERIE", "OB": "SUR BATTERIE", "Low Battery": "BATTERIE FAIBLE", "LB": "BATTERIE FAIBLE"}.get(st, st)
    return st + UNIT_FR.get(u, (" " + u) if u else "")


def since(s, started=None):
    """« depuis 2 h », ou rien si la date vient du démarrage de Home Assistant, qui remet toutes les dates à zéro."""
    try:
        t = datetime.fromisoformat(s["last_changed"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return ""
    if started and t < datetime.fromisoformat(started) + STARTUP:
        return ""
    m = int((datetime.now(timezone.utc) - t).total_seconds() // 60)
    if m < 1:
        return ""
    if m < 60:
        return f" depuis {m} min"
    if m < 48 * 60:
        return f" depuis {m // 60} h"
    return f" depuis {m // 1440} j"


def area_name(reg, aid):
    return next((a["name"] for a in reg["areas"] if a["id"] == aid), None)


def ent_tokens(reg, e, states, extra=True):
    words = [e["name"]] + e.get("aliases", [])
    an = area_name(reg, e.get("area"))
    if an:
        words.append(an)
    toks = set()
    for w in words:
        toks |= set(tokens(w))
    if extra:
        dc = states.get(e["entity_id"], {}).get("attributes", {}).get("device_class")
        if dc in DC_WORDS:
            toks |= set(DC_WORDS[dc].split())
    return toks


def query_tokens(text):
    out = []
    for t in tokens(text):
        if t in READ_STOP or len(t) < 2:
            continue
        out.append(t)
        out += SYNONYMS.get(t, [])
    return out


def score(qt, et):
    tot = 0.0
    for q in qt:
        tot += max((tok_match(q, t) for t in et), default=0.0)
    return tot


def others(total, shown, sep):
    """La fin d'une énumération trop longue : ce qui n'est pas cité est compté, jamais passé sous silence."""
    left = total - shown
    return f"{sep}et {left} autre{'s' * (left > 1)}" if left > 0 else ""


def cited(names, shown, sep=", "):
    """Les premiers noms, et combien il en reste."""
    return sep.join(names[:shown]) + others(len(names), shown, " ")


def decimal(value):
    """Un nombre écrit à la française : « 20,5 »."""
    return str(value).replace(".", ",")


def alive(states, e):
    return states.get(e["entity_id"], {}).get("state") not in ("unavailable", "unknown", None)


def label(reg, e, dup_names):
    an = area_name(reg, e.get("area"))
    return e["name"] if (dup_names or not an) else an


# ---------- lectures ----------

def climate_or_sensor(text, intent, reg, states):
    """Températures / humidité des thermomètres (capteurs exposés à Assist en priorité)."""
    dc = "temperature" if intent == "query_temperature" else "humidity"
    toks = tokens(text)
    area_ids, floor, _ = find_places(toks, reg["areas"])
    cands = [e for e in reg["all"] if e["domain"] == "sensor" and not e["technical"]
             and states.get(e["entity_id"], {}).get("attributes", {}).get("device_class") == dc]
    exp = [e for e in cands if e["exposed"]]
    cands = exp or cands
    # thermomètres d'ambiance : écarter consignes, processeurs, disques, véhicules, sondes internes
    amb = [e for e in cands if not re.search(r"\b(regl\w*|consignes?|cibles?|target|cpu|gpu|disques?|disk|nas|processeurs?|batteries?|"
                                             r"internes?|moteurs?|eau|setpoint)\b", norm(e["name"]))]
    cands = amb or cands
    # une pièce sans capteur, mais avec un thermostat qui mesure : sa mesure répond à la question
    measured = {e.get("area") for e in cands if alive(states, e)}
    for e in reg["all"]:
        value = states.get(e["entity_id"], {}).get("attributes", {}).get(f"current_{dc}")
        if e["domain"] == "climate" and not e["technical"] and alive(states, e) and value is not None and (
                e["area"] not in measured if e.get("area") else not measured):
            cands = [*cands, e]
            states = {**states, e["entity_id"]: {"state": str(value), "attributes": {"unit_of_measurement": "°C" if dc == "temperature" else "%"}}}
    qt = [t for t in query_tokens(text) if t not in ("temperature", "temperatures", "humidite", "fait", "chaud", "froid", "degres", "degre")]
    named = bool(area_ids)
    without = []
    if not area_ids and OUTSIDE & set(toks):
        # dehors : un capteur dont le nom ou la pièce le dit, sinon la météo, jamais les pièces de la maison
        outside = [e for e in cands if OUTSIDE & ent_tokens(reg, e, states, False)]
        if not outside:
            return outside_from_weather(dc, reg, states)
        cands, qt = outside, []
    if area_ids:
        sel = [e for e in cands if e.get("area") in area_ids]
        for a in reg["areas"]:
            if a["id"] in area_ids and not any(e.get("area") == a["id"] for e in sel):
                # rangé dans aucune pièce, mais son nom la dit ; sinon on dit que la pièce n'en a pas
                near = [e for e in cands if not e.get("area") and find_areas(tokens(e["name"]), [{**a, "floor": None}])]
                sel += near
                if not near:
                    without.append(a["name"])
        if floor and without:  # un étage : on ne cite pas chaque pièce sans capteur
            without = [] if sel else [floor]
    elif qt:
        sc = [(score(qt, ent_tokens(reg, e, states, False)), e) for e in cands]
        best = max((s for s, _ in sc), default=0)
        sel = [e for s, e in sc if s >= 0.8 and s >= best - 0.05] if best >= 0.8 else cands
        named = best >= 0.8
    else:
        # toutes les pièces : un thermomètre par pièce (de préférence nommé thermomètre/sonde), sans les capteurs hors pièce
        live = [e for e in cands if (e.get("area") or re.search(r"thermo|sonde", norm(e["name"]))) and alive(states, e)]
        per = {}
        for e in sorted(live, key=lambda e: 0 if re.search(r"thermo|sonde|hygro", norm(e["name"])) else 1):
            per.setdefault(e.get("area") or e["entity_id"], e)
        sel = list(per.values()) or cands
    asked, sel = sel, [e for e in sel if alive(states, e)]
    none = f"pas {'de thermomètre' if dc == 'temperature' else "d'hygromètre"} pour {', '.join(without)}" if without else ""
    if not asked:
        return none.capitalize()[:4] + none[4:] + "." if none else None
    # une pièce ou un capteur demandé qui ne répond pas est annoncé, au lieu d'être passé sous silence
    covered = {e.get("area") for e in sel} - {None}
    dead = [e for e in asked if e not in sel and e.get("area") not in covered] if named or not sel else []
    dead = list(dict.fromkeys(label(reg, e, False) for e in dead))
    if not sel:
        return f"{cited(dead, 12)} : capteur{'s' * (len(dead) > 1)} indisponible{'s' * (len(dead) > 1)}" + (f", {none}" if none else "")
    tail = f", {cited(dead, 12)} indisponible{'s' * (len(dead) > 1)}" if dead else ""
    tail += f", {none}" if none else ""
    areas_seen = [e.get("area") for e in sel]
    dup = len(set(areas_seen)) < len(areas_seen)
    if len(sel) == 1:
        e = sel[0]
        return f"{label(reg, e, dup)} : {fmt_val(states[e['entity_id']])}{tail}"

    def short(e):
        t = re.sub(r"(?i)\b(thermom[eè]tre|temp[ée]rature|temperature|humidit[ée]|capteur|sonde)\b", "", label(reg, e, dup))
        return re.sub(r"\s+", " ", t).strip() or label(reg, e, dup)

    return ", ".join(f"{short(e)} {fmt_val(states[e['entity_id']]).replace(' °C', '').replace(' %', '%')}" for e in sel[:12]) + others(len(sel), 12, " ") + tail


def outside_from_weather(dc, reg, states):
    what, unit = ("temperature", "°C") if dc == "temperature" else ("humidity", "%")
    for e in reg["all"]:
        attrs = states.get(e["entity_id"], {}).get("attributes", {})
        if e["domain"] == "weather" and attrs.get(what) is not None:
            return f"Dehors, d'après la météo : {decimal(attrs[what])} {attrs.get('temperature_unit', unit) if what == 'temperature' else unit}"
    return f"Aucun{' thermomètre' if what == 'temperature' else ' hygromètre'} extérieur exposé à Assist."


def query_sensor(text, reg, states):
    qt = query_tokens(text)
    if not qt or set(qt) <= {"courant", "secteur", "electricite", "jus", "maison", "appart", "appartement", "chez", "encore", "bien", "toujours", "coupure", "coupe", "panne"}:
        # « courant » : état secteur des onduleurs (NUT) si présents
        ups = [e for e in reg["all"] if e["domain"] == "sensor" and re.search(r"(ups|onduleur).*(etat|status)$|^(etat|status).*(ups|onduleur)", norm(e["name"]))
               and not re.search(r"\bcode\b", norm(e["name"]))]
        if ups:
            return " | ".join(f"{e['name']} : {fmt_val(states[e['entity_id']])}" for e in ups[:4]) + others(len(ups), 4, " | ")
        if not qt:
            return None
    cands = [e for e in reg["all"] if e["domain"] in ("sensor", "binary_sensor") and not e["technical"]]
    sc = []
    for e in cands:
        s = score(qt, ent_tokens(reg, e, states))
        if s >= 1.0:
            sc.append((s, e))
    if not sc:
        return None
    best = max(s for s, _ in sc)
    sel = [e for s, e in sorted(sc, key=lambda x: -x[0]) if s >= best - 0.05]
    sel = [e for e in sel if states.get(e["entity_id"], {}).get("state") not in ("unavailable", "unknown")] or sel
    if len(sel) > 4 and best < 2:
        return "Précise : " + ", ".join(e["name"] for e in sel[:4]) + "…"
    return " | ".join(f"{e['name']} : {fmt_val(states[e['entity_id']])}" for e in sel[:4]) + others(len(sel), 4, " | ")


def sec_state(e, s):
    st = s.get("state")
    if st in NO_STATE:
        return NO_STATE[st]
    if e["domain"] == "alarm_control_panel":
        return ALARM_FR.get(st, st)
    if e["domain"] == "lock":
        return {"locked": "verrouillée", "unlocked": "déverrouillée", "jammed": "bloquée", "open": "ouverte"}.get(st, st)
    if e["domain"] == "cover":
        return {"open": "ouvert", "closed": "fermé", "opening": "en ouverture", "closing": "en fermeture"}.get(st, st)
    dc = s.get("attributes", {}).get("device_class")
    if dc in ("smoke", "gas", "moisture", "carbon_monoxide", "safety", "tamper"):
        return {"on": "ALERTE", "off": "rien"}.get(st, st)
    if dc == "lock":
        return {"on": "déverrouillée", "off": "verrouillée"}.get(st, st)
    return {"on": "ouverte", "off": "fermée"}.get(st, st)


def things_asked(toks):
    """Les mots qui disent ce qu'on demande. « garage » est un lieu si autre chose est nommé : « la fenêtre du garage »."""
    things = [t for t in toks if t in SEC_WORDS]
    return [t for t in things if t != "garage" or not set(things) - {"garage", "porte", "portes"}]


def names_asked(toks):
    """Ce que la demande nomme : « porte de garage », « alarme »…"""
    names = list(dict.fromkeys(SEC_NAMES[t] for t in things_asked(toks) if t in SEC_NAMES))
    if GARAGE_DOOR.search(" ".join(toks)):
        names = [n for n in names if n != "porte"]
    if names and {"cle", "clef"} & set(toks):
        names = ["serrure"]
    if any(t.startswith("alarm") for t in toks):
        names.append("alarme")
    return names


def not_found(names):
    """Phrase qui dit ce que la maison n'a pas, ou None si la demande ne nomme rien de connu."""
    names = list(dict.fromkeys(names))
    if len(names) > 1:
        return "Je n'ai trouvé ni " + " ni ".join(names) + "."
    if not names:
        return None
    return "Je n'ai pas trouvé " + ("d'alarme." if names[0] == "alarme" else f"de {names[0]}.")


def place_words(toks, reg):
    """Les mots du nom des pièces citées, sauf une pièce qui porte le nom de la chose demandée (« garage »)."""
    ids, floor, _ = find_places(toks, reg["areas"])
    words = {t for a in reg["areas"] if a["id"] in ids for n in [a["name"], *a.get("aliases", [])] for t in tokens(n) if t not in STOP}
    if floor:
        words |= {t for a in reg["areas"] if a["id"] in ids and a.get("floor") for n in floor_words(a["floor"]) for t in n}
    return [] if words <= set(things_asked(toks)) else [t for t in toks if any(tok_match(w, f) for w in words for f in floor_tokens([t]))]


def security_parts(text, reg):
    """Découpe « la porte d'entrée et la fenêtre » : chaque chose nommée doit avoir sa réponse.

    Rend (morceau, lieu dit plus loin). Dans « la porte et la fenêtre de la chambre », la pièce vaut sans doute pour les deux.
    """
    def named(piece):
        return any(t in SEC_WORDS or t.startswith("alarm") for t in tokens(piece))

    pieces = []
    for piece in re.split(r"\s*,\s*|\s+(?:et|ou)\s+", text):
        if pieces and not (named(piece) and named(pieces[-1])):
            pieces[-1] += " et " + piece  # « la porte du salon et de la cuisine »
        else:
            pieces.append(piece)
    parts, place = [], []
    for piece in reversed(pieces):
        toks = tokens(piece)
        place = place_words(toks, reg) or place
        told = [t for t in query_tokens(piece) if t not in SEC_WORDS and t not in SEC_STATE]
        parts.append((piece, "" if told or find_areas(toks, reg["areas"]) else " ".join(place)))
    return parts[::-1]


def query_security(text, reg, states):
    toks = tokens(text)
    if asks_locked(text) and not things_asked(toks) and not any(t.startswith("alarm") for t in toks):
        text += " serrure"  # « tout est verrouillé ? »
    replies, missing, seen = [], [], set()
    for part, place in security_parts(text, reg):
        found = place and security_devices(f"{part} {place}", reg, states) or security_devices(part, reg, states)
        if found:
            fresh = [e for e in found if e["entity_id"] not in seen]
            seen |= {e["entity_id"] for e in fresh}
            if fresh:
                replies.append(security_state(part, fresh, reg, states))
        else:
            missing += names_asked(tokens(part))
    if missing:
        replies.append(not_found(missing).rstrip("."))
    return ". ".join(replies) + ("." if missing else "") if replies else None


def security_devices(text, reg, states):
    """Les appareils dont l'état est demandé, aucun si la maison ne les a pas."""
    toks = tokens(text)
    area_ids = find_areas(toks, reg["areas"])
    want_alarm = any(t.startswith("alarm") for t in toks)
    want_dc = set()
    for t in things_asked(toks):
        want_dc |= SEC_WORDS[t]
    # « la porte de garage » ne désigne pas la porte d'entrée, sauf si la phrase parle aussi d'une autre porte
    rest, found = GARAGE_DOOR.subn(" ", " ".join(toks))
    garage_only = bool(found) and not {"porte", "portes"} & set(rest.split())

    on_lock = bool(want_dc) and bool({"cle", "clef"} & set(toks))
    if on_lock:  # « fermée à clé » se lit sur la serrure, pas sur le capteur d'ouverture
        want_dc = {"lock"}

    def kind(e):
        if e["domain"] == "alarm_control_panel":
            return "alarm"
        if e["domain"] == "lock":
            return "lock"
        dc = states.get(e["entity_id"], {}).get("attributes", {}).get("device_class")
        if e["domain"] == "cover" and dc in ("gate", "garage"):
            return "gate" if dc == "gate" else "garage_door"
        if e["domain"] == "binary_sensor" and dc in SEC_DC:
            return dc
        return None

    cands = [(kind(e), e) for e in reg["all"] if not e["technical"]]
    cands = [(k, e) for k, e in cands if k]
    if want_alarm and not want_dc:
        sel = [e for k, e in cands if k == "alarm"]
    elif want_dc:
        sel = [e for k, e in cands if k in want_dc and not (
            garage_only and k in ("door", "opening") and "garage" not in ent_tokens(reg, e, states, False))]
    else:
        sel = [e for k, e in cands if k in ("alarm", "door", "window", "garage_door", "gate", "smoke", "moisture", "gas")]
    if area_ids:
        # rangé dans la pièce, ou nommé d'après elle (« Porte d'entrée », rangée dans le couloir)
        place = set(place_words(toks, reg))
        there = [e for e in sel if e.get("area") in area_ids or (place and place & ent_tokens(reg, e, states, False))]
        sel = there or ([] if place and want_dc else sel)
    qt = [t for t in query_tokens(text) if t not in SEC_WORDS and not t.startswith("alarm")
          and t not in SEC_STATE]
    if qt:
        sc = [(score(qt, ent_tokens(reg, e, states, False)), e) for e in sel]
        best = max((s for s, _ in sc), default=0)
        if best >= 0.8:
            sel = [e for s, e in sc if s >= best - 0.05]
    # appareils rangés dans une pièce d'abord, puis les autres : une fenêtre ouverte sans pièce doit être dite aussi
    sel.sort(key=lambda e: (e.get("area") is None, not e["exposed"]))
    if not sel:
        # un portail suivi par un simple capteur d'ouverture n'a pas la catégorie attendue, mais son nom le dit
        asked = {t for t in things_asked(toks) if t in SEC_NAMES} - ({"porte", "portes"} if garage_only else set())

        def opens(e):
            if on_lock:
                return e["domain"] == "lock"
            if e["domain"] == "cover":
                return states.get(e["entity_id"], {}).get("attributes", {}).get("device_class") in (None, "door", "gate", "garage")
            return kind(e) in ("door", "opening", "garage_door", "lock")

        sel = [e for e in reg["all"] if not e["technical"] and opens(e) and asked & set(tokens(e["name"]))]
        if area_ids and (place := set(place_words(toks, reg))):
            sel = [e for e in sel if e.get("area") in area_ids or place & ent_tokens(reg, e, states, False)]
    return sel


def security_state(text, sel, reg, states):
    """Phrase qui donne l'état de ces appareils."""
    toks = tokens(text)
    plural = any(t.endswith("s") and t in SEC_WORDS for t in toks) or not any(t in SEC_WORDS for t in toks)
    if len(sel) > 6 and plural:
        # beaucoup d'éléments : on ne cite que ce qui est ouvert / en alerte, plus l'alarme
        alarms = [e for e in sel if e["domain"] == "alarm_control_panel"]
        bad = [e for e in sel if e not in alarms and states[e["entity_id"]].get("state") in ("on", "open", "unlocked")]
        parts = [f"{e['name']} : {sec_state(e, states[e['entity_id']])}" for e in alarms]
        parts.append("Ouvert/alerte : " + (cited([e["name"] for e in bad], 5) if bad else "rien"))
        return ". ".join(parts)
    return ". ".join(f"{e['name']} : {sec_state(e, states[e['entity_id']])}{since(states[e['entity_id']], reg.get('started'))}" for e in sel[:6]) + others(len(sel), 6, ", ")


# Ce qui s'ouvre et se ferme sans être piloté : « quelles fenêtres sont ouvertes ? » ne parle ni des volets ni des lampes
OPENINGS = {w for w, kinds in SEC_WORDS.items() if kinds & {"door", "window", "opening", "garage_door", "gate", "lock"} and w in SEC_NAMES} - {"garage"}
GENERIC = set("appareil appareils equipement equipements element elements objet objets truc trucs chose choses dispositif dispositifs "
              "piece pieces endroit endroits ouvrant ouvrants machin machins".split())


def list_openings(text, want_on, asks_list, reg, states):
    """Portes, fenêtres et serrures ouvertes ou fermées, ou None si la question n'en nomme pas."""
    toks = tokens(text)
    if not set(things_asked(toks)) & OPENINGS:
        return None
    sel, missing = [], []
    if "verrouill" in norm(text):  # un verrou, pas une porte entrouverte
        text = re.sub(r"(?i)\bportes?\b", "serrure", text)
    for part, place in security_parts(text, reg):
        if not set(things_asked(tokens(part))) & OPENINGS:
            continue
        found = place and security_devices(f"{part} {place}", reg, states) or security_devices(part, reg, states)
        sel += [e for e in found if e not in sel and e["domain"] != "alarm_control_panel"]
        if not found:
            missing += names_asked(tokens(part))
    nt = norm(text)
    if "verrouill" in nt:
        want_on = "deverrouill" in nt
        sel = [e for e in sel if e["domain"] == "lock"]
    else:
        sel = [e for e in sel if e["domain"] != "lock"] or sel
    if not sel:
        return not_found(missing or names_asked(toks))
    open_ones = [e for e in sel if states[e["entity_id"]].get("state") in ("on", "open", "opening", "closing", "unlocked", "jammed")]
    dead = [e["name"] for e in sel if not alive(states, e)]
    chosen = open_ones if want_on else [e for e in sel if e not in open_ones and e["name"] not in dead]
    names = ", ".join(e["name"] for e in chosen)
    opened, closed = ("déverrouillé", "verrouillé") if "verrouill" in nt else ("ouvert", "fermé")
    if want_on or asks_list:
        nothing = opened if want_on else closed
        reply = names or ("Rien d'ouvert." if nothing == "ouvert" else f"Rien de {nothing}.")
        if names and "combien" in toks:
            reply = f"{len(chosen)} : {names}"
    elif open_ones:
        reply = f"Non, encore {opened} : " + ", ".join(e["name"] for e in open_ones)
    else:
        reply = f"Oui, tout est {closed}." if not dead else "Rien d'ouvert parmi ceux qui répondent."
    if dead:
        reply = f"{reply.rstrip('.')}. Indisponible{'s' * (len(dead) > 1)} : {', '.join(dead)}"
    if missing:
        reply = f"{reply.rstrip('.')}. {not_found(missing)}"
    return reply


OPEN_WORDS = set("ouvert ouverte ouverts ouvertes ferme fermee fermes fermees".split())
OPENING_DC = {"door", "window", "opening", "garage_door"}


def asks_locked(text):
    """« Tout est verrouillé ? », « tout est fermé à clé ? » : une question sur les serrures, même sans les nommer."""
    return "verrouill" in norm(text) or bool({"cle", "clef"} & set(tokens(text)))


def asks_open(text):
    """Vrai si la question porte sur ce qui est ouvert ou fermé."""
    return bool(OPEN_WORDS & set(tokens(text)))


def asks_lit(text):
    """Vrai si la question porte aussi sur ce qui est allumé ou éteint."""
    return any(t.startswith(("allum", "etein")) for t in tokens(text))


def open_sensors(text, area_ids, reg, states):
    """Les capteurs de porte, de fenêtre et d'ouverture, dans les pièces dites s'il y en a."""
    found = [e for e in reg["all"] if e["domain"] == "binary_sensor" and not e["technical"]
             and states.get(e["entity_id"], {}).get("attributes", {}).get("device_class") in OPENING_DC]
    if not area_ids:
        return found
    place = set(place_words(tokens(text), reg))  # rangé dans la pièce, ou nommé d'après elle
    return [e for e in found if e.get("area") in area_ids or (place & ent_tokens(reg, e, states, False))]


def noun_asked(text, common):
    """Le nom qui suit « quels » ou « combien de », s'il ne désigne rien de connu : « quelles plantes sont allumées »."""
    found = re.search(r"\b(?:quel(?:le)?s?|combien (?:de|d)) (?:(?:sont|est) )?(?:(?:les|la|le|l) )?([a-z]+)", norm(text))
    word = found and found[1]
    return word if word and word not in STOP | common | GENERIC | READ_STOP and not word.startswith(("allume", "ouvert", "eteint", "ferme")) else None


# Mots des questions sur la température, l'humidité et la sécurité, qui ne sont pas des lieux
READING_WORDS = set(SEC_WORDS) | SEC_STATE | OUTSIDE | {w for ws in DC_WORDS.values() for w in ws.split()} | set(
    "degre degres dehors detecteur detecteurs capteur capteurs alarme alarmes securite etat ouvert interieur ambiance "
    "ambiante temps meteo garde rien combien".split()) - {"sol"}


def summary(reg, states):
    parts = []
    alarms = [e for e in reg["all"] if e["domain"] == "alarm_control_panel"]
    if alarms:
        def alarm(e):
            name = e["name"] if "alarme" in tokens(e["name"]) else f"Alarme {e['name']}"
            return f"{name} : {sec_state(e, states[e['entity_id']])}"

        parts.append(", ".join(alarm(e) for e in alarms))
    opened = [e for e in reg["all"] if e["domain"] == "cover" and not e["technical"]
              and states[e["entity_id"]].get("attributes", {}).get("device_class") in ("gate", "garage", "door")
              and states[e["entity_id"]].get("state") in ("open", "opening", "closing")]
    opened += [e for e in reg["all"] if e["domain"] == "binary_sensor" and not e["technical"]
              and states[e["entity_id"]].get("attributes", {}).get("device_class") in ("door", "window", "garage_door", "opening")
              and states[e["entity_id"]].get("state") == "on"]
    parts.append("Ouvert : " + (cited([e["name"] for e in opened], 5) if opened else "rien"))
    alerts = [e for e in reg["all"] if e["domain"] == "binary_sensor" and not e["technical"]
              and states[e["entity_id"]].get("attributes", {}).get("device_class") in ("smoke", "gas", "moisture", "carbon_monoxide")
              and states[e["entity_id"]].get("state") == "on"]
    if alerts:
        parts.append("ALERTE : " + ", ".join(e["name"] for e in alerts))
    lights = [e for e in reg["entities"] if e["domain"] == "light" and states.get(e["entity_id"], {}).get("state") == "on"]
    parts.append(f"Lumières allumées : {len(lights)}")
    return ". ".join(parts)


def forecast_of(forecast, now, day):
    """La prévision de ce jour, d'après sa date : certains services commencent par demain. Sans date, d'après son rang."""
    wanted = (now + timedelta(days=day)).date()
    dated = [(datetime.fromisoformat(f["datetime"].replace("Z", "+00:00")), f) for f in forecast if f.get("datetime")]
    if not dated:
        return forecast[day] if len(forecast) > day else None
    return next((f for d, f in dated if (d.astimezone(now.tzinfo) if d.tzinfo else d).date() == wanted), None)


def query_weather(text, reg, states, forecast_fn, now_fn):
    ws = [e for e in reg["all"] if e["domain"] == "weather"]
    if not ws:
        return "Je n'ai pas trouvé de service météo."
    e = ws[0]
    s = states[e["entity_id"]]
    a = s.get("attributes", {})
    nt = norm(text).split()
    now = now_fn()
    asked, lab = day_asked(text, now)
    day = asked or 0
    if asked is not None or any(w in nt for w in ("prevision", "previsions", "pleuvoir", "pluie", "semaine", "journee")):
        try:
            fc = forecast_fn(e["entity_id"])
        except Exception:  # noqa: BLE001 - une prévision indisponible ne doit pas empêcher de donner le temps actuel
            fc = []
        f = forecast_of(fc, now, day)
        if f is None and day:
            return f"Pas de prévision météo pour {lab}."
        if f is not None:
            txt = f"{(lab or "aujourd'hui").capitalize()} : {WEATHER_FR.get(f.get('condition'), f.get('condition'))}"
            if f.get("temperature") is not None:
                txt += f", max {round(f['temperature'])}°"
            if f.get("templow") is not None:
                txt += f", min {round(f['templow'])}°"
            if f.get("precipitation_probability") is not None:
                txt += f", pluie {f['precipitation_probability']} %"
            return txt
    txt = f"Météo : {WEATHER_FR.get(s.get('state'), s.get('state'))}"
    if a.get("temperature") is not None:
        txt += f", {decimal(a['temperature'])}{a.get('temperature_unit', '°C')}"
    if a.get("humidity") is not None:
        txt += f", humidité {a['humidity']} %"
    return txt


# « où est Zoé », « est-ce que Zoé est là », « Zoé est rentrée ? » : de qui parle la phrase
WHERE_IS = re.compile(r"\b(?:ou (?:est|sont|se trouvent?)|localise) (.+)")
IS_THERE = re.compile(r"^(?:.*?\b(?:est ce qu[e]?|si) )?(.+?) (?:est|sont|a|ont) ")
ANYONE = set("qui quelqu un personne personnes monde famille gens domicile appartement presence occupant occupants".split())


def someone_else(text, people):
    """Les mots qui désignent une personne que la maison ne suit pas."""
    said = " ".join(tokens(text)) + " "
    found = WHERE_IS.search(said) or IS_THERE.search(said)
    known = {t for e in people for n in [e["name"], *e.get("aliases", [])] for t in tokens(n)}
    said = found[1].split() if found else []
    if ANYONE & set(said):
        return []
    return [t for t in said
            if t not in COMMON | ARTICLES | LINK | STOP and not any(tok_match(t, k) for k in known | {"maison"})]


def query_presence(text, reg, states):
    ps = [e for e in reg["all"] if e["domain"] == "person"]
    if not ps:
        return "Je n'ai trouvé aucune personne suivie."
    qt = query_tokens(text)
    sc = [(max(score(qt, set(tokens(n))) for n in [e["name"], *e.get("aliases", [])]), e) for e in ps]
    named = [e for s, e in sc if s >= 0.9]
    sel = named or ps
    lost = " ni ".join(f"« {as_written(t, text)} »" for t in someone_else(text, ps))
    if lost:
        toks = tokens(text)
        sel = [e for e in ps if any(tok_match(t, k) for n in [e["name"], *e.get("aliases", [])] for k in tokens(n) for t in toks)]

    def where(st):
        return {**NO_STATE, "home": "à la maison", "not_home": "pas à la maison"}.get(st, st)

    return (f"Je n'ai pas trouvé {lost}." + " " * bool(sel) if lost else "") + ", ".join(f"{e['name'].split()[0]} : {where(states[e['entity_id']]['state'])}" for e in sel)


def time_reply(text, now_fn):
    d = now_fn()
    nt = norm(text).split()
    if any(w in nt for w in ("jour", "date", "combien", "mois", "annee")) and "heure" not in nt:
        return f"Nous sommes le {JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"
    return f"Il est {d.hour:02d}:{d.minute:02d}"


def todo_target(text, reg, states):
    ls = [e for e in reg["all"] if e["domain"] == "todo"]
    if not ls:
        return None
    qt = query_tokens(text)
    sc = [(score([t for t in qt if t not in ("liste", "listes")], set(tokens(e["name"]))), e) for e in ls]
    best = max(sc, key=lambda x: x[0])
    if best[0] >= 0.8:
        return best[1]
    return next((e for e in ls if re.search(r"course|shopping", norm(e["name"]))), ls[0])


# « à la liste… », « dans les courses », « aux courses » en fin de phrase : où noter, pas quoi
LIST_END = r"\s+(?:aux|(?:à|a|sur|dans|en)\s+(?:la|ma|les|mes))\s+(?:listes?|courses)\b.*$"


def todo_item_text(text):
    t = text.strip().rstrip("?!. ")
    t = re.sub(r"^(?:peux[- ]tu |tu peux |merci de |il faut )?(?:rajoute[rz]?|ajoute[rz]?|mets?|mettre|note[rz]?|inscris|inscrire|rajouter|ajouter)\s+",
               "", t, flags=re.I)
    t = re.sub(r"^(?:à|a|sur|dans|aux)\s+(?:(?:la|ma|les|mes)\s+)?(?:listes?|courses)(?:\s+(?:de|des)\s+courses)?\s*:?\s+", "", t, flags=re.I)
    t = re.sub(LIST_END, "", t, flags=re.I)
    t = re.sub(r"^(?:il faut |il faudrait |penser à |pense à |n['’]oublie pas (?:de |d['’]))?(?:de |d['’]|à )?(?:r?achet(?:er|ez|e)|r?achète)\s+", "", t, flags=re.I)
    if re.fullmatch(r"(?:la |ma )?liste(?: (?:de|des) courses)?|(?:les |mes )?courses", t, flags=re.I):
        return ""
    t = re.sub(r"^(?:du|de la|de l'|des|un|une|les|le|la|l')(?:\s+|(?<='))", "", t, flags=re.I)
    return t.strip()


def todo_list_reply(e, items_fn):
    items = [i for i in items_fn(e["entity_id"]) if i.get("status") != "completed"]
    if not items:
        return f"{e['name']} : vide"
    return f"{e['name']} : " + cited([i.get("summary", "?") for i in items], 15)


def color_data(text):
    nt = norm(text).split()
    if "blanc" in nt or "blanche" in nt:
        k = next((WHITE_K[w] for w in nt if w in WHITE_K), None)
        return {"color_temp_kelvin": k} if k else {"rgb_color": [255, 255, 255]}
    c = next((COLORS[w] for w in nt if w in COLORS), None)
    return {"rgb_color": c} if c else None


def fan_pct(text, v, step=None):
    """Vitesse en %. `v` est le nombre de la phrase, déjà séparé d'un numéro d'appareil ; `step`, le pas du ventilateur en %.

    « Vitesse 2 » est la deuxième vitesse de l'appareil, sur trois s'il ne dit pas combien il en a. L'arrondi vers le bas est
    celui de Home Assistant : 67 % serait déjà la troisième vitesse sur trois.
    """
    nt = norm(text)
    if any(w in nt.split() for w in ("fond", "max", "maximum", "maxi")):
        return 100
    if any(w in nt.split() for w in ("min", "minimum", "mini", "doucement")):
        return 20
    if v is None:
        return 66 if re.search(r"\bmoyen(ne)?\b", nt) else None
    count = round(100 / step) if step else 3
    count = count if count <= 10 else 3  # réglage continu, sans vitesses
    if "vitesse" in nt and v <= max(count, 5) and "%" not in text:
        return min(100, int(v * 100 // count))
    return int(min(v, 100))


def match_named(text, cands, reg, states):
    qt = [t for t in query_tokens(text) if t not in ("scene", "script", "routine", "ambiance", "mode", "lance", "active", "activer",
                                                       "lancer", "execute", "executer", "demarre", "demarrer", "mets", "passe")]
    if not qt:
        return []
    sc = [(score(qt, set().union(*[set(tokens(n)) for n in [e["name"]] + e.get("aliases", [])])), e) for e in cands]
    best = max((s for s, _ in sc), default=0)
    # le nom doit couvrir l'essentiel de la demande : au plus un mot de la phrase sans correspondance
    if best < 0.8 or best < len(qt) - 1 or best < 0.6 * len(qt):
        return []
    return [e for s, e in sc if s >= best - 0.05]


# ---------- alarme (écriture, générique) ----------
ARM_MODES = [  # (mots, service, bit supported_features, libellé)
    (r"nuit|night|dodo|coucher", "alarm_arm_night", 4, "nuit"),
    (r"vacances|vacation", "alarm_arm_vacation", 32, "vacances"),
    (r"presence|maison|home|partiel|partielle|perimetre|perimetrique|interieur|reste", "alarm_arm_home", 1, "présence"),
    (r"perso|personnalise|custom", "alarm_arm_custom_bypass", 16, "personnalisé"),
    (r"absence|absent|absente|pars|part|partons|sortie|away|exterieur|total|totale|tout", "alarm_arm_away", 2, "absence"),
]
STATE_ARM = {"armed_away": "absence", "armed_home": "présence", "armed_night": "nuit", "armed_vacation": "vacances",
             "armed_custom_bypass": "personnalisé"}


def alarm_named(text, panels):
    """Centrales dont le nom est entièrement retrouvé dans la phrase, sans compter les mots communs à toutes.

    Entre « Alarme étage » et « Alarme jardin », seuls « étage » et « jardin » comptent. Le reste de la phrase (verbe,
    mode, code) est sans effet. Sans nom retrouvé, ou s'il y en a plusieurs, on demande laquelle.
    """
    toks = tokens(text)
    names = {e["entity_id"]: [e["name"], *e.get("aliases", [])] for e in panels}
    shared = set.intersection(*({t for n in ns for t in tokens(n)} for ns in names.values()))
    own = {eid: [" ".join(t for t in tokens(n) if t not in shared) for n in ns] for eid, ns in names.items()}
    return [e for e in panels if any(phrase_score(n, toks) >= 0.8 for n in own[e["entity_id"]])]


def alarm_plan(text, intent, reg, states, out):
    """Armer / désarmer une centrale d'alarme exposée à Assist.

    Garde-fous : seuil 0,95 (brain), mots-clés cohérents avec l'intention, code exigé quand la centrale
    en demande un, refus si la cible est ambiguë.
    """
    t = norm(text)
    if re.search(r"\b(reveil|reveille|incendie|feu|fumee|minuteur|timer|rappel)\b", t):
        out["reason"] = "pas une alarme de sécurité"
        return out
    exp = [e for e in reg["all"] if e["domain"] == "alarm_control_panel" and e["exposed"]]
    toks = tokens(text)
    # le nom entier d'une centrale vaut le mot « alarme » : « active vigie jardin ». Un nom d'un seul mot est trop vague
    called = any(phrase_score(n, toks) >= 0.8 for e in exp for n in [e["name"], *e.get("aliases", [])] if len(tokens(n)) > 1)
    if not called and not re.search(r"\b(alarme|alarmes|surveillance|securite|protection|centrale|sirene|sirenes|arme|armer|armes|desarme|desarmer|desarmes)\b", t):
        out["reason"] = "alarme non nommée"
        return out
    neg = bool(re.search(r"\b(desarm\w*|desactiv\w*|coupe\w*|arret\w*|stop|eteins|eteindre|enleve|retire)\b", t))
    pos = bool(re.search(r"\b(arme|armer|armes|active\w*|enclenche\w*|mets|met|mettre|allume\w*|lance\w*)\b", t))
    if (intent == "alarm_arm" and neg) or (intent == "alarm_disarm" and pos and not neg):
        out["reason"] = "armer ou désarmer : demande contradictoire"
        return out
    if not exp:
        out.update(handled=True, reply="Aucune alarme exposée à Assist.")
        return out
    sel = exp if len(exp) == 1 else alarm_named(text, exp)
    if len(sel) != 1:
        out.update(handled=True, ask=True, reply="Précise : " + ", ".join(e["name"] for e in (sel or exp)[:5]) + " ?")
        return out
    e = sel[0]
    st = states.get(e["entity_id"], {})
    at = st.get("attributes", {})
    m = re.findall(r"(?<!\d)\d{4,10}(?!\d)", text)
    code = m[-1] if m else None
    data = {"code": code} if code else {}
    if intent == "alarm_disarm":
        if st.get("state") == "disarmed":
            out.update(handled=True, reply=f"{e['name']} : déjà désarmée.")
            return out
        if at.get("code_format") and not code:
            out.update(handled=True, ask=True, reply=f"Code requis : désarme {e['name']} <code>")
            return out
        out.update(handled=True, calls=[{"service": "alarm_control_panel.alarm_disarm", "entity_id": e["entity_id"], "data": data}])
        return out
    sf = int(at.get("supported_features", 0) or 0)
    mode = next((x for x in ARM_MODES if re.search(r"\b(" + x[0] + r")\b", t)), None)
    if mode is None:
        mode = next((x for x in ARM_MODES[::-1] if not sf or sf & x[2]), ARM_MODES[-1])  # absence par défaut
    elif sf and not sf & mode[2]:
        out.update(handled=True, reply=f"{e['name']} ne gère pas le mode {mode[3]}.")
        return out
    if st.get("state", "").startswith("armed"):
        out.update(handled=True, reply=f"{e['name']} : déjà armée ({STATE_ARM.get(st['state'], st['state'])}).")
        return out
    if at.get("code_format") and at.get("code_arm_required", True) and not code:
        out.update(handled=True, ask=True, reply=f"Code requis : arme {e['name']} {mode[3]} <code>")
        return out
    out.update(handled=True, calls=[{"service": f"alarm_control_panel.{mode[1]}", "entity_id": e["entity_id"], "data": data}])
    return out


# ---------- listes : cocher ----------
def todo_done_text(text):
    t = text.strip().rstrip("?!. ")
    t = re.sub(r"^(?:peux[- ]tu |tu peux |merci de )?(?:coche[rz]?|retire[rz]?|enl[eè]ve[rz]?|supprime[rz]?|barre[rz]?|j'ai (?:achet[ée]|pris|trouv[ée])|c'est fait pour)\s+",
               "", t, flags=re.I)
    t = re.sub(LIST_END, "", t, flags=re.I)
    t = re.sub(r"\s+(?:des\s+courses|de\s+(?:la|ma|mes)\s+(?:listes?|courses))\b.*$", "", t, flags=re.I)
    t = re.sub(r"^(?:du|de la|de l'|des|un|une|les|le|la|l')(?:\s+|(?<='))", "", t, flags=re.I)
    return t.strip()


def todo_find(item, items):
    q = norm(item)
    best, bs = None, 0
    for i in items:
        if i.get("status") == "completed":
            continue
        s = i.get("summary", "")
        n = norm(s)
        sc = 1.0 if n == q else (0.9 if q and (q in n or n in q) else max((tok_match(a, b) for a in q.split() for b in n.split()), default=0))
        if sc > bs:
            best, bs = s, sc
    return best if bs >= 0.8 else None


# ---------- select : choisir l'option nommée ----------
def pick_option(text, options):
    t = norm(text)
    toks = t.split()
    best, bs = None, 0
    for o in options:
        on = norm(str(o))
        ot = on.split()
        if not ot:
            continue
        if re.search(r"\b" + re.escape(on) + r"\b", t):
            sc = 2 + len(ot)
        else:
            sc = sum(max((tok_match(a, b) for b in toks), default=0) for a in ot) / len(ot)
        if sc > bs:
            best, bs = o, sc
    return best if bs >= 0.85 else None


# ---------- agenda ----------
def calendar_reply(text, reg, states, io):
    cals = [e for e in reg["all"] if e["domain"] == "calendar"]
    exp = [e for e in cals if e["exposed"]] or cals
    if not exp:
        return "Aucun agenda exposé à Assist."
    said = tokens(text)

    def called(e):
        """Le nom de l'agenda est dans la phrase, sans compter « agenda » ou « calendrier »."""
        names = (" ".join(t for t in tokens(n) if t not in ("agenda", "calendrier")) for n in [e["name"], *e.get("aliases", [])])
        return any(phrase_score(n, said) >= 0.8 for n in names)

    sel = [e for e in exp if called(e)] or exp
    t = norm(text)
    now = io.now()
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day, name = day_asked(text, now)
    if day:
        start, end, lab = day0 + timedelta(days=day), day0 + timedelta(days=day + 1), name
    elif re.search(r"\bsemaine\b", t):
        start, end, lab = now, day0 + timedelta(days=7), "7 jours"
    elif re.search(r"\b(prochain|prochaine|suivant)\b", t):
        start, end, lab = now, day0 + timedelta(days=30), None
    else:
        start, end, lab = now, day0 + timedelta(days=1), "aujourd'hui"
    res = io.calendar_events([e["entity_id"] for e in sel], start.isoformat(), end.isoformat())
    evs = []
    for v in res.values():
        for ev in (v or {}).get("events", []):
            evs.append((ev.get("start", ""), ev.get("summary", "?")))
    evs.sort()
    if lab is None:
        evs = evs[:1]
    if not evs:
        return f"Rien de prévu ({lab})." if lab else "Rien de prévu dans les 30 jours."

    def fmt(st):
        if len(st) <= 10:
            return st[8:10] + "/" + st[5:7]
        return (st[8:10] + "/" + st[5:7] + " " if lab in ("7 jours", None) else "") + st[11:16]

    return cited([f"{fmt(a)} {b}" for a, b in evs], 6, "; ")
