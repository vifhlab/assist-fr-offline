"""Les commandes : de l'intention et des appareils trouvés aux appels de Home Assistant."""
import re

from . import readers as R
from .request import call_of, confirm_question, finish, is_sensitive, listing, missing_words, not_found, unreadable
from .resolver import hvac_mode, resolve
from .words import name_words, norm, tokens

ACTION_SERVICE = {
    "turn_on": {"light": "light.turn_on", "switch": "switch.turn_on", "fan": "fan.turn_on", "media_player": "media_player.turn_on", "climate": "climate.turn_on"},
    "turn_off": {"light": "light.turn_off", "switch": "switch.turn_off", "fan": "fan.turn_off", "media_player": "media_player.turn_off", "climate": "climate.turn_off"},
    "open": {"cover": "cover.open_cover"}, "close": {"cover": "cover.close_cover"}, "stop": {"cover": "cover.stop_cover"},
    "set_position": {"cover": "cover.set_cover_position", "light": "light.turn_on"},
    "set_brightness": {"light": "light.turn_on", "cover": "cover.set_cover_position"},
    "increase": {"light": "light.turn_on", "media_player": "media_player.volume_up", "cover": "cover.open_cover", "climate": "climate.set_temperature"},
    "decrease": {"light": "light.turn_on", "media_player": "media_player.volume_down", "cover": "cover.close_cover", "climate": "climate.set_temperature"},
    "set_temperature": {"climate": "climate.set_temperature"},
    "set_mode": {"climate": "climate.set_hvac_mode", "select": "select.select_option", "input_select": "input_select.select_option"},
    "vacuum_start": {"vacuum": "vacuum.start"}, "vacuum_dock": {"vacuum": "vacuum.return_to_base"},
    "media_pause": {"media_player": "media_player.media_pause"}, "media_resume": {"media_player": "media_player.media_play"},
    "media_next": {"media_player": "media_player.media_next_track"}, "media_previous": {"media_player": "media_player.media_previous_track"},
    "set_volume": {"media_player": "media_player.volume_set"},
    "valve_open": {"valve": "valve.open_valve"}, "valve_close": {"valve": "valve.close_valve"},
    "mower_start": {"lawn_mower": "lawn_mower.start_mowing"}, "mower_dock": {"lawn_mower": "lawn_mower.dock"},
    "press_button": {"button": "button.press", "input_button": "input_button.press"},
    "select_option": {"select": "select.select_option", "input_select": "input_select.select_option", "climate": "climate.set_hvac_mode"},
    "set_number": {"number": "number.set_value", "input_number": "input_number.set_value"},
    "automation_on": {"automation": "automation.turn_on"}, "automation_off": {"automation": "automation.turn_off"},
    "lock": {"lock": "lock.lock"}, "unlock": {"lock": "lock.unlock"},
}
ACTION_SERVICE["open"]["lock"] = "lock.unlock"
ACTION_SERVICE["close"]["lock"] = "lock.lock"
for _i in ("turn_on", "turn_off"):
    for _d in ("camera", "siren", "input_boolean"):
        ACTION_SERVICE[_i][_d] = f"{_d}.{_i}"

# Un réglage dit en mots, et sa valeur en %
LEVELS = [(re.compile(rf"\b(?:{words})\b"), pct) for words, pct in (
    (r"moitie|milieu|mi hauteur|mi course", 50), (r"entrouv\w*|un peu", 30), (r"fond|max|maxi|maximum|maximale?", 100), (r"mini|minimum|minimale?", 1))]


def without_names(text, things):
    """La phrase sans les mots du nom des appareils et des pièces : dans « la lampe du fond », « fond » n'est pas un réglage.

    Un mot qui suit « à », « au » ou « en » est gardé : « la lampe du fond à fond ».
    """
    own = name_words(things)
    toks = tokens(text)
    return " ".join(t for i, t in enumerate(toks) if t not in own or (i and toks[i - 1] in ("a", "au", "en")))


def step(domain, service, value, before, sign, attrs):
    """Monter ou baisser : « de 2 degrés » change d'autant, « à 20 » vise cette valeur, sans nombre on fait un pas.

    Rend (service, données), ou None si la demande n'a pas de sens pour cet appareil.
    """
    if value is not None and before not in ("a", "de", "d"):
        value = None  # « dans 10 », « les 2 » : ce nombre ne dit pas de combien
    target = value is not None and before == "a"
    if domain == "climate":
        now = attrs.get("temperature")
        if target:
            return service, {"temperature": value}
        if now is None or (value or 0) > 10:
            return None
        return service, {"temperature": now + sign * (1 if value is None else value)}
    if value is not None and value > 100:
        return None
    if domain == "light":
        if target:
            return service, {"brightness_pct": int(value)}
        return service, {"brightness_step_pct": sign * (20 if value is None else int(value))}
    if value is None:
        return service, {}
    key, scale = ("current_position", 1) if domain == "cover" else ("volume_level", 100)
    if not target:
        now = attrs.get(key)
        if now is None:
            return service, {}
        value = min(100, max(0, now * scale + sign * value))
    if domain == "cover":
        return "cover.set_cover_position", {"position": int(value)}
    return "media_player.volume_set", {"volume_level": round(value / 100, 2)}

# Intentions que le résolveur ne connaît pas : le domaine visé, et l'intention qui désigne les mêmes appareils
LIKE = {"set_color": ("light", "turn_on"), "set_fan_speed": ("fan", "turn_on"),
        "media_mute": ("media_player", "media_pause"), "media_unmute": ("media_player", "media_pause")}


class NeedsDetail(Exception):
    """Il manque une information pour commander un appareil : la question à poser."""


def _said(q, r, ents):
    """La phrase sans les noms des appareils et des pièces trouvés."""
    return without_names(q.text, [*ents, *(a for a in q.reg["areas"] if a["id"] in r["areas"])])


# --- Listes, scènes et alarmes ------------------------------------------------------------------------------


def alarm(q):
    out = R.alarm_plan(q.text, q.intent, q.reg, q.states, q.out)
    if out.get("calls"):
        out["confirm_question"] = confirm_question(out["calls"], q.reg, q.states)
    return out


def todo_add(q):
    target = R.todo_target(q.text, q.reg, q.states)
    item = R.todo_item_text(q.text)
    if not target:
        return q.say("Aucune liste exposée à Assist.")
    if not item:
        return q.refuse("élément non compris")
    if not re.search(r"\b(liste|listes|course|courses|note|noter|ajoute|ajouter|rajoute|rajouter|achete|acheter)\b", norm(q.text)):
        return q.refuse("liste non précisée")
    return q.call(call_of("todo.add_item", target, {"item": item}))


def todo_complete(q):
    target = R.todo_target(q.text, q.reg, q.states)
    item = R.todo_done_text(q.text)
    if not target:
        return q.say("Aucune liste exposée à Assist.")
    if not item or not q.io:
        return q.refuse("élément non compris")
    try:
        items = q.io.todo_items(target["entity_id"])
    except Exception as ex:  # noqa: BLE001 - une liste qui ne répond pas ne doit pas laisser sans réponse
        return q.refuse(unreadable(ex))
    found = R.todo_find(item, items)
    if not found:
        return q.say(f"{item} : pas dans {target['name']}.")
    return q.call(call_of("todo.update_item", target, {"item": found, "status": "completed"}))


def activate(q):
    """Lance une scène ou un script."""
    found = R.match_named(q.text, [e for e in q.reg["all"] if e["domain"] in ("scene", "script") and e["exposed"]], q.reg, q.states)
    if not found:
        return q.refuse("scène ou script introuvable")
    if len(found) > 1:
        q.refuse("plusieurs scènes possibles")
        return q.ask("Précise : " + listing(e["name"] for e in found) + " ?")
    return q.call(call_of(f"{found[0]['domain']}.turn_on", found[0]))


# --- Couleur, vitesse d'un ventilateur, son coupé ----------------------------------------------------------


def adjust(q):
    domain, like = LIKE[q.intent]
    r = resolve(q.text, like, q.reg, q.states)
    ents = [e for e in q.reg["entities"] if e["entity_id"] in r["entities"] and e["domain"] == domain]
    if not ents:
        return q.refuse("aucun appareil trouvé")
    missing = missing_words(q, r, ents)
    if len(ents) > 1:
        if missing:
            return finish(q, [], ents, missing)
        if not r["by_name"] and not (domain == "light" and (r["plural"] or r["areas"])):
            return q.ask("Précise : " + listing(e["name"] for e in ents) + " ?")
    said = _said(q, r, ents)
    if q.intent == "set_color":
        data = R.color_data(said) or R.color_data(q.text)
        if not data:
            return q.refuse("couleur non comprise")
        calls = [call_of("light.turn_on", e, data) for e in ents]
    elif q.intent == "set_fan_speed":
        speeds = [R.fan_pct(said, r["value"], q.attributes(e).get("percentage_step")) for e in ents]
        if None in speeds:
            return q.refuse("vitesse non comprise")
        calls = [call_of("fan.set_percentage", e, {"percentage": pct}) for e, pct in zip(ents, speeds, strict=True)]
    else:
        calls = [call_of("media_player.volume_mute", e, {"is_volume_muted": q.intent == "media_mute"}) for e in ents]
    q.out["entities"] = [e["entity_id"] for e in ents]
    return finish(q, calls, ents, missing)


# --- Tout le reste : allumer, ouvrir, régler ---------------------------------------------------------------


def _level(q, r, said, domain):
    """Une position ou une luminosité en %, ou None si la phrase n'en donne pas de possible."""
    pct = r["value"] if r["value"] is not None else next((level for words, level in LEVELS if words.search(said)), None)
    if pct is None or not 0 <= pct <= 100:
        return None
    if domain != "cover":
        return {"brightness_pct": int(pct)}
    if re.search(r"\b(luminosite|lux|lumiere|lumieres|lampe|lampes)\b", norm(q.text)):
        return None
    return {"position": int(pct)}


def _unlock(q, e, attrs):
    """Déverrouille, ou actionne la gâche si on demande d'ouvrir et que la serrure en a une."""
    service = "lock.open" if q.intent == "open" and int(attrs.get("supported_features", 0) or 0) & 1 else "lock.unlock"
    if not attrs.get("code_format"):
        return service, {}
    codes = re.findall(r"(?<!\d)(\d{4,10})(?!\d)", q.text)
    if not codes:
        raise NeedsDetail(f"Code requis : déverrouille {e['name']} <code>")
    return service, {"code": codes[-1]}


def _switch_climate(q, e, service, attrs):
    """Allume ou éteint une clim. Toutes ne savent pas le faire sans qu'on leur donne un mode."""
    needed = 128 if q.intent == "turn_on" else 256
    if int(attrs.get("supported_features", 0) or 0) & needed:
        return service, {}
    if q.intent == "turn_off":
        return "climate.set_hvac_mode", {"hvac_mode": "off"}
    raise NeedsDetail(f"Précise le mode pour {e['name']} : chauffage, froid, auto ?")


def order(q, intent, r, said, e):
    """L'ordre pour un appareil : (service, données), ou None si la demande n'a pas de sens pour lui."""
    domain, value, attrs = e["domain"], r["value"], q.attributes(e)
    service = ACTION_SERVICE.get(intent, {}).get(domain)
    if not service:
        return None
    data = {}
    if service == "lock.unlock":
        return _unlock(q, e, attrs)
    if intent in ("set_position", "set_brightness"):
        data = _level(q, r, said, domain)
    elif intent in ("increase", "decrease"):
        return step(domain, service, value, r["value_after"], 1 if intent == "increase" else -1, attrs)
    elif intent == "set_temperature":
        data = None if value is None else {"temperature": value}
    elif domain in ("select", "input_select"):  # select_option ou set_mode sur un sélecteur
        option = R.pick_option(q.text, attrs.get("options") or [])
        data = {"option": option} if option else None
    elif intent in ("set_mode", "select_option"):  # mode de clim
        mode = hvac_mode(q.text)
        data = {"hvac_mode": mode} if mode else None
    elif domain == "climate":
        return _switch_climate(q, e, service, attrs)
    elif intent == "set_number":
        low, high = attrs.get("min"), attrs.get("max")
        possible = value is not None and (low is None or value >= low) and (high is None or value <= high)
        data = {"value": value} if possible else None
    elif intent == "set_volume":
        data = None if value is None else {"volume_level": round(min(value, 100) / 100, 2)}
    return None if data is None else (service, data)


def _is_group(q, r, ents):
    """Vrai si la phrase peut viser tous ces appareils à la fois, sans les nommer : lumières et volets, au pluriel ou par pièce."""
    if not (r["plural"] or r["areas"]) or any(e["domain"] not in ("light", "cover") for e in ents):
        return False
    # « le salon à 30 % » ne dit pas s'il s'agit des lampes ou des volets
    return bool(r["types"]) or q.intent == "set_brightness" or len({e["domain"] for e in ents}) == 1


def _label(e):
    """Le nom, avec un alias s'il en a un : de quoi répondre à « Précise »."""
    alias = next((a for a in e.get("aliases", []) if norm(a) != norm(e["name"])), None)
    return f"{e['name']} ({alias})" if alias else e["name"]


def act(q, r, ents):
    """Commande les appareils trouvés, ou demande lesquels."""
    missing = missing_words(q, r, ents)
    if len(ents) > 1:
        if missing:
            return finish(q, [], ents, missing)
        if not r["by_name"] and not _is_group(q, r, ents):
            return q.ask("Précise : " + listing(_label(e) for e in ents) + " ?")
    intent = q.intent
    if intent == "vacuum_start" and re.search(r"\b(base|accueil|dock|station|recharge|recharger)\b", norm(q.text)):
        intent = "vacuum_dock"
    if intent == "set_brightness":  # les lumières d'abord, pas les volets
        ents = [e for e in ents if e["domain"] == "light"] or ents
    said = _said(q, r, ents)
    calls = []
    for e in ents:
        try:
            found = order(q, intent, r, said, e)
        except NeedsDetail as question:
            if missing:
                return q.ask(f"{not_found(missing)} Précise : {e['name']} ?", unknown=missing)
            return q.ask(str(question))
        if found:
            calls.append(call_of(found[0], e, found[1]))
    if not calls:
        return q.refuse("action impossible pour ces appareils")
    # sécurité : pilotable, mais seulement si le modèle est très sûr (même seuil que l'alarme)
    if any(is_sensitive(c, q.states) for c in calls):
        if q.unclear_opening:
            return q.refuse("action de sécurité sans verbe clair")
        if q.confidence < max(q.threshold, 0.95):
            return q.refuse(f"action de sécurité, pas assez sûr ({round(q.confidence * 100)} %)")
    return finish(q, calls, ents, missing)
