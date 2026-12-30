"""Maisons tirées au hasard : une demande pour deux pièces doit donner la même chose que deux demandes d'une pièce.

Ces tests évitent les corrections qui ne marchent que pour l'exemple qui les a fait naître.
"""
from itertools import permutations
from random import Random

import pytest

from custom_components.assist_fr_offline.core.double import VERBS, two_actions

from .test_answers import ask
from .test_unknown import ent

ROOMS = [
    ("du ", "Salon"), ("de la ", "Cuisine"), ("de la ", "Chambre"), ("de la ", "Chambre d'amis"), ("de la ", "Chambre 2"),
    ("de la ", "Chambre parentale"), ("de la ", "Salle de bain"), ("de la ", "Salle à manger"), ("de la ", "Véranda"), ("du ", "Bureau"),
    ("du ", "Grenier"), ("de l'", "Entrée"), ("des ", "Combles"), ("du ", "Rez-de-chaussée"), ("du ", "Garage"), ("de la ", "Terrasse"),
]
WORDS = {"cover": ["Volet", "Store"], "light": ["Lampe", "Plafonnier", "Spot"], "climate": ["Radiateur", "Clim"]}
FREE = ["Grand", "Nord", "Gauche", "Bleue", "Hue 3", "Totem", "Ficus"]
THINGS = {
    "door": ("la porte", "Porte"), "window": ("la fenêtre", "Fenêtre"), "lock": ("la serrure", "Serrure"), "smoke": ("la fumée", "Détecteur de fumée"),
    "moisture": ("la fuite", "Fuite"), "gas": ("le gaz", "Détecteur de gaz"), "gate": ("le portail", "Portail"), "garage": ("le garage", "Porte de garage"),
}
WHENS = [
    "dans 10 minutes", "dans une heure", "dans dix minutes", "dans une demi-heure", "à 18 h", "à 18h30", "à 18:30", "vers 7 heures", "à midi",
    "demain matin", "pendant 5 min", "tous les soirs", "au coucher du soleil", "jusqu'à minuit",
]
SENSORS = {"temperature": ("Thermomètre", "°C"), "humidity": ("Hygromètre", "%")}


def _house(rand: Random):
    rooms = rand.sample(ROOMS, rand.randint(3, 7))
    areas, house = [], []
    for number, (link, room) in enumerate(rooms):
        areas.append({"id": f"a{number}", "name": room, "aliases": []})
        for domain, words in WORDS.items():
            for _ in range(1 if domain == "climate" else rand.randint(0, 3)):
                word, free = rand.choice(words), rand.choice(FREE)
                names = [f"{word} {room}", f"{word} {link}{room}", f"{room} {word.lower()}", f"{word} {room} {free.lower()}", f"{word} {free}"]
                if domain == "light":
                    names.append(free)
                attrs = {"temperature": 19} if domain == "climate" else {}
                house.append((ent(f"{domain}.essai_{len(house)}", rand.choice(names), f"a{number}", **attrs), "on"))
        for kind, (word, unit) in SENSORS.items():
            if rand.random() < 0.7:
                name = rand.choice([f"{word} {room}", f"Sonde {len(house)}"])
                sensor = ent(f"sensor.essai_{len(house)}", name, f"a{number}", device_class=kind, unit_of_measurement=unit)
                house.append((sensor, f"{len(house)}.5"))
    return [(link + room.lower(), room, area["id"]) for (link, room), area in zip(rooms, areas, strict=True)], areas, house


def _openings(rand: Random, rooms):
    house = []
    for kind, (_, word) in THINGS.items():
        domain = "cover" if kind in ("gate", "garage") else "lock" if kind == "lock" else "binary_sensor"
        for _, room, area in rooms:
            if rand.random() < 0.4:
                name = word if domain == "cover" else rand.choice([f"{word} {room}", f"{word} {rand.choice(FREE)} {len(house)}"])
                house.append((ent(f"{domain}.essai_{len(house)}", name, area, device_class=kind), rand.choice(["on", "off"])))
                if domain == "cover":
                    break
    return house


@pytest.mark.parametrize("seed", range(150))
def test_two_things_are_two_questions(seed) -> None:
    """Une question sur deux choses dit ce que diraient deux questions, dans les deux ordres et sans se répéter."""
    rand = Random(seed)
    rooms, areas, _ = _house(rand)
    house = _openings(rand, rooms)
    one, two = rand.sample(sorted(THINGS), 2)
    asked = [THINGS[one][0], THINGS[two][0]]
    if rand.random() < 0.6:  # avec une pièce pour chaque chose, sauf ce qui n'en a pas
        asked = [said if kind in ("gate", "garage") else f"{said} {rand.choice(rooms)[0]}" for kind, said in zip((one, two), asked, strict=True)]
        if "gate" in (one, two) or "garage" in (one, two):
            asked = [THINGS[one][0], THINGS[two][0]]

    def parts(text):
        reply = ask(text, "query_security", house=house, areas=areas).get("reply", "").rstrip(".")
        return [p for p in reply.split(". ") if p and "Je n'ai" not in p], "Je n'ai" in reply

    singles = [parts(f"{said} ?") for said in asked]
    expected = sorted(set(singles[0][0] + singles[1][0]))
    for order in (asked, asked[::-1]):
        found, missing = parts(f"{order[0]} et {order[1]} ?")
        assert sorted(found) == expected, (order, [(e['name'], e['area']) for e, _ in house], [r[1] for r in rooms])
        assert missing == (singles[0][1] or singles[1][1])


def _calls(plan):
    return sorted((c["service"], c["entity_id"], str(c["data"])) for c in plan.get("calls", []))


@pytest.mark.parametrize("seed", range(80))
def test_two_rooms_are_two_requests(seed) -> None:
    rand = Random(seed)
    rooms, areas, house = _house(rand)
    (said1, name1, id1), (said2, name2, id2) = rand.sample(rooms, 2)

    def plan(text, intent):
        return ask(text, intent, house=house, areas=areas)

    for order, intent in (("ferme les volets", "close"), ("éteins les lumières", "turn_off")):
        one, two = plan(f"{order} {said1}", intent), plan(f"{order} {said2}", intent)
        assert _calls(plan(f"{order} {said1} et {said2}", intent)) == sorted(_calls(one) + _calls(two))
        for answer, area in ((one, id1), (two, id2)):
            assert all(e["area"] == area for e, _ in house if e["entity_id"] in answer.get("entities", []))
    for order, intent, values in (
        ("mets les volets", "set_position", ("40 %", "60 %")),
        ("mets les lumières", "set_brightness", ("40 %", "60 %")),
        ("mets le chauffage", "set_temperature", ("20", "18")),
    ):
        singles = [plan(f"{order} {said} à {value}", intent) for said, value in zip((said1, said2), values, strict=True)]
        both = plan(f"{order} {said1} à {values[0]} et {said2} à {values[1]}", intent)
        if all(single.get("calls") for single in singles):
            assert _calls(both) == sorted(_calls(singles[0]) + _calls(singles[1]))
        else:
            assert not both.get("calls")
    for kind, (word, _) in SENSORS.items():
        reply = plan(f"quelle {kind} dans {name1.lower()} et {name2.lower()}", f"query_{kind}")["reply"]
        for name, area in ((name1, id1), (name2, id2)):
            value = [state for e, state in house if e["area"] == area and e["attributes"].get("device_class") == kind]
            if value:
                assert value[0].replace(".", ",") in reply
            else:
                assert name in reply and word.lower() in reply.lower()


def test_any_two_different_verbs_are_refused() -> None:
    for (one, first), (two, second) in permutations(VERBS.items(), 2):
        assert two_actions(f"{one} le salon et {two} la cuisine") is (first != second or first in ("mets", "regle", "passe"))


@pytest.mark.parametrize("seed", range(40))
def test_a_time_never_acts_now(seed) -> None:
    rand = Random(seed)
    rooms, areas, house = _house(rand)
    said = rand.choice(rooms)[0]
    for order, intent in (("ferme les volets", "close"), ("éteins les lumières", "turn_off"), ("mets les volets à 30 %", "set_position")):
        assert "tout de suite" not in ask(f"{order} {said}", intent, house=house, areas=areas).get("reply", "")
        for when in WHENS:
            for text in (f"{order} {said} {when}", f"{when}, {order} {said}"):
                out = ask(text, intent, house=house, areas=areas)
                assert not out.get("calls")
                assert "tout de suite" in out["reply"], text
