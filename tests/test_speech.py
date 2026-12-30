"""La phrase dite après chaque action : elle nomme l'action, l'appareil et la valeur."""
import pytest

from custom_components.assist_fr_offline.core.actions import ACTION_SERVICE
from custom_components.assist_fr_offline.core.readers import ARM_MODES, COLORS
from custom_components.assist_fr_offline.core.speech import _pattern, say

from .test_answers import ask

# Une valeur pour chaque action qui en demande une.
DATA = {
    "cover.set_cover_position": {"position": 40}, "climate.set_temperature": {"temperature": 20.5}, "climate.set_hvac_mode": {"hvac_mode": "heat"},
    "fan.set_percentage": {"percentage": 50}, "media_player.volume_set": {"volume_level": 0.3}, "media_player.volume_mute": {"is_volume_muted": True},
    "select.select_option": {"option": "Éco"}, "input_select.select_option": {"option": "Éco"}, "number.set_value": {"value": 80.0},
    "input_number.set_value": {"value": 80.0}, "todo.add_item": {"item": "pain"}, "todo.update_item": {"item": "pain", "status": "completed"},
}


def said(service, *names, **data):
    calls = [{"service": service, "entity_id": f"x.{i}", "data": data} for i, _ in enumerate(names)]
    return say(calls, {f"x.{i}": name for i, name in enumerate(names)})


@pytest.mark.parametrize(
    "service",
    sorted({s for by_domain in ACTION_SERVICE.values() for s in by_domain.values()} | set(DATA) | {f"alarm_control_panel.{m[1]}" for m in ARM_MODES}
           | {"alarm_control_panel.alarm_disarm", "lock.open", "scene.turn_on", "script.turn_on"}),
)
def test_every_action_has_its_sentence(service) -> None:
    assert _pattern(service, DATA.get(service, {})) is not None
    speech = said(service, "Ficus", **DATA.get(service, {}))
    assert speech.startswith(("J'", "Je ")) and "Ficus" in speech and "{" not in speech and "C'est fait" not in speech


@pytest.mark.parametrize(
    ("service", "data", "name", "speech"),
    [
        ("light.turn_on", {}, "Lampe du salon", "J'allume la lampe du salon."),
        ("light.turn_off", {}, "Applique", "J'éteins l'applique."),
        ("light.turn_on", {"brightness_pct": 30}, "Plafonnier", "Je règle le plafonnier à 30 %."),
        ("light.turn_on", {"brightness_step_pct": 20}, "Plafonnier", "Je monte de 20 % la luminosité du plafonnier."),
        ("light.turn_on", {"brightness_step_pct": -20}, "Iris", "Je baisse de 20 % la luminosité d'Iris."),
        ("light.turn_on", {"rgb_color": COLORS["bleu"]}, "LED cuisine", "Je mets la LED cuisine en bleu."),
        ("light.turn_on", {"color_temp_kelvin": 2700}, "Spots", "Je mets les spots en blanc chaud."),
        ("switch.turn_on", {}, "Prise bureau", "J'allume la prise bureau."),
        ("input_boolean.turn_on", {}, "Mode invité", "J'active le mode invité."),
        ("automation.turn_off", {}, "Arrosage du matin", "Je désactive l'arrosage du matin."),
        ("scene.turn_on", {}, "Cinéma", "Je lance Cinéma."),
        ("siren.turn_on", {}, "Sirène", "Je déclenche la sirène."),
        ("cover.open_cover", {}, "Portail", "J'ouvre le portail."),
        ("cover.stop_cover", {}, "Volet", "J'arrête le volet."),
        ("cover.set_cover_position", {"position": 0}, "Volet", "Je ferme le volet."),
        ("cover.set_cover_position", {"position": 100}, "Volet", "J'ouvre le volet."),
        ("cover.set_cover_position", {"position": 40}, "Volet", "Je mets le volet à 40 %."),
        ("lock.unlock", {}, "Serrure", "Je déverrouille la serrure."),
        ("climate.set_temperature", {"temperature": 20.5}, "Thermostat", "Je règle le thermostat sur 20,5 °C."),
        ("climate.set_hvac_mode", {"hvac_mode": "cool"}, "Clim", "Je passe la clim en mode froid."),
        ("climate.set_hvac_mode", {"hvac_mode": "off"}, "Clim", "J'éteins la clim."),
        ("fan.set_percentage", {"percentage": 50}, "Hotte", "Je règle la hotte à 50 %."),
        ("media_player.media_pause", {}, "TV du salon", "Je mets la TV du salon en pause."),
        ("media_player.volume_up", {}, "Enceinte", "Je monte le son de l'enceinte."),
        ("media_player.volume_down", {}, "Enceintes salon", "Je baisse le son des enceintes salon."),
        ("media_player.volume_set", {"volume_level": 0.3}, "Hotte", "Je règle le son de la hotte à 30 %."),
        ("media_player.volume_mute", {"is_volume_muted": False}, "Ampli", "Je remets le son de l'ampli."),
        ("vacuum.start", {}, "Aspirateur", "Je lance l'aspirateur."),
        ("lawn_mower.dock", {}, "Tondeuse", "Je renvoie la tondeuse à sa base."),
        ("valve.close_valve", {}, "Électrovanne", "Je ferme l'électrovanne."),
        ("button.press", {}, "Sonnette", "J'appuie sur la sonnette."),
        ("button.press", {}, "Redémarrer la box", "J'appuie sur « Redémarrer la box »."),
        ("select.select_option", {"option": "Éco"}, "Lave-vaisselle", "Je mets le lave-vaisselle sur « Éco »."),
        ("number.set_value", {"value": 80.0}, "Limite de charge", "Je règle la limite de charge sur 80."),
        ("todo.add_item", {"item": "pain"}, "Liste de courses", "J'ajoute « pain » à la liste de courses."),
        ("todo.update_item", {"item": "Lait", "status": "completed"}, "Liste de courses", "Je coche « Lait » dans la liste de courses."),
        ("alarm_control_panel.alarm_arm_night", {"code": "1234"}, "Alarme", "J'arme l'alarme en mode nuit."),
        ("alarm_control_panel.alarm_disarm", {"code": "1234"}, "Alarme", "Je désarme l'alarme."),
    ],
)
def test_sentence(service, data, name, speech) -> None:
    assert said(service, name, **data) == speech


def test_several_devices() -> None:
    assert said("light.turn_on", "Lampe", "Ficus") == "J'allume la lampe et Ficus."
    assert said("light.turn_on", "A", "B", "C", "D", "E") == "J'allume A, B, C, D et 1 autre."
    assert said("light.turn_on", "A", "B", "C", "D", "E", "F") == "J'allume A, B, C, D et 2 autres."
    assert said("vacuum.return_to_base", "Robot", "Aspirateur") == "Je renvoie le robot et l'aspirateur à leur base."
    assert said("media_player.volume_up", "Enceinte", "Télé") == "Je monte le son de l'enceinte et de la télé."


def test_several_actions() -> None:
    calls = [{"service": s, "entity_id": e, "data": {}} for s, e in
             (("light.turn_off", "light.a"), ("cover.close_cover", "cover.b"), ("lock.lock", "lock.c"))]
    names = {"light.a": "Lampe", "cover.b": "Volet", "lock.c": "Serrure"}
    assert say(calls[:2], names) == "J'éteins la lampe et je ferme le volet."
    assert say(calls, names) == "J'éteins la lampe, je ferme le volet et je verrouille la serrure."


def test_plan_carries_the_sentence_only_with_calls() -> None:
    assert ask("ouvre le portail", "open")["confirm"] == "J'ouvre le portail."
    assert "confirm" not in ask("ouvre la véranda", "open")
