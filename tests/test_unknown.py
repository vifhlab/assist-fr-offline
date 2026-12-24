"""Mot inconnu dans une commande : demander au lieu d'agir sur le seul appareil trouvé."""
import pytest

from custom_components.assist_fr_offline.core.brain import Brain

from .conftest import FakeClassifier


def ent(entity_id, name, area=None, aliases=(), **attributes):
    return {"entity_id": entity_id, "domain": entity_id.split(".")[0], "name": name, "area": area, "aliases": list(aliases),
            "exposed": True, "technical": False, "attributes": attributes}


LAMPE = ent("light.a", "Lampe du salon", "salon")
VOLET = ent("cover.v", "Volet", "salon")
CHAUFFAGE = ent("climate.c", "Chauffage", temperature=19, supported_features=384)
GARAGE = ent("cover.g", "Porte de garage", device_class="garage")
PORTAIL = ent("cover.p", "Portail", device_class="gate")
AREAS = [{"id": "salon", "name": "Salon", "aliases": []}, {"id": "chambre", "name": "Chambre", "aliases": []}]


def plan(text, intent, *entities, conf=0.99, areas=AREAS):
    classifier = FakeClassifier()
    classifier.table = {text: (intent, conf)}
    entities = list(entities)
    states = {e["entity_id"]: {"state": "off", "attributes": e["attributes"]} for e in entities}
    return Brain(classifier).process(text, {"areas": areas, "entities": entities, "all": entities}, states)


@pytest.mark.parametrize(
    ("text", "intent", "entity", "word"),
    [
        ("allume la lampe du bureau", "turn_on", LAMPE, "bureau"),
        ("allume la lampe bureau", "turn_on", LAMPE, "bureau"),
        ("dans la véranda, allume la lampe", "turn_on", LAMPE, "véranda"),
        ("monte le chauffage de la salle de bain", "increase", CHAUFFAGE, "salle"),
        ("mets la lampe du bureau en rouge", "set_color", LAMPE, "bureau"),
        ("ferme le volet du garage", "close", VOLET, "garage"),
        ("ouvre le portail", "open", VOLET, "portail"),
        ("ouvre le garage", "open", VOLET, "garage"),
        ("ferme le volet chez Zoé il y a du soleil", "close", VOLET, "Zoé"),
    ],
)
def test_unknown_word_asks(text, intent, entity, word) -> None:
    out = plan(text, intent, entity)
    assert "calls" not in out
    assert out["ask"] is True and out["unknown"][0] == word
    assert out["reply"].startswith(f"Je n'ai pas trouvé « {word} »") or f"« {word} »" in out["reply"]
    assert [c["entity_id"] for c in out["suggestion"]] == [entity["entity_id"]]


@pytest.mark.parametrize(
    ("text", "intent", "entity"),
    [
        ("allume la lampe du salon", "turn_on", LAMPE),
        ("allume la lampe du salon pour les invités", "turn_on", LAMPE),
        ("allume la lampe s'il te plaît", "turn_on", LAMPE),
        ("allume la lampe, il fait sombre dans le couloir", "turn_on", LAMPE),
        ("ferme le volet il y a trop de lumière dans la rue", "close", VOLET),
        ("ferme le volet avant de dormir", "close", VOLET),
        ("ferme le volet du salon", "close", VOLET),
        ("mets le volet à la moitié", "set_position", VOLET),
        ("il fait froid dans la maison, monte le chauffage", "increase", CHAUFFAGE),
        ("mets le chauffage à 20 degrés pour ce soir", "set_temperature", CHAUFFAGE),
        ("mets la lampe en turquoise", "set_color", LAMPE),
        ("ferme la porte de garage", "close", GARAGE),
        ("ferme le garage", "close", GARAGE),
        ("ferme le portail", "close", ent("cover.x", "Entrée voiture", device_class="gate")),
    ],
)
def test_ordinary_sentence_still_acts(text, intent, entity) -> None:
    out = plan(text, intent, entity)
    assert [c["entity_id"] for c in out.get("calls", [])] == [entity["entity_id"]], out
    assert "unknown" not in out


def test_unknown_word_with_several_candidates() -> None:
    """« toutes les lampes du bureau » n'allume pas toutes les lampes de la maison."""
    out = plan("allume toutes les lampes du bureau", "turn_on", LAMPE, ent("light.b", "Lampe de la chambre", "chambre"))
    assert "calls" not in out and "suggestion" not in out
    assert out["reply"] == "Je n'ai pas trouvé « bureau ». Précise : Lampe du salon, Lampe de la chambre ?"


def test_own_name_is_enough() -> None:
    """Un appareil appelé par son nom propre est le bon, même si la pièce citée n'existe pas dans Home Assistant."""
    out = plan("allume la lampe Pistache de la mezzanine", "turn_on", ent("light.p", "Lampe Pistache"), LAMPE)
    assert [c["entity_id"] for c in out["calls"]] == ["light.p"]


def test_alias_is_known() -> None:
    out = plan("allume la lampe du bureau", "turn_on", ent("light.p", "Halogène", aliases=["lampe du bureau"]))
    assert [c["entity_id"] for c in out["calls"]] == ["light.p"]


def test_robot_room_is_where_to_clean() -> None:
    out = plan("lance l'aspirateur dans la cuisine", "vacuum_start", ent("vacuum.r", "Aspirateur"))
    assert [c["service"] for c in out["calls"]] == ["vacuum.start"]


def test_sensitive_question_names_the_action() -> None:
    out = plan("ouvre le portail", "open", PORTAIL)
    assert out["confirm_question"] == "J'ouvre le portail : tu confirmes ?"
    assert [c["service"] for c in out["calls"]] == ["cover.open_cover"]
    out = plan("ouvre le portail du voisin", "open", PORTAIL)
    assert "calls" not in out
    assert out["reply"] == "Je n'ai pas trouvé « voisin ». J'ouvre le portail : tu confirmes ?"
    assert "confirm_question" not in plan("ferme le portail", "close", PORTAIL)


@pytest.mark.parametrize(
    ("text", "intent", "entity", "question"),
    [
        ("déverrouille la porte", "unlock", ent("lock.l", "Porte"), "Je déverrouille la porte : tu confirmes ?"),
        ("arme l'alarme pour la nuit", "alarm_arm", ent("alarm_control_panel.a", "Alarme"), "J'arme l'alarme en mode nuit : tu confirmes ?"),
        ("éteins la caméra", "turn_off", ent("camera.c", "Caméra"), "J'éteins la caméra : tu confirmes ?"),
        ("mets le portail à 30 %", "set_position", PORTAIL, "Je mets le portail à 30 % : tu confirmes ?"),
    ],
)
def test_sensitive_actions(text, intent, entity, question) -> None:
    assert plan(text, intent, entity)["confirm_question"] == question


@pytest.mark.parametrize(
    ("text", "intent", "expected"),
    [
        ("arme l'alarme de l'étage", "alarm_arm", ["alarm_control_panel.a"]),
        ("arme l'alarme étage pour la nuit", "alarm_arm", ["alarm_control_panel.a"]),
        ("désactive l'alarme du jardin code 1234", "alarm_disarm", ["alarm_control_panel.j"]),
        ("arme centrale jardin", "alarm_arm", ["alarm_control_panel.j"]),
        ("désarme centrale étage 0000", "alarm_disarm", ["alarm_control_panel.a"]),
        ("arme centrale étage absence 1234", "alarm_arm", ["alarm_control_panel.a"]),
        ("arme l'alarme", "alarm_arm", []),
        ("arme l'alarme du grenier", "alarm_arm", []),
        ("arme les alarmes étage et jardin", "alarm_arm", []),
    ],
)
def test_alarm_panel_named_in_the_sentence(text, intent, expected) -> None:
    out = plan(text, intent, ent("alarm_control_panel.a", "Centrale Étage"), ent("alarm_control_panel.j", "Centrale Jardin"))
    assert [c["entity_id"] for c in out.get("calls", [])] == expected, out
    if not expected:
        assert out["reply"] == "Précise : Centrale Étage, Centrale Jardin ?"


def test_alarm_panel_called_by_its_full_name() -> None:
    """Le nom entier d'une centrale suffit, sans le mot « alarme »."""
    panels = [ent("alarm_control_panel.a", "Vigie Étage"), ent("alarm_control_panel.j", "Vigie Jardin")]
    assert [c["entity_id"] for c in plan("active vigie étage absence 1234", "alarm_arm", *panels)["calls"]] == ["alarm_control_panel.a"]
    assert plan("active étage absence", "alarm_arm", *panels)["reason"] == "alarme non nommée"
    assert plan("active la maison", "alarm_arm", ent("alarm_control_panel.m", "Maison"))["reason"] == "alarme non nommée"


def test_alarm_panel_with_a_single_word_name() -> None:
    panels = [ent("alarm_control_panel.a", "Alarme"), ent("alarm_control_panel.j", "Jardin")]
    assert [c["entity_id"] for c in plan("arme l'alarme", "alarm_arm", *panels)["calls"]] == ["alarm_control_panel.a"]
    assert [c["entity_id"] for c in plan("arme jardin alarme", "alarm_arm", panels[1], ent("alarm_control_panel.m", "Maison"))["calls"]] == ["alarm_control_panel.j"]


def test_long_list_says_how_many_are_left() -> None:
    out = plan("allume la lampe du grenier", "turn_on", *[ent(f"light.l{i}", f"Lampe {i}") for i in range(7)])
    assert out["reply"].endswith("Lampe 4 ou 2 autres ?")
