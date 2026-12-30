"""Cœur : classifieur d'intentions + résolveur + plan d'action ou réponse en français.

Ne contient aucune donnée personnelle : le registre vient de Home Assistant à l'exécution.
Ce module ne dépend pas de Home Assistant ; il reçoit le registre, les états et un objet `io`
pour les lectures (heure, météo, listes, agendas), et rend un plan que l'appelant exécute.

Le chemin d'une phrase : `Brain.plan` écarte ce qui n'est pas sûr, puis passe la demande (request.py) à une réponse
(answers.py) ou à une commande (actions.py).
"""
import re

from . import actions, answers, readers as R
from .double import settings, two_actions
from .later import for_later
from .places import find_areas
from .request import Request, drop_unavailable, finish, names_by_id
from .resolver import INTENT_DOMAINS, resolve
from .speech import say
from .words import TYPE_OF, name_words, norm, tokens

ALARM = {"alarm_arm", "alarm_disarm"}
SAFE = {"query_state", "list_on", "list_off", *answers.READINGS}  # rien n'est commandé : une confiance moyenne suffit
SETTERS = {"set_brightness", "set_position", "set_temperature", "set_volume"}
COMMANDS = {
    **dict.fromkeys(ALARM, actions.alarm), "activate": actions.activate,
    "todo_add": actions.todo_add, "todo_complete": actions.todo_complete, **dict.fromkeys(actions.LIKE, actions.adjust),
}
SECURITY_VERBS = {
    "alarm_arm": r"arme|armer|armes|active|activer|mets|met|mettre|enclenche|enclencher|lance|allume|on|passe|passer|remets|remettre|"
                 r"absent|absence|nuit|partiel|partielle|vacances|total|totale|presence",
    "alarm_disarm": r"desarme|desarmer|desactive|desactiver|coupe|couper|arrete|arreter|stop|off|eteins|eteindre|sors|sortir|enleve|retire",
    "unlock": r"deverrouille|deverrouiller|ouvre|ouvrir|debloque|debloquer|deverrouilles",
    "open": r"ouvre|ouvrir|ouvres|monte|lance|deverrouille|debloque|leve",
}


def needed_confidence(intent, threshold):
    if intent in SAFE:
        return 0.6
    return max(threshold, 0.95) if intent in ALARM else threshold


def check_command(q):
    """Sécurité : il faut un verbe d'action explicite et pas une question, sinon on lit l'état. Rend le plan si la demande s'arrête là."""
    said = norm(q.text)
    if q.intent not in SECURITY_VERBS:
        if re.search(r"\b(puis je|est ce que je (peux|dois)|faut il|dois je|devrais je|il faut que je)\b", said):
            return q.refuse("question, pas une commande")
        return None
    question = "?" in q.text and not re.search(r"\b(peux tu|tu peux|pourrais tu|veux tu)\b", said)
    asks = question or re.search(r"\b(puis je|est ce que je peux|faut il)\b", said)
    if not asks and re.search(rf"\b({SECURITY_VERBS[q.intent]})\b", said):
        return None
    if q.intent == "open":
        q.unclear_opening = True  # vérifié une fois l'appareil trouvé (portail, garage, serrure)
        return None
    reply = R.query_security(q.text, q.reg, q.states)
    return q.say(reply, intent="query_security") if reply else q.refuse("action de sécurité sans verbe clair")


def on_devices(q):
    """Cherche les appareils désignés, puis dit leur état ou les commande."""
    r = resolve(q.text, q.intent, q.reg, q.states)
    ents = [e for e in q.reg["entities"] if e["entity_id"] in r["entities"]]
    q.out["entities"] = [e["entity_id"] for e in ents]
    if q.intent in ("list_on", "list_off"):
        if done := answers.list_states(q, r, ents):
            return done
    elif ents:
        return (answers.describe if q.intent == "query_state" else actions.act)(q, r, ents)
    if r["areas"] and r["types"]:
        area = r["floor"] or next(a["name"] for a in q.reg["areas"] if a["id"] == r["areas"][0])
        return q.say(f"Aucun appareil de ce type dans {area}.")
    return q.refuse("aucun appareil trouvé")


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

    def process(self, text, reg, states, threshold=0.85, io=None):
        """Le plan d'une phrase : appels à faire (« calls »), réponse à dire (« reply ») ou raison du refus (« reason »)."""
        out = self.plan(text, reg, states, threshold, io)
        dead = drop_unavailable(out, reg, states)
        if out.get("calls"):
            out["confirm"] = say(out["calls"], names_by_id(reg)) + (f" {dead}" if dead else "")
        return out

    def plan(self, text, reg, states, threshold, io):
        top = self.classify(text)
        intent, confidence = top[0]
        q = Request(text, intent, confidence, reg, states, threshold, io, {
            "text": text, "intent": intent, "confidence": round(confidence, 3), "alternatives": top[1:], "handled": False})
        *each, rest = settings(text)
        several = len(each) > 1 and intent in SETTERS
        if two_actions(text, several):
            return q.say("Une seule action à la fois, s'il te plaît : je n'ai rien fait.")
        if intent not in SAFE | {"unknown", "todo_add", "todo_complete"} and for_later(text, intent, reg["entities"]):
            return q.say("Je ne sais agir que tout de suite, pas à une heure donnée ni pour une durée : je n'ai rien fait.")
        if intent == "unknown" or confidence < needed_confidence(intent, threshold):
            return q.refuse("inconnu ou confiance faible")
        if several:
            return self.each_setting(q, each, rest, top)
        if intent in answers.READINGS:
            return answers.read(q)
        return check_command(q) or COMMANDS.get(intent, on_devices)(q)

    def each_setting(self, q, each, rest, top):
        """« mets le salon à 40 % et la cuisine à 60 % » : chaque réglage est cherché à part. Tout est fait, ou rien."""
        same = Brain(Known(top))
        rooms = name_words(q.reg["areas"])
        first, calls = [], []
        for part in each:
            kinds = [t for t in tokens(part) if t in TYPE_OF and t not in rooms]
            first = first or kinds
            if kinds and not {TYPE_OF[t] for t in kinds} & set(INTENT_DOMAINS.get(q.intent, [])):
                break
            # « et celle de la cuisine à 60 % » : le type d'appareil a été dit au premier réglage
            plan = same.plan(part if kinds else " ".join([*first, part]), q.reg, q.states, q.threshold, None)
            if plan.get("ask") or not plan.get("calls"):
                break
            calls += plan["calls"]
        else:
            ids = [c["entity_id"] for c in calls]
            if len(set(ids)) == len(ids) and not find_areas(tokens(rest), q.reg["areas"]):
                q.out["entities"] = ids
                return finish(q, calls)
        return q.say("Je n'ai pas su faire tous ces réglages : demande-les un par un. Je n'ai rien fait.")
