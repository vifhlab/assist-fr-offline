"""Ce que l'intégration dit doit être vrai : appareils indisponibles, erreurs, énumérations coupées, mots pris à tort pour un réglage."""
import asyncio

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.assist_fr_offline import runtime
from custom_components.assist_fr_offline.core import readers
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from .test_answers import ask, calls
from .test_integration import DOMAIN, _say, setup  # noqa: F401 - fixture partagée
from .test_unknown import ent


def light(number, name, area=None, state="off"):
    return ent(f"light.essai_{number}", name, area), state


def window(name, area, state):
    return ent(f"binary_sensor.essai_{name[-1]}", name, area, device_class="window"), state


# --- capteurs sans pièce, énumérations ---


@pytest.mark.parametrize(
    ("text", "intent"),
    [("quelles fenêtres sont ouvertes", "list_on"), ("les fenêtres sont fermées ?", "list_off"),
     ("les fenêtres sont fermées ?", "query_security"), ("résumé", "summary")],
)
@pytest.mark.parametrize("rooms", [("salon", None), (None, "salon"), (None, None), ("salon", "chambre")])
def test_an_open_window_is_always_told(text, intent, rooms) -> None:
    house = [window("Fenêtre A", rooms[0], "off"), window("Fenêtre B", rooms[1], "on")]
    assert "Fenêtre B" in ask(text, intent, house=house)["reply"]


def test_what_is_not_named_is_counted() -> None:
    openings = [window(f"Fenêtre {c}", "salon", "on") for c in "ABCDEFGH"]
    for text, intent in (("les fenêtres sont fermées ?", "query_security"), ("résumé", "summary")):
        assert "Fenêtre E et 3 autres" in ask(text, intent, house=openings)["reply"]
    leaks = [(ent(f"binary_sensor.essai_{n}", f"Fuite {n}", "salon", device_class="moisture"), "on") for n in range(5)]
    assert "Fuite 4" in ask("résumé", "summary", house=leaks)["reply"]  # une alerte n'est jamais coupée
    todo = ent("todo.essai", "Courses")
    items = [{"summary": f"article {n}", "status": "needs_action"} for n in range(17)]
    assert readers.todo_list_reply(todo, lambda _: items).endswith("article 14 et 2 autres")


# --- appareils indisponibles ---


def test_an_unavailable_device_is_not_said_done() -> None:
    out = ask("allume la lampe du salon", "turn_on", house=[light(1, "Lampe du salon", "salon", "unavailable")])
    assert calls(out) == [] and "confirm" not in out
    assert out["reply"] == "Indisponible : Lampe du salon. Je n'ai rien fait."


def test_the_others_are_done_and_the_missing_one_is_named() -> None:
    house = [light(1, "Lampe table", "salon"), light(2, "Lampe mur", "salon", "unavailable")]
    out = ask("allume les lampes du salon", "turn_on", house=house)
    assert calls(out) == [("light.turn_on", "light.essai_1", {})]
    assert out["confirm"] == "J'allume la lampe table. Indisponible : Lampe mur."


def test_no_confirmation_is_asked_for_an_unavailable_device() -> None:
    gate = ent("cover.essai", "Portail", device_class="gate")
    out = ask("ouvre le portail", "open", house=[(gate, "unavailable")])
    assert "confirm_question" not in out and out["reply"] == "Indisponible : Portail. Je n'ai rien fait."


def test_no_suggestion_of_an_unavailable_device() -> None:
    out = ask("allume la lampe de la véranda", "turn_on", house=[light(1, "Lampe du salon", "salon", "unavailable")])
    assert not out.get("suggestion") and not out.get("ask")
    assert out["reply"] == "Je n'ai pas trouvé « véranda ». Indisponible : Lampe du salon. Je n'ai rien fait."


def test_each_setting_keeps_the_devices_that_answer() -> None:
    house = [light(1, "Lampe du salon", "salon"), light(2, "Lampe de la cuisine", "cuisine", "unavailable")]
    out = ask("mets la lampe du salon à 40 % et celle de la cuisine à 60 %", "set_brightness", house=house)
    assert calls(out) == [("light.turn_on", "light.essai_1", {"brightness_pct": 40})]
    assert out["confirm"].endswith("Indisponible : Lampe de la cuisine.")


# --- mots pris à tort ---


@pytest.mark.parametrize("name", ["Lampe du plafond", "Lampe du fond", "Lampe milieu", "Lampe moitié", "Lampe profondeur"])
def test_a_device_name_is_not_a_level(name) -> None:
    out = ask(f"règle la {name.lower()}", "set_brightness", house=[light(1, name, "salon")])
    assert calls(out) == []
    out = ask(f"mets la {name.lower()} à fond", "set_brightness", house=[light(1, name, "salon")])
    assert calls(out) == [("light.turn_on", "light.essai_1", {"brightness_pct": 100})]


@pytest.mark.parametrize(("said", "level"), [("à moitié", 50), ("à mi-hauteur", 50), ("au milieu", 50), ("un peu", 30), ("au maximum", 100), ("au minimum", 1)])
def test_a_level_in_words(said, level) -> None:
    out = ask(f"mets le volet du salon {said}", "set_position")
    assert calls(out) == [("cover.set_cover_position", "cover.essai_salon", {"position": level})]


def test_a_colour_in_a_name_is_not_the_colour_asked() -> None:
    house = [light(1, "Lampe rose", "salon")]
    assert calls(ask("mets la lampe rose en bleu", "set_color", house=house))[0][2] == {"rgb_color": [0, 0, 255]}
    assert calls(ask("mets la lampe rose en rose", "set_color", house=house))[0][2] == {"rgb_color": [255, 105, 180]}


@pytest.mark.parametrize(("bare", "other"), [("Lampe", "Lampe de la chambre"), ("Lampe un", "Lampe deux"), ("Volet", "Volet de la chambre")])
def test_a_plural_is_not_one_device(bare, other) -> None:
    domain, intent, service = ("cover", "close", "cover.close_cover") if "Volet" in bare else ("light", "turn_on", "light.turn_on")
    house = [(ent(f"{domain}.essai_1", bare, "salon"), "off"), (ent(f"{domain}.essai_2", other, "chambre"), "off")]
    word = bare.split()[0].lower()
    verb = "ferme" if intent == "close" else "allume"
    assert [c[:2] for c in calls(ask(f"{verb} les {word}s", intent, house=house))] == [(service, f"{domain}.essai_1"), (service, f"{domain}.essai_2")]
    article = "le" if domain == "cover" else "la"
    assert [c[1] for c in calls(ask(f"{verb} {article} {bare.lower()}", intent, house=house))] == [f"{domain}.essai_1"]


def test_a_group_called_by_its_plural_name() -> None:
    house = [(ent("cover.essai_1", "Volets"), "open"), (ent("cover.essai_2", "Volet chambre", "chambre"), "open")]
    assert [c[1] for c in calls(ask("ferme les volets", "close", house=house))] == ["cover.essai_1"]


@pytest.mark.parametrize("speeds", [None, 2, 3, 4, 5, 6])
def test_a_higher_speed_is_never_slower(speeds) -> None:
    step = speeds and 100 / speeds
    found = [readers.fan_pct(f"vitesse {n}", n, step) for n in range(1, 7 if speeds == 6 else 6)]
    assert found == sorted(found) and found[(speeds or 3) - 1] == 100
    assert readers.fan_pct("vitesse 40", 40, step) == 40


# --- erreurs ---


async def test_one_failure_does_not_stop_the_others(hass, setup) -> None:  # noqa: F811
    setup.table = {"allume les lampes": ("turn_on", 0.99)}
    done = []

    async def turn_on(call) -> None:
        if call.data["entity_id"] == ["light.salon"] or call.data["entity_id"] == "light.salon":
            raise TimeoutError
        done.append(call.data["entity_id"])

    hass.services.async_register("light", "turn_on", turn_on)
    speech = (await _say(hass, "allume les lampes")).speech["plain"]["speech"]
    assert done == ["light.cuisine"]
    assert speech == "J'allume la lampe de la cuisine. Échec : Lampe du salon : TimeoutError"
    plan = await hass.services.async_call(DOMAIN, "process", {"text": "allume les lampes", "execute": True}, blocking=True, return_response=True)
    assert plan["failures"] == ["light.salon : TimeoutError"]


async def test_devices_are_driven_together(hass, setup) -> None:  # noqa: F811
    setup.table = {"allume les lampes": ("turn_on", 0.99)}
    together = asyncio.Barrier(2)

    async def turn_on(_call) -> None:
        async with asyncio.timeout(2):
            await together.wait()  # chacun attend l'autre : l'un après l'autre, le délai serait dépassé

    hass.services.async_register("light", "turn_on", turn_on)
    assert (await _say(hass, "allume les lampes")).response_type.value == "action_done"


def test_a_list_that_does_not_answer() -> None:
    class Silent:
        def todo_items(self, _entity_id):
            raise TimeoutError

    from custom_components.assist_fr_offline.core.brain import Brain, Known

    todo = ent("todo.essai", "Courses")
    reg = {"areas": [], "entities": [], "all": [todo]}
    for text, intent in (("coche le pain", "todo_complete"), ("lis la liste", "todo_list")):
        out = Brain(Known([(intent, 0.99)])).process(text, reg, {"todo.essai": {"state": "1", "attributes": {}}}, io=Silent())
        assert not out["handled"] and out["reason"] == "lecture impossible : TimeoutError"


async def test_an_engine_that_cannot_load_is_reported(hass, fake_model, monkeypatch) -> None:
    def broken(*_args):
        raise ImportError("processeur non pris en charge")

    monkeypatch.setattr(runtime, "_load_classifier", broken)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Assist FR hors ligne", options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.error == "processeur non pris en charge"
    assert entry.runtime_data.cancel_retry is None  # rien à retélécharger
    assert (DOMAIN, "model_unavailable") in ir.async_get(hass).issues


# --- « tout est fermé ? », sans dire quoi ---


def closed_house(**changes):
    """Tout est fermé et éteint, sauf ce que `changes` dit."""
    kinds = {"porte": "door", "fenetre": "window", "trappe": "opening", "garage": "garage_door"}
    house = [(ent(f"binary_sensor.essai_{k}", f"Capteur {k}", "salon", device_class=dc), changes.get(k, "off")) for k, dc in kinds.items()]
    return [*house, (ent("cover.essai_v", "Volet A", "salon"), changes.get("volet", "closed")),
            (ent("cover.essai_p", "Portail A", device_class="gate"), changes.get("portail", "closed")),
            (ent("lock.essai_s", "Serrure A", "salon"), changes.get("serrure", "locked")), light(1, "Lampe A", "salon", changes.get("lampe", "off"))]


@pytest.mark.parametrize("text", ["tout est fermé ?", "est-ce que tout est fermé ?", "tout est bien fermé à la maison ?"])
@pytest.mark.parametrize(("thing", "state", "name"), [
    ("porte", "on", "Capteur porte"), ("fenetre", "on", "Capteur fenetre"), ("trappe", "on", "Capteur trappe"),
    ("garage", "on", "Capteur garage"), ("volet", "open", "Volet A"), ("portail", "open", "Portail A")])
def test_all_closed_counts_every_opening(text, thing, state, name) -> None:
    assert ask(text, "list_off", house=closed_house())["reply"] == "Oui, tout est fermé."
    assert ask(text, "list_off", house=closed_house(lampe="on"))["reply"] == "Oui, tout est fermé."  # une lampe ne se ferme pas
    house = closed_house(**{thing: state})
    assert ask(text, "list_off", house=house)["reply"] == f"Non, encore ouvert : {name}"
    assert ask("qu'est-ce qui est ouvert ?", "list_on", house=house)["reply"] == name


def test_all_closed_keeps_to_what_is_asked() -> None:
    house = closed_house(lampe="on", porte="on")
    assert ask("tout est éteint ?", "list_off", house=house)["reply"] == "Non, encore allumé ou ouvert : Lampe A"
    both = ask("tout est éteint et fermé ?", "list_off", house=house)["reply"]
    assert "Lampe A" in both and "Capteur porte" in both
    assert ask("tout est fermé dans la chambre ?", "list_off", house=house)["reply"] == "Je n'ai trouvé ni porte ni fenêtre ni volet."
    house.append(window("Fenêtre B", "chambre", "off"))
    assert ask("tout est fermé dans la chambre ?", "list_off", house=house)["reply"] == "Oui, tout est fermé."
    assert ask("tout est fermé dans le salon ?", "list_off", house=house)["reply"] == "Non, encore ouvert : Capteur porte"
    assert ask("tout est fermé dans la véranda ?", "list_off", house=house)["reply"] == "Je n'ai pas trouvé « véranda »."
    for text in ("il reste quelque chose d'ouvert ?", "qu'est-ce qui est resté ouvert ?", "il y a un truc d'ouvert à la maison ?"):
        assert ask(text, "list_on", house=house)["reply"] == "Capteur porte"


def test_all_closed_says_what_does_not_answer_either() -> None:
    reply = ask("tout est fermé ?", "list_off", house=closed_house(fenetre="unavailable"))["reply"]
    assert reply == "Rien d'ouvert parmi ceux qui répondent. Indisponible : Capteur fenetre"
    assert ask("tout est fermé ?", "list_off", house=[light(1, "Lampe A")])["reply"] == "Je n'ai trouvé ni porte ni fenêtre ni volet."


@pytest.mark.parametrize(("text", "yes"), [("tout est verrouillé ?", "Oui, tout est verrouillé."), ("tout est fermé à clé ?", "Oui, tout est fermé.")])
def test_all_locked_is_about_locks(text, yes) -> None:
    assert ask(text, "list_off", house=closed_house(lampe="on"))["reply"] == yes
    assert ask(text, "list_off", house=closed_house(serrure="unlocked"))["reply"].endswith(": Serrure A")
    assert ask(text, "query_security", house=closed_house(serrure="unlocked"))["reply"] == "Serrure A : déverrouillée"
