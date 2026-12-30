"""Les réponses : lire une valeur, dire l'état d'un appareil, énumérer ce qui est allumé ou ouvert."""
from . import readers as R
from .request import missing_words, not_found, unreadable, with_lost
from .unknown import COMMON, as_written
from .words import TYPE_OF, norm, tok_match, tokens

STATE_FR = {"locked": "verrouillé", "unlocked": "déverrouillé", "jammed": "bloqué", "recording": "enregistre", "streaming": "en direct",
            "on": "allumé", "off": "éteint", "open": "ouvert", "closed": "fermé", "opening": "en ouverture", "closing": "en fermeture",
            "playing": "en lecture", "paused": "en pause", "idle": "inactif", "standby": "en veille", "docked": "à la base", "cleaning": "en nettoyage", "mowing": "en tonte",
            "returning": "retour à la base", "heat": "chauffage", "cool": "froid", "dry": "déshumidification", "fan_only": "ventilation", "auto": "auto",
            "unavailable": "indisponible", "unknown": "inconnu"}
ON_STATES = {"on", "open", "opening", "playing", "paused", "idle", "cleaning", "mowing", "heat", "cool", "dry", "fan_only", "auto", "heat_cool"}
DEAD = ("unavailable", "unknown", None)
LIST_WORDS = {"quel", "quels", "quelle", "quelles", "liste", "lesquels", "lesquelles", "donne", "combien"}


def _todo_list(q):
    target = R.todo_target(q.text, q.reg, q.states)
    return R.todo_list_reply(target, q.io.todo_items) if target else "Aucune liste exposée à Assist."


# Les questions que le modèle reconnaît, et ce qui y répond
READINGS = {
    "help": lambda q: R.HELP,
    "time": lambda q: R.time_reply(q.text, q.io.now),
    "query_temperature": lambda q: R.climate_or_sensor(q.text, q.intent, q.reg, q.states),
    "query_humidity": lambda q: R.climate_or_sensor(q.text, q.intent, q.reg, q.states),
    "query_sensor": lambda q: R.query_sensor(q.text, q.reg, q.states),
    "query_security": lambda q: R.query_security(q.text, q.reg, q.states),
    "summary": lambda q: R.summary(q.reg, q.states),
    "query_weather": lambda q: R.query_weather(q.text, q.reg, q.states, q.io.forecast, q.io.now),
    "query_presence": lambda q: R.query_presence(q.text, q.reg, q.states),
    "calendar_query": lambda q: R.calendar_reply(q.text, q.reg, q.states, q.io),
    "todo_list": _todo_list,
}
NEEDS_IO = {"time", "query_weather", "calendar_query", "todo_list"}


def read(q):
    """Répond à une question par une lecture."""
    reply = None
    if q.io or q.intent not in NEEDS_IO:
        try:
            reply = READINGS[q.intent](q)
        except Exception as ex:  # noqa: BLE001 - une lecture qui échoue ne doit pas casser le service
            return q.refuse(unreadable(ex))
    if reply is None:
        return q.refuse("rien trouvé à lire")
    return q.say(with_lost(q, reply) if q.intent in ("query_temperature", "query_humidity", "query_security") else reply)


def _state_text(q, e):
    state = q.states.get(e["entity_id"], {}).get("state", "unknown")
    attrs = q.attributes(e)
    text = STATE_FR.get(state, state)
    if e["domain"] == "cover" and state == "open" and attrs.get("current_position") is not None:
        text += f" à {attrs['current_position']} %"
    if e["domain"] == "light" and state == "on" and attrs.get("brightness"):
        text += f" à {round(attrs['brightness'] / 2.55)} %"
    return f"{e['name']} : {text}"


def describe(q, r, ents):
    """« Le volet du salon est ouvert ? »"""
    if not r["by_name"] and not r["types"]:  # pièce seule, sans appareil ni type : trop vague, on ne devine pas
        return q.refuse("appareil non précisé")
    parts = [_state_text(q, e) for e in ents[:6]]
    parts[-1] += R.others(len(ents), 6, ", ")
    missing = missing_words(q, r, ents, question=True)
    if missing:  # dire ce qui manque, et ne donner l'état que s'il n'y a qu'un appareil possible
        parts = [not_found(missing).rstrip("."), *(parts if len(ents) == 1 else [])]
    return q.say(". ".join(parts))


def list_states(q, r, ents):
    """« Quelles lampes sont allumées ? », « tout est fermé ? ». Rend None si aucun appareil ne correspond."""
    toks = tokens(q.text)
    want_on = q.intent == "list_on"
    asks_list = bool(LIST_WORDS & set(toks))
    unnamed = not r["types"] and not r["by_name"]  # « tout est fermé ? » : ni type ni appareil
    asked = f"{q.text} serrure" if unnamed and R.asks_locked(q.text) else q.text
    openings = R.list_openings(asked, want_on, asks_list, q.reg, q.states)
    only_open = False  # la question ne porte que sur ce qui s'ouvre
    if unnamed and not openings and R.asks_open(q.text):
        only_open = not R.asks_lit(q.text)
        ents = [e for e in ents if not only_open or e["domain"] == "cover"] + R.open_sensors(q.text, r["areas"], q.reg, q.states)
    q.out["entities"] = [e["entity_id"] for e in ents]
    if openings and not {"cover", "light", "switch"} & {TYPE_OF.get(t) for t in toks if t not in R.OPENINGS}:
        return q.say(openings, entities=[])
    if unnamed and (noun := R.noun_asked(q.text, COMMON)):
        return q.say(not_found([as_written(noun, q.text)]), entities=[])
    if not ents:
        return q.say(R.not_found(["porte", "fenêtre", "volet"])) if only_open else None
    missing = [w for w in missing_words(q, r, ents, question=True)
               if not any(tok_match(norm(w), n) for e in ents for n in tokens(e["name"]))]
    if missing:
        return q.say(not_found(missing), entities=[])

    known = [e for e in ents if q.state(e) not in DEAD]
    match = [e for e in known if (q.state(e) in ON_STATES) == want_on]
    lit, off = ("ouvert", "fermé") if only_open else ("allumé ou ouvert", "éteint ou fermé")
    if want_on or asks_list:
        reply = ", ".join(e["name"] for e in match) if match else f"Aucun appareil {lit if want_on else off}."
        if match and "combien" in toks:
            reply = f"{len(match)} : {reply}"
    else:  # « tout est éteint ? » : répondre par ce qui reste allumé
        still = [e["name"] for e in known if e not in match]
        reply = f"Non, encore {lit} : {', '.join(still)}" if still else f"Oui, tout est {off}."
    if only_open:
        if dead := [e["name"] for e in ents if not R.alive(q.states, e)]:
            reply = "Rien d'ouvert parmi ceux qui répondent." if reply.startswith("Oui") else reply
            reply = f"{reply.rstrip('.')}. Indisponible{'s' * (len(dead) > 1)} : {', '.join(dead)}"
        reply = with_lost(q, reply)  # « tout est fermé dans la véranda ? »
    if openings:  # « les volets et les fenêtres »
        reply = f"{reply.rstrip('.')}. {openings}"
    return q.say(reply)
