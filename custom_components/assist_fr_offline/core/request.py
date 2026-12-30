"""La demande en cours, et ce qui sert à toutes les réponses : question de confirmation, mots introuvables, fin du plan."""
from dataclasses import dataclass, field

from . import readers as R
from .places import find_areas, find_places, floor_tokens, floor_words
from .resolver import KIND_OF, NO_PLACE
from .speech import say
from .unknown import as_written, lost_places, unknown_words
from .words import ACCESS_CLASSES, STOP, TYPE_OF, name_words, tok_match, tokens


@dataclass
class Request:
    """Une phrase, l'intention lue par le modèle, la maison, et le plan rendu à l'appelant (out)."""

    text: str
    intent: str
    confidence: float
    reg: dict
    states: dict
    threshold: float
    io: object = None  # lectures : heure, météo, listes, agendas ; None quand il n'y en a pas
    out: dict = field(default_factory=dict)
    unclear_opening: bool = False  # « ouvre » dit sans verbe clair : interdit d'ouvrir un accès

    def say(self, reply, **more):
        """Répond, sans rien commander."""
        self.out.update(handled=True, **more, reply=reply)
        return self.out

    def ask(self, question, **more):
        """Demande une précision."""
        return self.say(question, ask=True, **more)

    def refuse(self, reason):
        """Laisse la phrase sans réponse, et dit pourquoi."""
        self.out["reason"] = reason
        return self.out

    def call(self, *calls):
        """Appels à faire, sans autre question."""
        self.out.update(handled=True, calls=list(calls))
        return self.out

    def state(self, entity):
        return self.states.get(entity["entity_id"], {}).get("state")

    def attributes(self, entity):
        return self.states.get(entity["entity_id"], {}).get("attributes", {})


def call_of(service, entity, data=None):
    return {"service": service, "entity_id": entity["entity_id"], "data": data or {}}


def names_by_id(reg):
    return {e["entity_id"]: e["name"] for e in reg["all"]}


def is_sensitive(call, states):
    """Action à ne pas faire par erreur : ouvrir un accès, toucher à l'alarme, couper une caméra, lancer une sirène."""
    if call["service"].startswith("alarm_control_panel."):
        return True
    if call["service"] in ("lock.unlock", "lock.open", "camera.turn_off", "siren.turn_on"):
        return True
    device_class = states.get(call["entity_id"], {}).get("attributes", {}).get("device_class")
    return call["service"] in ("cover.open_cover", "cover.set_cover_position") and device_class in ACCESS_CLASSES


def confirm_question(calls, reg, states):
    """Question à poser avant une action sensible, ou None. Elle nomme l'action et l'appareil."""
    asked = [c for c in calls if is_sensitive(c, states)]
    if not asked:
        return None
    others = len(calls) - len(asked)
    more = f", avec {others} autre{'s' if others > 1 else ''} appareil{'s' if others > 1 else ''}" if others else ""
    return say(asked, names_by_id(reg))[:-1] + more + " : tu confirmes ?"


def listing(names):
    """Cinq noms au plus, en disant combien il en reste."""
    names = list(names)
    more = len(names) - 5
    return ", ".join(names[:5]) + (f" ou {more} autre{'s' if more > 1 else ''}" if more > 0 else "")


def not_found(words):
    return "Je n'ai pas trouvé " + ", ".join(f"« {w} »" for w in words[:3]) + "."


def unreadable(ex):
    return f"lecture impossible : {str(ex) or type(ex).__name__}"


def _is_distinct(entity, toks):
    """Vrai si la phrase dit un mot propre à cet appareil (« lampe Pistache »)."""
    own = {t for t in name_words([entity]) if t not in STOP and t not in TYPE_OF}
    return any(tok_match(o, t) for o in own for t in toks)


def missing_words(q, r, ents, question=False):
    """Mots de la commande qui désignent un appareil ou un lieu introuvable, écrits comme dans la phrase.

    `r` : ce que rend resolve ; `ents` : les appareils retenus.
    """
    if q.intent in NO_PLACE or not ents:
        return []
    toks = tokens(q.text)
    aside = r["floor_aside"]
    if r["by_name"] and all(_is_distinct(e, toks) for e in ents):  # c'est bien lui, le reste de la phrase importe peu
        return [aside] if aside and aside not in ("bas", "haut") else []
    other = []
    if r["other_kind"]:  # « éteins la télé » et rien d'autre qu'une enceinte
        domains = {e["domain"] for e in ents}
        other = [w for w in toks if KIND_OF.get(w, ("",))[0] in domains]
    # mots qui ne sont pas dans les noms, mais que ces appareils expliquent
    extra = {t for e in ents for o in q.attributes(e).get("options") or [] for t in tokens(str(o))}
    kinds = {q.attributes(e).get("device_class") for e in ents}
    if kinds <= {"gate", "garage"}:
        extra |= {"portail", "portails"} | ({"garage"} if kinds == {"garage"} else set())
    if q.intent == "set_color":
        extra |= set(R.COLORS) | set(R.WHITE_K)
    areas = [a for a in q.reg["areas"] if a["id"] in r["areas"]]
    words = [as_written(w, q.text) for w in other + unknown_words(q.text, ents, areas, extra, question, r["hints"])]
    if aside and not all(aside in tokens(e["name"]) for e in ents):
        floor = set(floor_tokens(tokens(aside)))
        if not any(set(floor_tokens(tokens(w))) & floor for w in words):
            words.append(aside)
    return list(dict.fromkeys(words))


def with_lost(q, reply):
    """Une lecture qui nomme un lieu introuvable (« dans la véranda ») le dit, au lieu de répondre pour toute la maison."""
    areas = q.reg["areas"]
    known = name_words([*q.reg["all"], *areas]) | R.READING_WORDS
    floors = {t for a in areas if a.get("floor") for n in floor_words(a["floor"]) for t in n}
    lost = [w for w in lost_places(q.text)
            if not any(tok_match(t, k) for t in tokens(w) for k in known) and not set(floor_tokens(tokens(w))) & floors]
    toks = tokens(q.text)
    aside = find_places(toks, areas)[2]
    if aside in ("bas", "haut") and aside not in known:
        lost.append(aside)
    if not lost or reply.startswith("Je n'ai"):
        return reply
    precise = find_areas(toks, areas) or (q.intent == "query_security" and reply.count(" : ") == 1)
    return f"{not_found(lost).rstrip('.')}. {reply}" if precise else not_found(lost)


def finish(q, calls, ents=(), missing=()):
    """Termine le plan : appels à faire, ou question si un mot de la phrase est resté sans réponse."""
    question = confirm_question(calls, q.reg, q.states)
    if missing:
        names = listing(e["name"] for e in ents)
        q.ask(f"{not_found(missing)} {question or (f'Tu veux dire {names} ?' if len(ents) == 1 else f'Précise : {names} ?')}", unknown=missing)
        if len(ents) == 1:
            q.out["suggestion"] = calls  # à exécuter si la personne répond « oui »
        return q.out
    q.call(*calls)
    if question:
        q.out["confirm_question"] = question
    return q.out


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
