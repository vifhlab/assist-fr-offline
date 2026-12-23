"""Ne jamais répondre, ni agir, sur autre chose que ce qui est demandé.

Un appareil d'une autre sorte, une pièce ou un étage que la maison n'a pas : on le dit, on ne prend pas ce qui reste.
Les maisons sont tirées au hasard, comme dans test_random_houses.py.
"""
from random import Random

import pytest

from .test_answers import ask, calls
from .test_random_houses import ROOMS, _house
from .test_unknown import ent

FLOORS = [
    ("au ", "Rez-de-chaussée"), ("au ", "RDC"), ("à l'", "Étage"), ("au ", "1er étage"), ("au ", "Deuxième étage"), ("au ", "Sous-sol"),
    ("au ", "Niveau jardin"),
]
# Sortes d'appareils : (ce qu'on dit, domaine, attributs d'un appareil de cette sorte, noms possibles)
KINDS = {
    "tv": ("la télé", "media_player", {"device_class": "tv"}, ["Télé", "Totem"]),
    "speaker": ("l'enceinte", "media_player", {"device_class": "speaker"}, ["Enceinte", "Ficus"]),
    "cool": ("la clim", "climate", {"hvac_modes": ["off", "cool"], "supported_features": 384}, ["Clim", "Nordet"]),
    "heat": ("le radiateur", "climate", {"hvac_modes": ["off", "heat"], "supported_features": 384}, ["Radiateur", "Thermostat"]),
    "hood": ("la hotte", "fan", {}, ["Hotte"]),
    "vmc": ("la VMC", "fan", {}, ["VMC"]),
}


def _floors(rand, areas):
    """Range les pièces sur deux étages, et une pièce sur aucun. Une pièce du même nom qu'un étage passerait avant lui."""
    rooms = {a["name"] for a in areas}
    ground = rand.choice(["RDC", "Rez-de-chaussée"])
    names = rand.sample([f for f in FLOORS if f[1] not in {"RDC", "Rez-de-chaussée"} - {ground} | rooms and not (f[1] == "RDC" and "Rez-de-chaussée" in rooms)], 2)
    floors = [{"id": f"f{i}", "name": name, "aliases": []} for i, (_, name) in enumerate(names)]
    placed = [{**a, "floor": floors[i % 2] if i < len(areas) - 1 else None} for i, a in enumerate(areas)]
    return [link + name for link, name in names], placed


@pytest.mark.parametrize("seed", range(150))
def test_a_floor_is_all_its_rooms(seed) -> None:
    rand = Random(seed)
    rooms, areas, house = _house(rand)
    house += [(ent("cover.essai_porte", "Porte de garage", areas[0]["id"], device_class="garage"), "closed")]
    said, areas = _floors(rand, areas)
    for number, floor in enumerate(said):
        there = {a["id"] for a in areas if a["floor"] and a["floor"]["id"] == f"f{number}"}
        for text, intent, domain in (("éteins les lumières", "turn_off", "light"), ("ouvre les volets", "open", "cover")):
            each = [ask(f"{text} {link}", intent, house=house, areas=areas) for link, _, area in rooms if area in there]
            wanted = {c[1] for one in each for c in calls(one)}
            assert "cover.essai_porte" not in wanted
            out = ask(f"{text} {floor}", intent, house=house, areas=areas)
            assert {c[1] for c in calls(out)} == wanted, (floor, out)
            assert all(e["area"] in there and e["domain"] == domain for e, _ in house if e["entity_id"] in wanted)
        # une pièce de l'étage, précisée ou non par l'étage, est la même demande ; ailleurs, on demande
        for link, name, area in rooms:
            alone = ask(f"éteins les lumières {link}", "turn_off", house=house, areas=areas)
            both = ask(f"éteins les lumières {link} {floor}", "turn_off", house=house, areas=areas)
            if area in there:
                assert calls(both) == calls(alone)
            else:
                assert not calls(both), (name, floor)


@pytest.mark.parametrize("name", ["1er étage", "Premier étage", "Étage 1"])
def test_ways_to_say_a_floor(name) -> None:
    areas = [{"id": "a", "name": "Chambre", "aliases": [], "floor": {"id": "f", "name": name, "aliases": []}}]
    house = [(ent("cover.essai_a", "Volet nord", "a"), "open"), (ent("cover.essai_b", "Volet sud"), "open")]
    for said in ("au premier étage", "au 1er étage", "à l'étage"):
        assert [c[1] for c in calls(ask(f"ferme les volets {said}", "close", house=house, areas=areas))] == ["cover.essai_a"]
    assert not calls(ask("ferme les volets au deuxième étage", "close", house=house, areas=areas))


@pytest.mark.parametrize("seed", range(120))
def test_another_kind_is_never_taken(seed) -> None:
    rand = Random(seed)
    asked, other = rand.sample(sorted(KINDS), 2)
    said, domain, _, _ = KINDS[asked]
    house = [(ent(f"{KINDS[other][1]}.essai_autre", rand.choice(KINDS[other][3]), "a", **KINDS[other][2]), "on"),
             (ent("light.essai_lampe", "Lampe", "a"), "on")]
    areas = [{"id": "a", "name": rand.choice(ROOMS)[1], "aliases": []}]
    assert not calls(ask(f"éteins {said}", "turn_off", house=house, areas=areas))
    reply = ask(f"est-ce que {said} est allumée ?", "query_state", house=house, areas=areas).get("reply", "Je n'ai pas trouvé")
    assert reply.startswith("Je n'ai pas trouvé")
    # la bonne sorte est là aussi, sous n'importe quel nom : c'est elle, et elle seule
    house.append((ent(f"{domain}.essai_bon", rand.choice(KINDS[asked][3]), "a", **KINDS[asked][2]), "on"))
    assert {c[1] for c in calls(ask(f"éteins {said}", "turn_off", house=house, areas=areas))} == {f"{domain}.essai_bon"}


@pytest.mark.parametrize("seed", range(100))
def test_openings_are_not_shutters_or_lamps(seed) -> None:
    rand = Random(seed)
    rooms, areas, house = _house(rand)
    for things, word, kind in (("fenêtres", "Fenêtre", "window"), ("portes", "Porte", "door")):
        text = f"quelles {things} sont ouvertes ?"
        assert ask(text, "list_on", house=house, areas=areas)["reply"] == f"Je n'ai pas trouvé de {things[:-1]}."
        more = [(ent(f"binary_sensor.essai_{i}", f"{word} {i}", area, device_class=kind), rand.choice(["on", "off"]))
                for i, (_, _, area) in enumerate(rooms)]
        for intent, state, nothing in (("list_on", "on", "Rien d'ouvert."), ("list_off", "off", "Rien de fermé.")):
            asked = text if intent == "list_on" else f"quelles {things} sont fermées ?"
            names = ", ".join(e["name"] for e, s in more if s == state)
            assert ask(asked, intent, house=house + more, areas=areas)["reply"] == (names or nothing)


def test_all_closed_says_what_does_not_answer() -> None:
    house = [(ent("binary_sensor.essai_a", "Fenêtre nord", device_class="window"), "off"),
             (ent("binary_sensor.essai_b", "Fenêtre sud", device_class="window"), "unavailable"),
             (ent("lock.essai_c", "Porte de service"), "unlocked"), (ent("lock.essai_d", "Porte de cave"), "locked")]
    out = ask("les fenêtres sont toutes fermées ?", "list_off", house=house)
    assert "tout est fermé" not in out["reply"] and "Indisponible : Fenêtre sud" in out["reply"]
    assert ask("quelles portes sont verrouillées ?", "list_off", house=house)["reply"] == "Porte de cave"
    assert ask("quelles portes sont déverrouillées ?", "list_on", house=house)["reply"] == "Porte de service"


@pytest.mark.parametrize("seed", range(100))
def test_an_unknown_place_is_said(seed) -> None:
    rand = Random(seed)
    rooms, areas, house = _house(rand)
    known = {name for _, name, _ in rooms}
    place = rand.choice([r for r in ("la mezzanine", "le poulailler", "le chalet", "la buanderie") if r[3:].capitalize() not in known])
    for text, intent in ((f"quelle est la température dans {place} ?", "query_temperature"), (f"quelles lumières sont allumées dans {place} ?", "list_on"),
                         (f"est-ce que les volets sont ouverts dans {place} ?", "query_state")):
        out = ask(text, intent, house=house, areas=areas)
        reply = out.get("reply", "Je n'ai pas trouvé")
        assert reply.startswith("Je n'ai pas trouvé"), (text, reply)


def test_a_thermostat_measures_its_room() -> None:
    house = [(ent("climate.essai_t", "Thermostat", "salon", current_temperature=20.5, temperature=19), "heat"),
             (ent("sensor.essai_c", "Sonde", "cuisine", device_class="temperature", unit_of_measurement="°C"), "18")]
    assert ask("quelle température dans le salon ?", "query_temperature", house=house)["reply"] == "Salon : 20.5 °C"
    house.append((ent("sensor.essai_s", "Sonde salon", "salon", device_class="temperature", unit_of_measurement="°C"), "21"))
    assert ask("quelle température dans le salon ?", "query_temperature", house=house)["reply"] == "Salon : 21 °C"


@pytest.mark.parametrize(
    ("text", "intent"),
    [("arrête l'aspirateur", "stop"), ("éteins les tondeuses", "turn_off"), ("quels radiateurs sont allumés ?", "list_on"),
     ("quelles plantes sont allumées ?", "list_on"), ("l'état de la vanne", "query_state")],
)
def test_a_named_type_is_not_replaced(text, intent) -> None:
    house = [(ent("light.essai_a", "Lampe"), "on"), (ent("cover.essai_b", "Volet"), "open"), (ent("switch.essai_c", "Prise"), "on")]
    out = ask(text, intent, house=house)
    assert not out.get("calls") and not any(n in out.get("reply", "") for n in ("Lampe", "Volet", "Prise"))


@pytest.mark.parametrize("count", [6, 7, 9])
def test_a_long_answer_counts_the_rest(count) -> None:
    rest = {6: "", 7: "et 1 autre", 9: "et 3 autres"}[count]
    lamps = [(ent(f"light.essai_{i}", f"Lampe {i}"), "off") for i in range(count)]
    doors = [(ent(f"binary_sensor.essai_{i}", f"Porte {i}", device_class="door"), "off") for i in range(count)]
    for text, intent, house in (("la lampe est éteinte ?", "query_state", lamps), ("la porte est fermée ?", "query_security", doors)):
        reply = ask(text, intent, house=house)["reply"]
        assert reply.endswith(rest) if rest else "autre" not in reply, reply
