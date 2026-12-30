"""Cœur : classifieur d'intentions + résolveur + plan d'action ou réponse en français.

Ne contient aucune donnée personnelle : le registre vient de Home Assistant à l'exécution.
Ce module ne dépend pas de Home Assistant ; il reçoit le registre, les états et un objet `io`
pour les lectures (heure, météo, listes, agendas), et rend un plan que l'appelant exécute.
"""
import re

from . import readers as R
from .double import settings, two_actions
from .later import for_later
from .resolver import INTENT_DOMAINS, KIND_OF, STOP, TYPE_OF, find_areas, find_places, floor_tokens, floor_words, hvac_mode, norm, resolve, tok_match, tokens
from .speech import say
from .unknown import COMMON, as_written, lost_places, unknown_words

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
ALARM = {"alarm_arm", "alarm_disarm"}
SAFE = {"query_state", "list_on", "list_off", "query_temperature", "query_humidity", "time", "help", "query_sensor", "query_security",
        "summary", "query_weather", "todo_list", "query_presence", "calendar_query"}
READ_ONLY = ("help", "time", "query_temperature", "query_humidity", "query_sensor", "query_security", "summary",
             "query_weather", "query_presence", "todo_list", "calendar_query")
STATE_FR = {"locked": "verrouillé", "unlocked": "déverrouillé", "jammed": "bloqué", "recording": "enregistre", "streaming": "en direct",
            "on": "allumé", "off": "éteint", "open": "ouvert", "closed": "fermé", "opening": "en ouverture", "closing": "en fermeture",
            "playing": "en lecture", "paused": "en pause", "idle": "inactif", "standby": "en veille", "docked": "à la base", "cleaning": "en nettoyage", "mowing": "en tonte",
            "returning": "retour à la base", "heat": "chauffage", "cool": "froid", "dry": "déshumidification", "fan_only": "ventilation", "auto": "auto",
            "unavailable": "indisponible", "unknown": "inconnu"}
ON_STATES = {"on", "open", "opening", "playing", "paused", "idle", "cleaning", "mowing", "heat", "cool", "dry", "fan_only", "auto", "heat_cool"}
SECURITY_VERBS = {
    "alarm_arm": r"arme|armer|armes|active|activer|mets|met|mettre|enclenche|enclencher|lance|allume|on|passe|passer|remets|remettre|"
                 r"absent|absence|nuit|partiel|partielle|vacances|total|totale|presence",
    "alarm_disarm": r"desarme|desarmer|desactive|desactiver|coupe|couper|arrete|arreter|stop|off|eteins|eteindre|sors|sortir|enleve|retire",
    "unlock": r"deverrouille|deverrouiller|ouvre|ouvrir|debloque|debloquer|deverrouilles",
    "open": r"ouvre|ouvrir|ouvres|monte|lance|deverrouille|debloque|leve",
}


NO_PLACE = {"vacuum_start", "vacuum_dock", "mower_start", "mower_dock"}  # la pièce citée = où nettoyer ou tondre


def is_sensitive(call, states):
    """Action à ne pas faire par erreur : ouvrir un accès, toucher à l'alarme, couper une caméra, lancer une sirène."""
    if call["service"].startswith("alarm_control_panel."):
        return True
    if call["service"] in ("lock.unlock", "lock.open", "camera.turn_off", "siren.turn_on"):
        return True
    device_class = states.get(call["entity_id"], {}).get("attributes", {}).get("device_class")
    return call["service"] in ("cover.open_cover", "cover.set_cover_position") and device_class in ("gate", "garage", "door")


def confirm_question(calls, reg, states):
    """Question à poser avant une action sensible, ou None. Elle nomme l'action et l'appareil."""
    asked = [c for c in calls if is_sensitive(c, states)]
    if not asked:
        return None
    others = len(calls) - len(asked)
    more = f", avec {others} autre{'s' if others > 1 else ''} appareil{'s' if others > 1 else ''}" if others else ""
    return say(asked, {e["entity_id"]: e["name"] for e in reg["all"]})[:-1] + more + " : tu confirmes ?"


def missing_words(text, intent, r, ents, reg, states, question=False):
    """Mots de la commande qui désignent un appareil ou un lieu introuvable, écrits comme dans la phrase."""
    if intent in NO_PLACE or not ents:
        return []
    areas = [a for a in reg["areas"] if a["id"] in r["areas"]]
    if r["by_name"]:
        # reconnu par un mot qui lui est propre (« lampe Pistache ») : c'est bien lui, le reste de la phrase importe peu
        toks = tokens(text)

        def distinct(e):
            own = {t for n in [e["name"], *e.get("aliases", [])] for t in tokens(n) if t not in STOP and t not in TYPE_OF}
            return any(tok_match(o, t) for o in own for t in toks)

        if all(distinct(e) for e in ents):
            return [r["floor_aside"]] if r["floor_aside"] and r["floor_aside"] not in ("bas", "haut") else []
    other = []
    if r["other_kind"]:  # « éteins la télé » et rien d'autre qu'une enceinte
        domains = {e["domain"] for e in ents}
        other = [w for w in tokens(text) if KIND_OF.get(w, ("",))[0] in domains]
    extra = {t for e in ents for o in states.get(e["entity_id"], {}).get("attributes", {}).get("options") or [] for t in tokens(str(o))}
    kinds = {states.get(e["entity_id"], {}).get("attributes", {}).get("device_class") for e in ents}
    if kinds <= {"gate", "garage"}:
        extra |= {"portail", "portails"} | ({"garage"} if kinds == {"garage"} else set())
    if intent == "set_color":
        extra |= set(R.COLORS) | set(R.WHITE_K)
    words = [as_written(w, text) for w in other + unknown_words(text, ents, areas, extra, question, r["hints"])]
    if r["floor_aside"] and not all(r["floor_aside"] in tokens(e["name"]) for e in ents) and not any(set(floor_tokens(tokens(w))) & set(floor_tokens(tokens(r["floor_aside"]))) for w in words):
        words.append(r["floor_aside"])
    return list(dict.fromkeys(words))


def listing(names):
    """Cinq noms au plus, en disant combien il en reste."""
    names = list(names)
    more = len(names) - 5
    return ", ".join(names[:5]) + (f" ou {more} autre{'s' if more > 1 else ''}" if more > 0 else "")


def not_found(words):
    return "Je n'ai pas trouvé " + ", ".join(f"« {w} »" for w in words[:3]) + "."


def unreadable(ex):
    return f"lecture impossible : {str(ex) or type(ex).__name__}"


def with_lost(text, intent, reply, reg):
    """Une lecture qui nomme un lieu introuvable (« dans la véranda ») le dit, au lieu de répondre pour toute la maison."""
    names = [n for e in reg["all"] for n in [e["name"], *e.get("aliases", [])]]
    names += [n for a in reg["areas"] for n in [a["name"], *a.get("aliases", [])]]
    floors = {t for a in reg["areas"] if a.get("floor") for n in floor_words(a["floor"]) for t in n}
    known = {t for n in names for t in tokens(n)} | R.READING_WORDS
    lost = [w for w in lost_places(text) if not any(tok_match(t, k) for t in tokens(w) for k in known) and not set(floor_tokens(tokens(w))) & floors]
    toks = tokens(text)
    aside = find_places(toks, reg["areas"])[2]
    if aside in ("bas", "haut") and aside not in known:
        lost.append(aside)
    if not lost or reply.startswith("Je n'ai"):
        return reply
    precise = find_areas(toks, reg["areas"]) or (intent == "query_security" and reply.count(" : ") == 1)
    return f"{not_found(lost).rstrip('.')}. {reply}" if precise else not_found(lost)


def finish(out, calls, ents, missing, reg, states):
    """Termine le plan : appels à faire, ou question si un mot de la phrase est resté sans réponse."""
    question = confirm_question(calls, reg, states)
    if missing:
        names = listing(e["name"] for e in ents)
        ask = question or (f"Tu veux dire {names} ?" if len(ents) == 1 else f"Précise : {names} ?")
        out.update(handled=True, ask=True, unknown=missing, reply=f"{not_found(missing)} {ask}")
        if len(ents) == 1:
            out["suggestion"] = calls  # à exécuter si la personne répond « oui »
        return out
    out.update(handled=True, calls=calls)
    if question:
        out["confirm_question"] = question
    return out


def drop_unavailable(out, reg, states):
    """Retire du plan les appareils indisponibles : Home Assistant ignore ces ordres sans le dire. Rend la phrase qui les cite, ou None."""
    key = "suggestion" if out.get("suggestion") else "calls"
    calls = out.get(key) or []
    lost = {c["entity_id"] for c in calls if states.get(c["entity_id"], {}).get("state") == "unavailable"}
    if not lost:
        return None
    names = [e["name"] for e in reg["all"] if e["entity_id"] in lost]
    dead = f"Indisponible{'s' * (len(names) > 1)} : {R.cited(names, 5)}."
    out[key] = [c for c in calls if c["entity_id"] not in lost]
    question = out.pop("confirm_question", None)
    if not out[key]:
        del out[key]
        before = f"{not_found(out['unknown'])} " if out.get("unknown") else ""
        out.pop("ask", None)
        out["reply"] = f"{before}{dead} Je n'ai rien fait."
    elif question and (question := confirm_question(out[key], reg, states)):
        out["confirm_question"] = f"{dead} {question}"
    return dead


# Un réglage dit en mots, et sa valeur en %
LEVELS = [(re.compile(rf"\b(?:{words})\b"), pct) for words, pct in (
    (r"moitie|milieu|mi hauteur|mi course", 50), (r"entrouv\w*|un peu", 30), (r"fond|max|maxi|maximum|maximale?", 100), (r"mini|minimum|minimale?", 1))]


def without_names(text, things):
    """La phrase sans les mots du nom des appareils et des pièces : dans « la lampe du fond », « fond » n'est pas un réglage.

    Un mot qui suit « à », « au » ou « en » est gardé : « la lampe du fond à fond ».
    """
    own = {t for e in things for n in [e["name"], *e.get("aliases", [])] for t in tokens(n)}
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


SETTERS = {"set_brightness", "set_position", "set_temperature", "set_volume"}


class Known:
    """Intention déjà connue, pour relire un morceau de la même phrase."""

    def __init__(self, top):
        self.top = top

    def classify(self, _text):
        return self.top


class Brain:
    """Assemble le classifieur (fourni par l'appelant) et les règles."""

    def __init__(self, classifier):
        # classifier.classify(texte) -> [(intention, confiance), ...] : les trois meilleures, dans l'ordre
        self.classifier = classifier

    def classify(self, text):
        return self.classifier.classify(text)

    def each_setting(self, each, rest, top, reg, states, threshold, out):
        """« mets le salon à 40 % et la cuisine à 60 % » : chaque réglage est cherché à part. Tout est fait, ou rien."""
        intent = top[0][0]
        same = Brain(Known(top))
        rooms = {t for a in reg["areas"] for n in [a["name"], *a.get("aliases", [])] for t in tokens(n)}
        first, calls = [], []
        for part in each:
            kinds = [t for t in tokens(part) if t in TYPE_OF and t not in rooms]
            first = first or kinds
            if kinds and not {TYPE_OF[t] for t in kinds} & set(INTENT_DOMAINS.get(intent, [])):
                break
            # « et celle de la cuisine à 60 % » : le type d'appareil a été dit au premier réglage
            plan = same.plan(part if kinds else " ".join([*first, part]), reg, states, threshold, None)
            if plan.get("ask") or not plan.get("calls"):
                break
            calls += plan["calls"]
        else:
            ids = [c["entity_id"] for c in calls]
            if len(set(ids)) == len(ids) and not find_areas(tokens(rest), reg["areas"]):
                out["entities"] = ids
                return finish(out, calls, [], [], reg, states)
        out.update(handled=True, reply="Je n'ai pas su faire tous ces réglages : demande-les un par un. Je n'ai rien fait.")
        return out

    def process(self, text, reg, states, threshold=0.85, io=None):
        out = self.plan(text, reg, states, threshold, io)
        dead = drop_unavailable(out, reg, states)
        if out.get("calls"):
            out["confirm"] = say(out["calls"], {e["entity_id"]: e["name"] for e in reg["all"]}) + (f" {dead}" if dead else "")
        return out

    def plan(self, text, reg, states, threshold, io):
        top = self.classify(text)
        intent, conf = top[0]
        out = {"text": text, "intent": intent, "confidence": round(conf, 3), "alternatives": top[1:], "handled": False}
        *each, rest = settings(text)
        several = len(each) > 1 and intent in SETTERS
        if two_actions(text, several):
            out.update(handled=True, reply="Une seule action à la fois, s'il te plaît : je n'ai rien fait.")
            return out
        if intent not in SAFE | {"unknown", "todo_add", "todo_complete"} and for_later(text, intent, reg["entities"]):
            out.update(handled=True, reply="Je ne sais agir que tout de suite, pas à une heure donnée ni pour une durée : je n'ai rien fait.")
            return out
        need = 0.6 if intent in SAFE else (max(threshold, 0.95) if intent in ALARM else threshold)
        if intent == "unknown" or conf < need:
            out["reason"] = "inconnu ou confiance faible"
            return out
        if several:
            return self.each_setting(each, rest, top, reg, states, threshold, out)
        reply = None
        try:
            if intent == "help":
                reply = R.HELP
            elif intent == "time" and io:
                reply = R.time_reply(text, io.now)
            elif intent in ("query_temperature", "query_humidity"):
                reply = R.climate_or_sensor(text, intent, reg, states)
            elif intent == "query_sensor":
                reply = R.query_sensor(text, reg, states)
            elif intent == "query_security":
                reply = R.query_security(text, reg, states)
            elif intent == "summary":
                reply = R.summary(reg, states)
            elif intent == "query_weather" and io:
                reply = R.query_weather(text, reg, states, io.forecast, io.now)
            elif intent == "query_presence":
                reply = R.query_presence(text, reg, states)
            elif intent == "calendar_query" and io:
                reply = R.calendar_reply(text, reg, states, io)
            elif intent == "todo_list" and io:
                e = R.todo_target(text, reg, states)
                reply = R.todo_list_reply(e, io.todo_items) if e else "Aucune liste exposée à Assist."
        except Exception as ex:  # noqa: BLE001 - une lecture qui échoue ne doit pas casser le service
            out["reason"] = unreadable(ex)
            return out
        if reply is not None:
            if intent in ("query_temperature", "query_humidity", "query_security"):
                reply = with_lost(text, intent, reply, reg)
            out.update(handled=True, reply=reply)
            return out
        if intent in READ_ONLY:
            out["reason"] = "rien trouvé à lire"
            return out
        # sécurité : il faut un verbe d'action explicite et pas une question ; sinon on lit l'état
        nt = norm(text)
        asks = bool(re.search(r"\b(puis je|est ce que je (peux|dois)|faut il|dois je|devrais je|il faut que je)\b", nt))
        if asks and intent not in ALARM and intent not in ("unlock", "open"):
            out["reason"] = "question, pas une commande"
            return out
        if intent in ALARM or intent in ("unlock", "open"):
            verbs = SECURITY_VERBS[intent]
            question = "?" in text and not re.search(r"\b(peux tu|tu peux|pourrais tu|veux tu)\b", nt)
            if question or not re.search(rf"\b({verbs})\b", nt) or re.search(r"\b(puis je|est ce que je peux|faut il)\b", nt):
                if intent in ALARM or intent == "unlock":
                    rep = R.query_security(text, reg, states)
                    if rep:
                        out.update(handled=True, intent="query_security", reply=rep)
                        return out
                    out["reason"] = "action de sécurité sans verbe clair"
                    return out
                if intent == "open":
                    out["sec_check"] = True  # vérifié après résolution (portail, garage, serrure)
        # actions hors résolveur classique
        if intent in ALARM:
            out = R.alarm_plan(text, intent, reg, states, out)
            if out.get("calls"):
                out["confirm_question"] = confirm_question(out["calls"], reg, states)
            return out
        if intent == "todo_add":
            e = R.todo_target(text, reg, states)
            item = R.todo_item_text(text)
            if not e:
                out.update(handled=True, reply="Aucune liste exposée à Assist.")
                return out
            if not item:
                out["reason"] = "élément non compris"
                return out
            if not re.search(r"\b(liste|listes|course|courses|note|noter|ajoute|ajouter|rajoute|rajouter|achete|acheter)\b", norm(text)):
                out["reason"] = "liste non précisée"
                return out
            out.update(handled=True, calls=[{"service": "todo.add_item", "entity_id": e["entity_id"], "data": {"item": item}}])
            return out
        if intent == "todo_complete":
            e = R.todo_target(text, reg, states)
            item = R.todo_done_text(text)
            if not e:
                out.update(handled=True, reply="Aucune liste exposée à Assist.")
                return out
            if not item or not io:
                out["reason"] = "élément non compris"
                return out
            try:
                items = io.todo_items(e["entity_id"])
            except Exception as ex:  # noqa: BLE001 - une liste qui ne répond pas ne doit pas laisser sans réponse
                out["reason"] = unreadable(ex)
                return out
            found = R.todo_find(item, items)
            if not found:
                out.update(handled=True, reply=f"{item} : pas dans {e['name']}.")
                return out
            out.update(handled=True, calls=[{"service": "todo.update_item", "entity_id": e["entity_id"],
                                             "data": {"item": found, "status": "completed"}}])
            return out
        if intent == "activate":
            cands = [e for e in reg["all"] if e["domain"] in ("scene", "script") and e["exposed"]]
            sel = R.match_named(text, cands, reg, states)
            if len(sel) != 1:
                out["reason"] = "scène ou script introuvable" if not sel else "plusieurs scènes possibles"
                if len(sel) > 1:
                    out.update(handled=True, ask=True, reply="Précise : " + listing(e["name"] for e in sel) + " ?")
                return out
            e = sel[0]
            out.update(handled=True, calls=[{"service": f"{e['domain']}.turn_on", "entity_id": e["entity_id"], "data": {}}])
            return out
        if intent in ("set_color", "set_fan_speed", "media_mute", "media_unmute"):
            base = {"set_color": "turn_on", "set_fan_speed": "turn_on", "media_mute": "media_pause", "media_unmute": "media_pause"}[intent]
            r = resolve(text, base, reg, states)
            dom = {"set_color": "light", "set_fan_speed": "fan", "media_mute": "media_player", "media_unmute": "media_player"}[intent]
            ents = [e for e in reg["entities"] if e["entity_id"] in r["entities"] and e["domain"] == dom]
            if not ents:
                out["reason"] = "aucun appareil trouvé"
                return out
            missing = missing_words(text, intent, r, ents, reg, states)
            if len(ents) > 1 and missing:
                return finish(out, [], ents, missing, reg, states)
            if len(ents) > 1 and not r["by_name"] and not (dom == "light" and (r["plural"] or r["areas"])):
                out.update(handled=True, ask=True, reply="Précise : " + listing(e["name"] for e in ents) + " ?")
                return out
            said = without_names(text, [*ents, *(a for a in reg["areas"] if a["id"] in r["areas"])])
            if intent == "set_color":
                data = R.color_data(said) or R.color_data(text)
                if not data:
                    out["reason"] = "couleur non comprise"
                    return out
                svc = "light.turn_on"
            elif intent == "set_fan_speed":
                svc = "fan.set_percentage"
                speeds = {e["entity_id"]: R.fan_pct(said, r["value"], states.get(e["entity_id"], {}).get("attributes", {}).get("percentage_step"))
                          for e in ents}
                if None in speeds.values():
                    out["reason"] = "vitesse non comprise"
                    return out
            else:
                data, svc = {"is_volume_muted": intent == "media_mute"}, "media_player.volume_mute"
            out["entities"] = [e["entity_id"] for e in ents]
            calls = [{"service": svc, "entity_id": e["entity_id"],
                      "data": {"percentage": speeds[e["entity_id"]]} if intent == "set_fan_speed" else data} for e in ents]
            return finish(out, calls, ents, missing, reg, states)
        asks_list = any(w in tokens(text) for w in ("quel", "quels", "quelle", "quelles", "liste", "lesquels", "lesquelles", "donne", "combien"))
        r = resolve(text, intent, reg, states)
        ents = [e for e in reg["entities"] if e["entity_id"] in r["entities"]]
        openings, only_open = None, False
        if intent in ("list_on", "list_off"):
            unnamed = not r["types"] and not r["by_name"]  # « tout est fermé ? » : ni type ni appareil
            asked = f"{text} serrure" if unnamed and R.asks_locked(text) else text
            openings = R.list_openings(asked, intent == "list_on", asks_list, reg, states)
            if unnamed and not openings and R.asks_open(text):
                only_open = not R.asks_lit(text)
                ents = [e for e in ents if not only_open or e["domain"] == "cover"] + R.open_sensors(text, r["areas"], reg, states)
        out["entities"] = [e["entity_id"] for e in ents]

        def label(e):
            al = [a for a in e.get("aliases", []) if norm(a) != norm(e["name"])]
            return f"{e['name']} ({al[0]})" if al else e["name"]

        if openings and not {"cover", "light", "switch"} & {TYPE_OF.get(t) for t in tokens(text) if t not in R.OPENINGS}:
            out.update(handled=True, entities=[], reply=openings)
            return out
        if intent in ("list_on", "list_off") and not r["types"] and not r["by_name"] and (noun := R.noun_asked(text, COMMON)):
            out.update(handled=True, entities=[], reply=not_found([as_written(noun, text)]))
            return out
        if not ents:
            if only_open:
                out.update(handled=True, reply=R.not_found(["porte", "fenêtre", "volet"]))
                return out
            if r["areas"] and r["types"]:
                area = r["floor"] or next(a["name"] for a in reg["areas"] if a["id"] == r["areas"][0])
                out.update(handled=True, reply=f"Aucun appareil de ce type dans {area}.")
                return out
            out["reason"] = "aucun appareil trouvé"
            return out
        if intent == "query_state":
            if not r["by_name"] and not r["types"]:  # pièce seule, sans appareil ni type : trop vague, on ne devine pas
                out["reason"] = "appareil non précisé"
                return out
            parts = []
            for e in ents[:6]:
                s = states.get(e["entity_id"], {})
                st = s.get("state", "unknown")
                txt = STATE_FR.get(st, st)
                if e["domain"] == "cover" and s.get("attributes", {}).get("current_position") is not None and st == "open":
                    txt += f" à {s['attributes']['current_position']} %"
                if e["domain"] == "light" and st == "on" and s.get("attributes", {}).get("brightness"):
                    txt += f" à {round(s['attributes']['brightness'] / 2.55)} %"
                parts.append(f"{e['name']} : {txt}")
            parts[-1] += R.others(len(ents), 6, ", ")
            missing = missing_words(text, intent, r, ents, reg, states, True)
            if missing:  # dire ce qui manque, et ne donner l'état que s'il n'y a qu'un appareil possible
                parts = [not_found(missing).rstrip("."), *(parts if len(ents) == 1 else [])]
            out.update(handled=True, reply=". ".join(parts))
            return out
        if intent in ("list_on", "list_off"):
            want_on = intent == "list_on"
            sel = [e for e in ents if (states.get(e["entity_id"], {}).get("state") in ON_STATES) == want_on
                   and states.get(e["entity_id"], {}).get("state") not in ("unavailable", "unknown", None)]
            t = norm(text)
            missing = [w for w in missing_words(text, intent, r, ents, reg, states, True)
                       if not any(tok_match(norm(w), n) for e in ents for n in tokens(e["name"]))]
            if missing:
                out.update(handled=True, entities=[], reply=not_found(missing))
                return out
            lit, off = ("ouvert", "fermé") if only_open else ("allumé ou ouvert", "éteint ou fermé")
            if want_on or asks_list:
                kind = lit if want_on else off
                reply = ", ".join(e["name"] for e in sel) if sel else f"Aucun appareil {kind}."
                if asks_list and "combien" in t.split():
                    reply = f"{len(sel)} : " + reply if sel else reply
            else:  # « tout est éteint ? » : répondre par ce qui reste allumé
                still = [e for e in ents if e not in sel and states.get(e["entity_id"], {}).get("state") not in ("unavailable", "unknown", None)]
                reply = f"Oui, tout est {off}." if not still else f"Non, encore {lit} : " + ", ".join(e["name"] for e in still)
            if only_open and (dead := [e["name"] for e in ents if not R.alive(states, e)]):
                reply = "Rien d'ouvert parmi ceux qui répondent." if reply.startswith("Oui") else reply
                reply = f"{reply.rstrip('.')}. Indisponible{'s' * (len(dead) > 1)} : {', '.join(dead)}"
            if only_open:  # « tout est fermé dans la véranda ? »
                reply = with_lost(text, intent, reply, reg)
            if openings:  # « les volets et les fenêtres »
                reply = f"{reply.rstrip('.')}. {openings}"
            out.update(handled=True, reply=reply)
            return out
        # actions
        missing = missing_words(text, intent, r, ents, reg, states)
        if missing and len(ents) > 1:
            return finish(out, [], ents, missing, reg, states)
        # plusieurs appareils : accepté si nommés un par un, ou au pluriel / par pièce pour lumières et volets ; sinon on demande
        if len(ents) > 1 and not r["by_name"]:
            # « le salon à 30 % » ne dit pas s'il s'agit des lampes ou des volets
            group_ok = (r["plural"] or r["areas"]) and all(e["domain"] in ("light", "cover") for e in ents) and (
                r["types"] or intent == "set_brightness" or len({e["domain"] for e in ents}) == 1)
            if not group_ok:
                out.update(handled=True, ask=True, reply="Précise : " + listing(label(e) for e in ents) + " ?")
                return out
        if intent == "vacuum_start" and re.search(r"\b(base|accueil|dock|station|recharge|recharger)\b", norm(text)):
            intent = "vacuum_dock"
        if intent == "set_brightness" and any(e["domain"] == "light" for e in ents):
            ents = [e for e in ents if e["domain"] == "light"]  # luminosité : les lumières d'abord, pas les volets
        calls = []
        said = without_names(text, [*ents, *(a for a in reg["areas"] if a["id"] in r["areas"])])
        for e in ents:
            svc = ACTION_SERVICE.get(intent, {}).get(e["domain"])
            if not svc:
                continue
            data = {}
            v = r["value"]
            attrs = states.get(e["entity_id"], {}).get("attributes", {})
            if intent in ("set_position", "set_brightness"):
                nt = norm(text)
                pct = v if v is not None else next((level for words, level in LEVELS if words.search(said)), None)
                if pct is None or pct > 100 or pct < 0:
                    continue
                if e["domain"] == "cover" and re.search(r"\b(luminosite|lux|lumiere|lumieres|lampe|lampes)\b", nt):
                    continue
                data = {"position": int(pct)} if e["domain"] == "cover" else {"brightness_pct": int(pct)}
            elif intent in ("increase", "decrease") and e["domain"] in ("light", "climate", "cover", "media_player"):
                change = step(e["domain"], svc, v, r["value_after"], 1 if intent == "increase" else -1, attrs)
                if change is None:
                    continue
                svc, data = change
            elif intent == "set_temperature":
                if v is None:
                    continue
                data = {"temperature": v}
            elif e["domain"] in ("select", "input_select"):  # select_option ou set_mode sur un sélecteur
                opt = R.pick_option(text, attrs.get("options") or [])
                if not opt:
                    continue
                data = {"option": opt}
            elif intent in ("set_mode", "select_option"):  # mode de clim
                m = hvac_mode(text)
                if not m:
                    continue
                data = {"hvac_mode": m}
            elif e["domain"] == "climate" and intent in ("turn_on", "turn_off"):
                sf = int(attrs.get("supported_features", 0) or 0)
                need = 128 if intent == "turn_on" else 256
                if not sf & need:
                    if intent == "turn_off":
                        svc, data = "climate.set_hvac_mode", {"hvac_mode": "off"}
                    else:
                        if missing:
                            out.update(handled=True, ask=True, unknown=missing, reply=f"{not_found(missing)} Précise : {e['name']} ?")
                            return out
                        out.update(handled=True, ask=True, reply=f"Précise le mode pour {e['name']} : chauffage, froid, auto ?")
                        return out
            elif intent == "set_number":
                if v is None or (attrs.get("min") is not None and v < attrs["min"]) or (attrs.get("max") is not None and v > attrs["max"]):
                    continue
                data = {"value": v}
            elif intent == "set_volume":
                if v is None:
                    continue
                data = {"volume_level": round(min(v, 100) / 100, 2)}
            if e["domain"] == "lock" and svc == "lock.unlock":
                if intent == "open" and int(attrs.get("supported_features", 0) or 0) & 1:
                    svc = "lock.open"  # gâche
                if attrs.get("code_format"):
                    m = re.findall(r"(?<!\d)(\d{4,10})(?!\d)", text)
                    if not m:
                        if missing:
                            out.update(handled=True, ask=True, unknown=missing, reply=f"{not_found(missing)} Précise : {e['name']} ?")
                            return out
                        out.update(handled=True, ask=True, reply=f"Code requis : déverrouille {e['name']} <code>")
                        return out
                    data = {"code": m[-1]}
            calls.append({"service": svc, "entity_id": e["entity_id"], "data": data})
        if not calls:
            out["reason"] = "action impossible pour ces appareils"
            return out

        # sécurité : pilotable, mais seulement si le modèle est très sûr (même seuil que l'alarme)
        sensitive = any(is_sensitive(c, states) for c in calls)
        sec_check = out.pop("sec_check", False)
        if sensitive and sec_check:
            out["reason"] = "action de sécurité sans verbe clair"
            return out
        if sensitive and conf < max(threshold, 0.95):
            out["reason"] = f"action de sécurité, pas assez sûr ({round(conf * 100)} %)"
            return out
        return finish(out, calls, ents, missing, reg, states)
