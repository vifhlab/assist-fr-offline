"""« En bas », « la température », « à clé » : des mots qui restreignent la demande sans nommer d'appareil.

Les maisons sont tirées au hasard ou réduites à l'essentiel ; aucune ne décrit une maison réelle.
"""
from random import Random

import pytest

from custom_components.assist_fr_offline.core.resolver import number

from .test_answers import ask, calls
from .test_unknown import ent

FLOORS = [("Sous-sol", -1), ("Rez-de-chaussée", 0), ("1er étage", 1), ("2e étage", 2)]
ROOMS = ["Salon", "Cuisine", "Chambre", "Bureau", "Atelier", "Entrée", "Grenier", "Buanderie"]
CLIMATE = {"hvac_modes": ["off", "heat"], "temperature": 20, "current_temperature": 19, "min_temp": 7, "max_temp": 30, "supported_features": 385}


def _tower(rand, floors, by_name=True):
    """Une lampe et un volet dans chaque pièce, deux pièces par étage."""
    rooms = rand.sample(ROOMS, 2 * len(floors))
    areas, house, level_of = [], [], {}
    for i, room in enumerate(rooms):
        name, level = floors[i // 2]
        floor = {"id": f"f{i // 2}", "name": name if by_name else f"Zone {'ABCD'[i // 2]}", "level": None if by_name else level, "aliases": []}
        areas.append({"id": f"r{i}", "name": room, "aliases": [], "floor": floor})
        for domain, state in (("light", "on"), ("cover", "open")):
            house.append((ent(f"{domain}.essai_{i}", f"{'Lampe' if domain == 'light' else 'Volet'} {i}", f"r{i}", supported_features=15), state))
            level_of[f"{domain}.essai_{i}"] = level
    rand.shuffle(areas)
    return areas, house, level_of


@pytest.mark.parametrize("by_name", [True, False])
@pytest.mark.parametrize("seed", range(40))
def test_low_and_high_are_floors(seed, by_name) -> None:
    rand = Random(seed)
    floors = [f for f in FLOORS if f[1] in (0, 1) or rand.random() < 0.5]
    areas, house, level_of = _tower(rand, floors, by_name)
    for text, intent, domain in (("éteins tout {}", "turn_off", "light"), ("éteins les lumières {}", "turn_off", "light"),
                                 ("ferme les volets {}", "close", "cover")):
        for said, there in (("en bas", lambda level: level == 0), ("en haut", lambda level: level > 0)):
            for way in (said, said.replace("en ", "du ")):
                if way.startswith("du") and "tout" in text:
                    continue
                out = ask(text.format(way), intent, house=house, areas=areas)
                wanted = {e for e, level in level_of.items() if e.startswith(domain) and there(level)}
                assert {c[1] for c in calls(out)} == wanted, (text, way, out)


@pytest.mark.parametrize("text, intent", [("éteins tout en bas", "turn_off"), ("ferme les volets du bas", "close"), ("éteins les lumières du haut", "turn_off")])
def test_a_house_without_floors_asks(text, intent) -> None:
    areas, house, _ = _tower(Random(1), FLOORS[1:3])
    out = ask(text, intent, house=house, areas=[{**a, "floor": None} for a in areas])
    assert not calls(out)
    assert ("« bas »" if "bas" in text else "« haut »") in out["reply"]


@pytest.mark.parametrize("text, intent", [("descends les volets en bas", "close"), ("remonte les volets tout en haut", "open"), ("baisse les volets jusqu'en bas", "close")])
def test_low_and_high_can_be_a_direction(text, intent) -> None:
    areas, house, level_of = _tower(Random(2), FLOORS[1:3])
    assert {c[1] for c in calls(ask(text, intent, house=house, areas=areas))} == {e for e in level_of if e.startswith("cover")}


def test_a_device_named_after_low() -> None:
    areas, house, _ = _tower(Random(3), FLOORS[1:3])
    house.append((ent("light.essai_bas", "Lampe du bas", "r3"), "on"))
    assert [c[1] for c in calls(ask("éteins la lampe du bas", "turn_off", house=house, areas=areas))] == ["light.essai_bas"]


ALONE = [
    ("tonds la pelouse", "mower_start", "lawn_mower", {"supported_features": 7}, "docked"),
    ("fais le ménage", "vacuum_start", "vacuum", {"supported_features": 8220}, "docked"),
    ("chanson suivante", "media_next", "media_player", {"supported_features": 20925}, "playing"),
    ("mets pause", "media_pause", "media_player", {"supported_features": 20925}, "playing"),
    ("mets le volume à 30 %", "set_volume", "media_player", {"supported_features": 20925, "volume_level": 0.5}, "playing"),
    ("monte la température", "increase", "climate", CLIMATE, "heat"),
    ("règle la température à 21", "set_temperature", "climate", CLIMATE, "heat"),
]


@pytest.mark.parametrize("text, intent, domain, attributes, state", ALONE)
def test_a_word_that_only_fits_one_device(text, intent, domain, attributes, state) -> None:
    others = [(ent("light.essai_l", "Mirabelle", "a", brightness=100), "on"), (ent("cover.essai_c", "Volet", "a", supported_features=15), "open")]
    one, two = ((ent(f"{domain}.essai_{i}", name, "a", **attributes), state) for i, name in enumerate(("Ficus", "Totem")))
    areas = [{"id": "a", "name": "Salon", "aliases": []}, {"id": "b", "name": "Bureau", "aliases": []}]
    assert {c[1] for c in calls(ask(text, intent, house=[*others, one], areas=areas))} == {f"{domain}.essai_0"}
    assert not calls(ask(text, intent, house=[*others, one, two], areas=areas))
    # sans l'appareil, rien d'autre ne le remplace
    assert not calls(ask(text, intent, house=others, areas=areas))
    if domain not in ("vacuum", "lawn_mower"):  # pour eux, le lieu dit où passer
        assert not calls(ask(f"{text} dans le bureau", intent, house=[*others, one], areas=areas))
        assert "véranda" in ask(f"{text} dans la véranda", intent, house=[*others, one], areas=areas)["reply"]


def test_a_room_that_is_also_a_type() -> None:
    areas = [{"id": "g", "name": "Garage", "aliases": []}]
    door = (ent("cover.essai_g", "Porte du garage", "g", device_class="garage", supported_features=11), "closed")
    heater = (ent("climate.essai_h", "Radiateur", "g", **CLIMATE), "heat")
    for text, intent in (("monte le chauffage dans le garage", "increase"), ("allume la lumière du garage", "turn_on")):
        out = ask(text, intent, house=[door], areas=areas)
        assert not calls(out), out
    assert {c[1] for c in calls(ask("monte le chauffage dans le garage", "increase", house=[door, heater], areas=areas))} == {"climate.essai_h"}
    assert "porte du garage" in ask("ouvre la porte du garage", "open", house=[door, heater], areas=areas)["confirm_question"]


def test_a_device_named_like_its_room() -> None:
    areas = [{"id": "a", "name": "Chambre", "aliases": []}]
    house = [(ent("light.essai_a", "Mirabelle", "a"), "on"), (ent("media_player.essai_a", "Chambre", "a"), "playing"),
             (ent("media_player.essai_b", "Ficus", "a"), "playing")]
    assert {c[1] for c in calls(ask("éteins la lumière de la chambre", "turn_off", house=house, areas=areas))} == {"light.essai_a"}


def test_a_room_and_a_number_do_not_say_what_to_set() -> None:
    areas = [{"id": "a", "name": "Salon", "aliases": []}]
    house = [(ent("light.essai_a", "Mirabelle", "a"), "on"), (ent("cover.essai_a", "Ficus", "a", supported_features=15), "open")]
    assert not calls(ask("salon à 30 %", "set_position", house=house, areas=areas))
    assert {c[1] for c in calls(ask("salon à 30 %", "set_position", house=house[1:], areas=areas))} == {"cover.essai_a"}


@pytest.mark.parametrize("key", ["clé", "clef"])
def test_locked_is_read_on_the_lock(key) -> None:
    areas = [{"id": "a", "name": "Entrée", "aliases": []}]
    sensor = (ent("binary_sensor.essai_a", "Porte d'entrée", "a", device_class="door"), "off")
    text = f"la porte d'entrée est fermée à {key} ?"
    assert ask(text, "query_security", house=[sensor], areas=areas)["reply"] == "Je n'ai pas trouvé de serrure."
    for area in ("a", None):
        lock = (ent("lock.essai_a", "Porte d'entrée", area), "locked")
        assert ask(text, "query_security", house=[sensor, lock], areas=areas)["reply"] == "Porte d'entrée : verrouillée"


@pytest.mark.parametrize("text, reply", [
    ("Basile est rentré ?", "Je n'ai pas trouvé « Basile »."), ("où est Basile", "Je n'ai pas trouvé « Basile »."),
    ("est-ce que Basile est à la maison ?", "Je n'ai pas trouvé « Basile »."), ("Zoé est rentrée ?", "Zoé : à la maison"),
    ("Zoé et Basile sont là ?", "Je n'ai pas trouvé « Basile ». Zoé : à la maison"),
    ("Chouquette est là ?", "Zoé : à la maison"),
    ("combien de personnes sont à la maison ?", "Zoé : à la maison, Tom : pas à la maison"),
    ("il y a quelqu'un à la maison ?", "Zoé : à la maison, Tom : pas à la maison"),
    ("la maison est vide ?", "Zoé : à la maison, Tom : pas à la maison"),
])
def test_someone_unknown_is_said(text, reply) -> None:
    people = [({**ent("person.essai_z", "Zoé"), "aliases": ["Chouquette"]}, "home"), (ent("person.essai_t", "Tom"), "not_home")]
    assert ask(text, "query_presence", house=people)["reply"] == reply


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("passe le thermostat de la chambre 1 à 21", 21), ("passe le thermostat de la chambre 1 a 21 please", 21), ("thermostat 2 sur 19,5", 19.5),
        ("mets à 21 le thermostat 1", 21), ("mets 21 dans la chambre 1", 21), ("mets la chambre 1 à 21 à 8 heures", 21), ("baisse le radiateur 3 de 2", 2),
        ("mets à 8 le thermostat 1 à 21 degrés", 21), ("thermostat 19", 19),
    ],
)
def test_the_value_follows_its_preposition(text, value) -> None:
    assert number(text)[0] == value
