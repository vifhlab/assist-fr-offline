"""La phrase qui dit ce que l'intégration fait : « Je ferme le volet du salon. »

Elle est écrite d'après les appels envoyés, pas d'après la phrase reçue : une erreur de compréhension s'entend tout de suite.
"""
from .readers import COLORS
from .resolver import norm

# Premiers mots des noms d'appareils, pour l'article. Un nom qui commence autrement (« Ficus ») est dit tel quel.
MASCULINE = set(
    "volet store rideau portail portillon garage velux plafonnier spot lustre lampadaire projecteur ruban bandeau eclairage neon "
    "ventilateur ventilo purificateur humidificateur deshumidificateur extracteur thermostat radiateur chauffage convecteur poele climatiseur "
    "aspirateur robot verrou interrupteur bouton relais robinet arrosage chauffe ballon four frigo refrigerateur congelateur lave seche "
    "ampli televiseur lecteur ecran haut reveil mode programme scenario seuil reglage".split())
FEMININE = set(
    "lampe lumiere ampoule applique veilleuse guirlande suspension led prise multiprise clim climatisation pac chaudiere pompe hotte vmc "
    "tele television tv sonnette enceinte radio chaine barre box console sirene alarme centrale camera serrure porte fenetre baie persienne banne "
    "vanne electrovanne cafetiere bouilloire machine tondeuse liste scene automatisation routine cheminee cave limite vitesse temperature".split())
ASPIRATED = {"hotte", "haut"}  # pas « l'hotte »

COLOR_NAMES = {"dore": "doré", "or": "doré"}
WHITES = {2700: "blanc chaud", 6500: "blanc froid", 4000: "blanc neutre", 5500: "blanc lumière du jour"}
HVAC = {"heat": "chauffage", "cool": "froid", "auto": "automatique", "heat_cool": "automatique", "dry": "déshumidification", "fan_only": "ventilation"}
ARMED = {"away": "absence", "home": "présence", "night": "nuit", "vacation": "vacances", "custom_bypass": "personnalisé"}
MANY = 4  # au-delà, les noms sont comptés et non cités

# Phrase de chaque action. {x} : les appareils ; {de x} : « du volet », « de la lampe » ; {« x »} : entre guillemets si le nom n'a pas d'article ; {base} : sa base ou leur base.
SAID = {
    "turn_on": "J'allume {x}", "turn_off": "J'éteins {x}",
    "input_boolean.turn_on": "J'active {x}", "input_boolean.turn_off": "Je désactive {x}",
    "automation.turn_on": "J'active {x}", "automation.turn_off": "Je désactive {x}",
    "scene.turn_on": "Je lance {x}", "script.turn_on": "Je lance {x}",
    "siren.turn_on": "Je déclenche {x}", "siren.turn_off": "J'arrête {x}",
    "cover.open_cover": "J'ouvre {x}", "cover.close_cover": "Je ferme {x}", "cover.stop_cover": "J'arrête {x}",
    "valve.open_valve": "J'ouvre {x}", "valve.close_valve": "Je ferme {x}",
    "lock.lock": "Je verrouille {x}", "lock.unlock": "Je déverrouille {x}", "lock.open": "J'ouvre {x}",
    "vacuum.start": "Je lance {x}", "vacuum.return_to_base": "Je renvoie {x} à {base}",
    "lawn_mower.start_mowing": "Je lance {x}", "lawn_mower.dock": "Je renvoie {x} à {base}",
    "media_player.media_pause": "Je mets {x} en pause", "media_player.media_play": "Je relance la lecture sur {x}",
    "media_player.media_next_track": "Je passe au suivant sur {x}", "media_player.media_previous_track": "Je reviens au précédent sur {x}",
    "media_player.volume_up": "Je monte le son {de x}", "media_player.volume_down": "Je baisse le son {de x}",
    "alarm_control_panel.alarm_disarm": "Je désarme {x}",
}


def _number(value):
    return f"{value:g}".replace(".", ",")


def _color(data):
    if (kelvin := data.get("color_temp_kelvin")) is not None:
        return WHITES.get(kelvin, "blanc")
    rgb = list(data["rgb_color"])
    word = next((w for w, c in COLORS.items() if c == rgb), "blanc")
    return COLOR_NAMES.get(word, word)


def _pattern(service, data):
    """La phrase d'un appel, avec sa valeur, ou None si l'action n'est pas connue."""
    domain, action = service.split(".")
    if service == "light.turn_on" and data:
        if "rgb_color" in data or "color_temp_kelvin" in data:
            return f"Je mets {{x}} en {_color(data)}"
        if (pct := data.get("brightness_pct")) is not None:
            return f"Je règle {{x}} à {pct} %"
        if (change := data.get("brightness_step_pct")) is not None:
            return f"{'Je monte' if change > 0 else 'Je baisse'} de {abs(change)} % la luminosité {{de x}}"
    if service == "cover.set_cover_position":
        return {0: "Je ferme {x}", 100: "J'ouvre {x}"}.get(data["position"], f"Je mets {{x}} à {data['position']} %")
    if service == "fan.set_percentage":
        return f"Je règle {{x}} à {data['percentage']} %" if data["percentage"] else "J'éteins {x}"
    if service == "climate.set_temperature":
        return f"Je règle {{x}} sur {_number(data['temperature'])} °C"
    if service == "climate.set_hvac_mode":
        mode = data["hvac_mode"]
        return "J'éteins {x}" if mode == "off" else f"Je passe {{x}} en mode {HVAC.get(mode, mode)}"
    if service == "media_player.volume_set":
        return f"Je règle le son {{de x}} à {round(data['volume_level'] * 100)} %"
    if service == "media_player.volume_mute":
        return "Je coupe le son {de x}" if data["is_volume_muted"] else "Je remets le son {de x}"
    if action == "press":
        return "J'appuie sur {« x »}"
    if action == "select_option":
        return f"Je mets {{x}} sur « {data['option']} »"
    if action == "set_value":
        return f"Je règle {{x}} sur {_number(data['value'])}"
    if service == "todo.add_item":
        return f"J'ajoute « {data['item']} » à {{x}}"
    if service == "todo.update_item":
        return f"Je coche « {data['item']} » dans {{x}}"
    if domain == "alarm_control_panel" and action.startswith("alarm_arm_"):
        return f"J'arme {{x}} en mode {ARMED.get(action.removeprefix('alarm_arm_'), action)}"
    return SAID.get(service) or SAID.get(action)


def with_article(name):
    """« Lampe du salon » devient « la lampe du salon », « Ficus » reste « Ficus »."""
    word = name.split()[0] if name.split() else ""
    key = (norm(word).split() or [""])[0]
    one = key if key in MASCULINE | FEMININE else key[:-1] if key.endswith("s") and key[:-1] in MASCULINE | FEMININE else None
    if one is None:
        return name
    rest = name if len(word) > 1 and word.isupper() else name[0].lower() + name[1:]
    if one != key:
        return f"les {rest}"
    if key[0] in "aeiouyh" and key not in ASPIRATED:
        return f"l'{rest}"
    return f"{'le' if key in MASCULINE else 'la'} {rest}"


def quoted(name):
    """« la sonnette », mais « Redémarrer l'imprimante » entre guillemets, pour ne pas lire le nom comme un ordre."""
    said = with_article(name)
    return f"« {name} »" if said == name else said


def of(name):
    """« du volet », « de la lampe », « d'Iris »."""
    said = with_article(name)
    for article, short in (("le ", "du "), ("les ", "des ")):
        if said != name and said.startswith(article):
            return short + said[len(article):]
    vowel = norm(said)[:1] in set("aeiouy") and not said[:2] == "l'"
    return f"d'{said}" if vowel else f"de {said}"


def _listing(names, word):
    said = [word(n) for n in names[:MANY]]
    left = len(names) - MANY
    if left > 0:
        return ", ".join(said) + f" et {left} autre{'s' if left > 1 else ''}"
    return " et ".join(filter(None, [", ".join(said[:-1]), said[-1]]))


def say(calls, names):
    """Ce que font ces appels, en une phrase : « J'éteins la lampe et je ferme le volet. » `names` : le nom de chaque entité."""
    groups = {}
    for call in calls:
        name = names.get(call["entity_id"], call["entity_id"])
        pattern = _pattern(call["service"], call["data"]) or "C'est fait pour {x}"
        if name not in (group := groups.setdefault(pattern, [])):
            group.append(name)
    parts = []
    for pattern, group in groups.items():
        base = "sa base" if len(group) == 1 else "leur base"
        for mark, word in (("{x}", with_article), ("{de x}", of), ("{« x »}", quoted)):
            pattern = pattern.replace(mark, _listing(group, word))
        parts.append(pattern.replace("{base}", base))
    parts[1:] = [p[0].lower() + p[1:] for p in parts[1:]]
    return " et ".join(filter(None, [", ".join(parts[:-1]), parts[-1]])) + "."
