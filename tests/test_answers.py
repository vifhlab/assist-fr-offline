"""Logique des réponses : une phrase dite dans une maison inventée, et ce qui doit en sortir.

L'intention est donnée par la table : ces tests ne disent rien de la compréhension, qui dépend du modèle.
"""
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.assist_fr_offline.const import DOMAINS
from custom_components.assist_fr_offline.core.brain import Brain
from custom_components.assist_fr_offline.core.double import settings, two_actions
from custom_components.assist_fr_offline.core.later import for_later
from custom_components.assist_fr_offline.core.readers import since

from .conftest import FakeClassifier
from .test_unknown import ent

NOW = datetime(2027, 3, 9, 14, 5, tzinfo=timezone(timedelta(hours=1)))  # un mardi
ROOMS = ("salon", "cuisine", "chambre", "garage", "bureau")
AREAS = [{"id": r, "name": r.capitalize(), "aliases": []} for r in ROOMS]
CELSIUS = {"device_class": "temperature", "unit_of_measurement": "°C"}

HOUSE = [
    (ent("light.essai_salon", "Lampe du salon", "salon", brightness=128), "on"),
    (ent("light.essai_plafond", "Plafonnier", "salon"), "off"),
    (ent("light.essai_cuisine", "Lampe de la cuisine", "cuisine"), "on"),
    (ent("light.essai_bureau", "Lampe du bureau", "bureau"), "unavailable"),
    (ent("cover.essai_salon", "Volet du salon", "salon", current_position=40), "open"),
    (ent("cover.essai_cuisine", "Volet de la cuisine", "cuisine", current_position=0), "closed"),
    (ent("cover.essai_portail", "Portail", device_class="gate"), "closed"),
    (ent("cover.essai_garage", "Porte de garage", "garage", device_class="garage"), "open"),
    (ent("climate.essai_clim", "Clim du salon", "salon", temperature=21, supported_features=384), "cool"),
    (ent("climate.essai_radiateur", "Radiateur chambre", "chambre", supported_features=1), "heat"),
    (ent("fan.essai_chambre", "Ventilateur", "chambre"), "off"),
    (ent("media_player.essai_tele", "Télé", "salon"), "playing"),
    (ent("media_player.essai_enceinte", "Enceinte cuisine", "cuisine"), "idle"),
    (ent("vacuum.essai_robot", "Aspirateur"), "docked"),
    (ent("lawn_mower.essai_tonte", "Tondeuse"), "docked"),
    (ent("valve.essai_jardin", "Vanne du jardin"), "closed"),
    (ent("switch.essai_bureau", "Prise bureau", "bureau"), "on"),
    (ent("button.essai_imprimante", "Redémarrer imprimante"), "unknown"),
    (ent("select.essai_lave", "Lave-vaisselle programme", "cuisine", options=["Éco", "Intensif", "Rapide 30"]), "Éco"),
    (ent("number.essai_charge", "Limite charge voiture", min=50, max=100), "80"),
    (ent("automation.essai_soir", "Automatisation du soir"), "on"),
    (ent("scene.essai_film", "Soirée film"), "unknown"),
    (ent("scene.essai_lecture", "Soirée lecture"), "unknown"),
    (ent("script.essai_depart", "Départ"), "off"),
    (ent("lock.essai_entree", "Serrure entrée", supported_features=1), "locked"),
    (ent("lock.essai_cave", "Serrure cave", code_format="number"), "locked"),
    (ent("alarm_control_panel.essai_maison", "Centrale", code_format="number", supported_features=7), "disarmed"),
    (ent("sensor.essai_t_salon", "Thermomètre salon", "salon", **CELSIUS), "20.54"),
    (ent("sensor.essai_t_chambre", "Thermomètre chambre", "chambre", **CELSIUS), "18"),
    (ent("sensor.essai_h_salon", "Hygromètre salon", "salon", device_class="humidity", unit_of_measurement="%"), "45"),
    (ent("sensor.essai_co2", "CO2 chambre", "chambre", device_class="carbon_dioxide", unit_of_measurement="ppm"), "812"),
    (ent("sensor.essai_puissance", "Puissance maison", device_class="power", unit_of_measurement="W"), "1240.2"),
    (ent("sensor.essai_batterie", "Batterie aspirateur", device_class="battery", unit_of_measurement="%"), "87"),
    (ent("sensor.essai_lessive", "Durée lessive", device_class="duration", unit_of_measurement="s"), "5400"),
    (ent("binary_sensor.essai_entree", "Porte d'entrée", "salon", device_class="door"), "off"),
    (ent("binary_sensor.essai_fenetre", "Fenêtre chambre", "chambre", device_class="window"), "on"),
    (ent("binary_sensor.essai_fumee", "Détecteur de fumée", "cuisine", device_class="smoke"), "off"),
    (ent("binary_sensor.essai_fuite", "Fuite cuisine", "cuisine", device_class="moisture"), "on"),
    (ent("weather.essai_maison", "Maison", temperature=12.3, temperature_unit="°C", humidity=70), "partlycloudy"),
    (ent("person.essai_zoe", "Zoé Exemple"), "home"),
    (ent("person.essai_tom", "Tom Exemple"), "not_home"),
    (ent("todo.essai_courses", "Liste de courses"), "2"),
    (ent("todo.essai_bricolage", "Bricolage"), "0"),
    (ent("calendar.essai_famille", "Famille"), "off"),
    (ent("calendar.essai_travail", "Travail"), "off"),
]
ITEMS = {
    "todo.essai_courses": [("Pain", "needs_action"), ("Lait", "completed"), ("Café moulu", "needs_action")],
    "todo.essai_bricolage": [("Vis", "completed")],
}
EVENTS = [
    ("calendar.essai_famille", "2027-03-09T18:30:00+01:00", "Piscine"),
    ("calendar.essai_famille", "2027-03-10", "Anniversaire"),
    ("calendar.essai_travail", "2027-03-10T09:00:00+01:00", "Réunion"),
    ("calendar.essai_famille", "2027-03-14T12:00:00+01:00", "Repas"),
]


class Readings:
    """Ce que Home Assistant répondrait aux lectures."""

    def now(self):
        return NOW

    def todo_items(self, entity_id):
        return [{"summary": s, "status": status} for s, status in ITEMS[entity_id]]

    def forecast(self, entity_id):
        return [
            {"condition": "sunny", "temperature": 15.4, "templow": 5},
            {"condition": "rainy", "temperature": 11, "templow": 4, "precipitation_probability": 80},
        ]

    def calendar_events(self, entity_ids, start, end):
        def inside(day):
            day = day if "T" in day else day + "T00:00:00+01:00"
            return datetime.fromisoformat(start) <= datetime.fromisoformat(day) < datetime.fromisoformat(end)

        return {e: {"events": [{"start": d, "summary": s} for c, d, s in EVENTS if c == e and inside(d)]} for e in entity_ids}


def ask(text, intent, house=HOUSE, conf=0.99, areas=AREAS, **changes):
    """Le plan pour une phrase. `changes` remplace l'état d'une entité : cover_essai_portail="open"."""
    classifier = FakeClassifier()
    classifier.table = {text: (intent, conf)}
    everything = [e for e, _ in house]
    states = {
        e["entity_id"]: {
            "state": changes.get(e["entity_id"].replace(".", "_"), state),
            "attributes": e["attributes"],
            "last_changed": datetime.now(timezone.utc).isoformat(),
        }
        for e, state in house
    }
    reg = {"areas": areas, "entities": [e for e in everything if e["domain"] in DOMAINS], "all": everything}
    return Brain(classifier).process(text, reg, states, io=Readings())


def calls(out):
    return [(c["service"], c["entity_id"], c["data"]) for c in out.get("calls", [])]


@pytest.mark.parametrize(
    ("intent", "text", "service", "entities", "data"),
    [
        # allumer, éteindre
        ("turn_on", "allume le salon", "light.turn_on", ["light.essai_salon", "light.essai_plafond"], {}),
        ("turn_on", "allume la cuisine et le salon", "light.turn_on", ["light.essai_salon", "light.essai_plafond", "light.essai_cuisine"], {}),
        ("turn_off", "éteins tout", "light.turn_off", ["light.essai_salon", "light.essai_plafond", "light.essai_cuisine", "light.essai_bureau"], {}),
        ("turn_on", "allume la prise bureau", "switch.turn_on", ["switch.essai_bureau"], {}),
        ("turn_off", "éteins la télé", "media_player.turn_off", ["media_player.essai_tele"], {}),
        ("turn_off", "éteins la clim", "climate.turn_off", ["climate.essai_clim"], {}),
        ("turn_off", "éteins le radiateur de la chambre", "climate.set_hvac_mode", ["climate.essai_radiateur"], {"hvac_mode": "off"}),
        # régler
        ("increase", "monte la lumière du salon", "light.turn_on", ["light.essai_salon", "light.essai_plafond"], {"brightness_step_pct": 20}),
        ("decrease", "baisse la lampe du salon", "light.turn_on", ["light.essai_salon"], {"brightness_step_pct": -20}),
        ("decrease", "baisse la clim", "climate.set_temperature", ["climate.essai_clim"], {"temperature": 20}),
        ("increase", "monte le son de la télé", "media_player.volume_up", ["media_player.essai_tele"], {}),
        ("set_brightness", "mets la lampe du salon à 40 %", "light.turn_on", ["light.essai_salon"], {"brightness_pct": 40}),
        ("set_brightness", "lampe du salon au minimum", "light.turn_on", ["light.essai_salon"], {"brightness_pct": 1}),
        ("set_brightness", "mets la lampe du salon à fond", "light.turn_on", ["light.essai_salon"], {"brightness_pct": 100}),
        ("set_color", "mets la lampe du salon en bleu", "light.turn_on", ["light.essai_salon"], {"rgb_color": [0, 0, 255]}),
        ("set_color", "mets la lampe du salon en blanc chaud", "light.turn_on", ["light.essai_salon"], {"color_temp_kelvin": 2700}),
        ("set_color", "mets la lampe du salon en blanc", "light.turn_on", ["light.essai_salon"], {"rgb_color": [255, 255, 255]}),
        ("set_temperature", "mets la clim à 20,5 degrés", "climate.set_temperature", ["climate.essai_clim"], {"temperature": 20.5}),
        ("set_mode", "mets le radiateur de la chambre en auto", "climate.set_hvac_mode", ["climate.essai_radiateur"], {"hvac_mode": "auto"}),
        ("set_fan_speed", "mets le ventilateur à fond", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 100}),
        ("set_fan_speed", "mets le ventilateur vitesse 2", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 67}),
        ("set_fan_speed", "mets le ventilateur en vitesse 4", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 80}),
        ("set_fan_speed", "mets le ventilateur à vitesse moyenne", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 66}),
        ("set_fan_speed", "ventilateur à 35 %", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 35}),
        ("set_fan_speed", "ventilateur au minimum", "fan.set_percentage", ["fan.essai_chambre"], {"percentage": 20}),
        ("select_option", "mets le lave-vaisselle programme sur rapide 30", "select.select_option", ["select.essai_lave"], {"option": "Rapide 30"}),
        ("set_number", "limite la charge de la voiture à 90", "number.set_value", ["number.essai_charge"], {"value": 90.0}),
        # volets et vannes
        ("open", "ouvre les volets", "cover.open_cover", ["cover.essai_salon", "cover.essai_cuisine"], {}),
        ("close", "ferme le volet de la cuisine", "cover.close_cover", ["cover.essai_cuisine"], {}),
        ("stop", "arrête le volet du salon", "cover.stop_cover", ["cover.essai_salon"], {}),
        ("set_position", "mets le volet du salon à 30 %", "cover.set_cover_position", ["cover.essai_salon"], {"position": 30}),
        ("set_position", "ouvre le volet du salon à moitié", "cover.set_cover_position", ["cover.essai_salon"], {"position": 50}),
        ("set_position", "entrouvre le volet du salon", "cover.set_cover_position", ["cover.essai_salon"], {"position": 30}),
        ("valve_open", "ouvre la vanne du jardin", "valve.open_valve", ["valve.essai_jardin"], {}),
        # son
        ("media_mute", "coupe le son de la télé", "media_player.volume_mute", ["media_player.essai_tele"], {"is_volume_muted": True}),
        ("media_unmute", "remets le son de la télé", "media_player.volume_mute", ["media_player.essai_tele"], {"is_volume_muted": False}),
        ("set_volume", "mets le volume de la télé à 30", "media_player.volume_set", ["media_player.essai_tele"], {"volume_level": 0.3}),
        ("media_next", "morceau suivant sur l'enceinte cuisine", "media_player.media_next_track", ["media_player.essai_enceinte"], {}),
        # le reste
        ("vacuum_start", "renvoie l'aspirateur à la base", "vacuum.return_to_base", ["vacuum.essai_robot"], {}),
        ("mower_dock", "rentre la tondeuse", "lawn_mower.dock", ["lawn_mower.essai_tonte"], {}),
        ("press_button", "redémarrer imprimante", "button.press", ["button.essai_imprimante"], {}),
        ("automation_off", "désactive l'automatisation du soir", "automation.turn_off", ["automation.essai_soir"], {}),
        ("activate", "lance la scène soirée film", "scene.turn_on", ["scene.essai_film"], {}),
        ("activate", "active départ", "script.turn_on", ["script.essai_depart"], {}),
        ("lock", "verrouille la serrure cave", "lock.lock", ["lock.essai_cave"], {}),
        # listes
        ("todo_add", "ajoute du pain à la liste de courses", "todo.add_item", ["todo.essai_courses"], {"item": "pain"}),
        ("todo_add", "rajoute 6 yaourts sur la liste", "todo.add_item", ["todo.essai_courses"], {"item": "6 yaourts"}),
        ("todo_add", "mets de l'huile d'olive sur ma liste", "todo.add_item", ["todo.essai_courses"], {"item": "huile d'olive"}),
        ("todo_add", "ajoute des vis à la liste bricolage", "todo.add_item", ["todo.essai_bricolage"], {"item": "vis"}),
        ("todo_complete", "j'ai acheté le café", "todo.update_item", ["todo.essai_courses"], {"item": "Café moulu", "status": "completed"}),
        ("todo_complete", "coche le pain", "todo.update_item", ["todo.essai_courses"], {"item": "Pain", "status": "completed"}),
    ],
)
def test_action(intent, text, service, entities, data) -> None:
    out = ask(text, intent)
    assert calls(out) == [(service, e, data) for e in entities], out
    assert "confirm_question" not in out or out["confirm_question"] is None


@pytest.mark.parametrize(
    ("intent", "text", "call", "question"),
    [
        ("open", "ouvre la porte de garage", ("cover.open_cover", "cover.essai_garage", {}), "J'ouvre la porte de garage"),
        ("open", "tu peux ouvrir le portail ?", ("cover.open_cover", "cover.essai_portail", {}), "J'ouvre le portail"),
        ("open", "ouvre la serrure entrée", ("lock.open", "lock.essai_entree", {}), "J'ouvre la serrure entrée"),
        ("unlock", "déverrouille la serrure entrée", ("lock.unlock", "lock.essai_entree", {}), "Je déverrouille la serrure entrée"),
        ("unlock", "déverrouille la serrure cave 1234", ("lock.unlock", "lock.essai_cave", {"code": "1234"}), "Je déverrouille la serrure cave"),
        ("alarm_arm", "arme l'alarme 1234", ("alarm_control_panel.alarm_arm_away", "alarm_control_panel.essai_maison", {"code": "1234"}), "J'arme la centrale en mode absence"),
        ("alarm_arm", "arme l'alarme nuit 1234", ("alarm_control_panel.alarm_arm_night", "alarm_control_panel.essai_maison", {"code": "1234"}), "J'arme la centrale en mode nuit"),
    ],
)
def test_sensitive_action_asks_first(intent, text, call, question) -> None:
    out = ask(text, intent)
    assert calls(out) == [call]
    assert out["confirm_question"] == f"{question} : tu confirmes ?"


@pytest.mark.parametrize(
    ("intent", "text", "reply"),
    [
        # état
        ("query_state", "est-ce que la lampe du salon est allumée", "Lampe du salon : allumé à 50 %"),
        ("query_state", "le volet du salon est ouvert ?", "Volet du salon : ouvert à 40 %"),
        ("query_state", "la lampe du bureau est allumée ?", "Lampe du bureau : indisponible"),
        ("query_state", "où est l'aspirateur", "Aspirateur : à la base"),
        ("list_on", "quelles lumières sont allumées", "Lampe du salon, Lampe de la cuisine"),
        ("list_on", "combien de lumières sont allumées", "2 : Lampe du salon, Lampe de la cuisine"),
        ("list_on", "quels appareils sont allumés dans la chambre", "Aucun appareil allumé ou ouvert."),
        ("list_off", "quelles lampes sont éteintes", "Aucun appareil éteint ou fermé."),
        ("list_off", "quels volets sont fermés", "Volet de la cuisine"),
        ("list_off", "toutes les lumières sont éteintes ?", "Non, encore allumé ou ouvert : Lampe du salon, Lampe de la cuisine"),
        # capteurs
        ("query_temperature", "quelle température", "Salon 20.5, Chambre 18"),
        ("query_temperature", "il fait combien dans la chambre", "Chambre : 18 °C"),
        ("query_humidity", "humidité du salon", "Salon : 45 %"),
        ("query_sensor", "co2 de la chambre", "CO2 chambre : 812 ppm"),
        ("query_sensor", "consommation de la maison", "Puissance maison : 1240 W"),
        ("query_sensor", "batterie de l'aspirateur", "Batterie aspirateur : 87 %"),
        ("query_sensor", "durée de la lessive", "Durée lessive : 90 min"),
        # sécurité
        ("query_security", "alarme ?", "Centrale : désarmée"),
        ("query_security", "la porte d'entrée est fermée ?", "Porte d'entrée : fermée"),
        ("query_security", "le portail est ouvert ?", "Portail : fermé"),
        ("query_security", "y a-t-il une fuite", "Fuite cuisine : ALERTE"),
        ("query_security", "la serrure entrée est verrouillée ?", "Serrure entrée : verrouillée"),
        ("alarm_arm", "l'alarme est armée ?", "Centrale : désarmée"),
        ("unlock", "la serrure entrée est déverrouillée ?", "Serrure entrée : verrouillée"),
        # météo, présence, heure
        ("query_weather", "quel temps fait-il", "Météo : partiellement nuageux, 12.3°C, humidité 70 %"),
        ("query_weather", "va-t-il pleuvoir aujourd'hui", "Aujourd'hui : ensoleillé, max 15°, min 5°"),
        ("query_weather", "quel temps demain", "Demain : pluie, max 11°, min 4°, pluie 80 %"),
        ("query_presence", "qui est là", "Zoé : à la maison, Tom : pas à la maison"),
        ("query_presence", "Tom est là ?", "Tom : pas à la maison"),
        ("time", "quelle heure est-il", "Il est 14:05"),
        ("time", "quel jour on est", "Nous sommes le mardi 9 mars 2027"),
        # agenda et listes
        ("calendar_query", "qu'est-ce que j'ai aujourd'hui", "18:30 Piscine"),
        ("calendar_query", "qu'est-ce que j'ai demain", "10/03 Anniversaire; 09:00 Réunion"),
        ("calendar_query", "qu'est-ce que j'ai après-demain", "Rien de prévu (après-demain)."),
        ("calendar_query", "prochain rendez-vous", "09/03 18:30 Piscine"),
        ("calendar_query", "agenda de la semaine", "09/03 18:30 Piscine; 10/03 Anniversaire; 10/03 09:00 Réunion; 14/03 12:00 Repas"),
        ("todo_list", "qu'est-ce qu'il y a sur la liste de courses", "Liste de courses : Pain, Café moulu"),
        ("todo_list", "liste bricolage", "Bricolage : vide"),
        ("todo_complete", "barre le lait de la liste", "lait : pas dans Liste de courses."),
    ],
)
def test_reply(intent, text, reply) -> None:
    out = ask(text, intent)
    assert out["reply"] == reply
    assert calls(out) == []


@pytest.mark.parametrize(
    ("intent", "text", "reply"),
    [
        ("media_mute", "coupe le son", "Précise : Télé, Enceinte cuisine ?"),
        ("activate", "lance soirée", "Précise : Soirée film, Soirée lecture ?"),
        ("turn_on", "allume le radiateur de la chambre", "Précise le mode pour Radiateur chambre : chauffage, froid, auto ?"),
        ("unlock", "déverrouille la serrure cave", "Code requis : déverrouille Serrure cave <code>"),
        ("alarm_arm", "arme l'alarme nuit", "Code requis : arme Centrale nuit <code>"),
    ],
)
def test_asks_for_what_is_missing(intent, text, reply) -> None:
    out = ask(text, intent)
    assert out["ask"] is True and out["reply"] == reply
    assert calls(out) == []


@pytest.mark.parametrize(
    ("intent", "text"),
    [
        ("set_color", "mets la lampe du salon en marron"),
        ("set_position", "mets le volet du salon à 150 %"),
        ("set_number", "limite charge voiture à 20"),  # sous le minimum
        ("activate", "lance la scène plage"),
        ("open", "je peux ouvrir le portail ?"),
        ("turn_on", "est-ce que je peux allumer la lampe du salon"),
        ("alarm_disarm", "désactive le réveil"),
        ("query_sensor", "niveau de radon"),
        ("query_state", "état du salon"),
    ],
)
def test_does_nothing_and_says_why(intent, text) -> None:
    out = ask(text, intent)
    assert out["handled"] is False and out["reason"]
    assert calls(out) == []


LAMP_2 = (ent("light.essai_2", "Lampe 2", "chambre"), "off")
SPEAKER = (ent("media_player.essai_radio", "Radio", "bureau", volume_level=0.5), "playing")


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("mets la clim en chauffage", "heat"),
        ("mets la clim en auto", "auto"),
        ("mets en auto la clim", "auto"),
        ("passe la clim en mode sec", "dry"),
        ("mets la clim sur off", "off"),
        ("mets le chauffage du salon en auto", "auto"),
        ("mets la clim en froid", "cool"),
        ("mets la clim", "cool"),
        ("mets la clim en mode éco", None),  # mode inconnu : ne pas en choisir un autre
    ],
)
def test_device_name_is_not_the_mode(text, mode) -> None:
    expected = [("climate.set_hvac_mode", "climate.essai_clim", {"hvac_mode": mode})] if mode else []
    assert calls(ask(text, "set_mode")) == expected


@pytest.mark.parametrize(
    ("text", "percent"),
    [
        ("mets la lampe 2 à 50 %", 50),
        ("mets la lampe 2 à 50", 50),
        ("mets la lampe 2 à 2 %", 2),
        ("mets la lampe 2", None),
    ],
)
def test_device_number_is_not_the_value(text, percent) -> None:
    expected = [("light.turn_on", "light.essai_2", {"brightness_pct": percent})] if percent else []
    assert calls(ask(text, "set_brightness", [*HOUSE, LAMP_2])) == expected


@pytest.mark.parametrize(
    ("intent", "text", "service", "data"),
    [
        ("decrease", "baisse la clim de 2 degrés", "climate.set_temperature", {"temperature": 19}),
        ("increase", "monte la clim de 3 degrés", "climate.set_temperature", {"temperature": 24}),
        ("increase", "monte la clim à 23", "climate.set_temperature", {"temperature": 23}),
        ("decrease", "baisse la lampe du salon de 10 %", "light.turn_on", {"brightness_step_pct": -10}),
        ("increase", "monte la lampe du salon à 80 %", "light.turn_on", {"brightness_pct": 80}),
        ("decrease", "baisse le volet du salon à 30", "cover.set_cover_position", {"position": 30}),
        ("increase", "monte le volet du salon de 20 %", "cover.set_cover_position", {"position": 60}),
        ("decrease", "baisse le volet du salon", "cover.close_cover", {}),
        ("increase", "monte la radio à 40", "media_player.volume_set", {"volume_level": 0.4}),
        ("decrease", "baisse la radio de 10 %", "media_player.volume_set", {"volume_level": 0.4}),
        ("increase", "monte la télé de 10 %", "media_player.volume_up", {}),  # volume actuel inconnu : un pas
    ],
)
def test_step_follows_the_number(intent, text, service, data) -> None:
    assert [(s, d) for s, _, d in calls(ask(text, intent, [*HOUSE, SPEAKER]))] == [(service, data)]


@pytest.mark.parametrize(("intent", "text"), [("decrease", "baisse la clim de 50"), ("increase", "monte la lampe du salon de 200 %")])
def test_absurd_step_is_refused(intent, text) -> None:
    assert calls(ask(text, intent)) == []


@pytest.mark.parametrize(
    ("intent", "text", "item"),
    [
        ("todo_add", "ajoute des œufs aux courses", "œufs"),
        ("todo_add", "ajoute du lait dans les courses", "lait"),
        ("todo_add", "ajoute à la liste de courses du sel", "sel"),
        ("todo_add", "note d'acheter du beurre", "beurre"),
        ("todo_add", "penser à acheter du sel", "sel"),
        ("todo_add", "achète du sel", "sel"),
        ("todo_add", "ajoute un sac de courses à la liste", "sac de courses"),
        ("todo_add", "liste de courses", None),
        ("todo_complete", "enlève le pain des courses", "Pain"),
        ("todo_complete", "barre le pain de ma liste de courses", "Pain"),
    ],
)
def test_item_without_the_words_around_it(intent, text, item) -> None:
    assert [d["item"] for _, _, d in calls(ask(text, intent))] == ([item] if item else [])


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("quel temps après-demain", "Après-demain : neige, max 1°, min -3°"),
        ("quel temps demain après-midi", "Demain : pluie, max 11°, min 4°, pluie 80 %"),
        ("quel temps mercredi", "Mercredi : pluie, max 11°, min 4°, pluie 80 %"),
        ("quel temps samedi", "Pas de prévision météo pour samedi."),
        ("quel temps mardi", "Pas de prévision météo pour mardi."),  # dit un mardi : le prochain
    ],
)
@pytest.mark.parametrize("dated", [False, True])
def test_weather_of_the_asked_day(monkeypatch, text, reply, dated) -> None:
    days = [*Readings().forecast(""), {"condition": "snowy", "temperature": 1, "templow": -3}]
    if dated:  # minuit à Paris, écrit en temps universel ; et la prévision d'aujourd'hui n'est plus fournie
        days = [{**d, "datetime": f"2027-03-{8 + i:02d}T23:00:00+00:00"} for i, d in enumerate(days)][1:]
    monkeypatch.setattr(Readings, "forecast", lambda self, entity_id: days)
    assert ask(text, "query_weather")["reply"] == reply


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("agenda travail demain", "09:00 Réunion"),
        ("agenda de la famille dimanche", "12:00 Repas"),
        ("qu'est-ce que j'ai samedi", "Rien de prévu (samedi)."),
        ("agenda travail", "Rien de prévu (aujourd'hui)."),
    ],
)
def test_calendar_and_day_are_the_asked_ones(text, reply) -> None:
    assert ask(text, "calendar_query")["reply"] == reply


def test_outside_is_not_a_room() -> None:
    text = "il fait combien dehors"
    assert ask(text, "query_temperature")["reply"] == "Dehors, d'après la météo : 12.3 °C"
    assert ask("humidité extérieure", "query_humidity")["reply"] == "Dehors, d'après la météo : 70 %"
    no_weather = [x for x in HOUSE if x[0]["domain"] != "weather"]
    assert ask(text, "query_temperature", no_weather)["reply"] == "Aucun thermomètre extérieur exposé à Assist."
    sensor = (ent("sensor.essai_t_ext", "Température extérieure", **CELSIUS), "7")
    assert ask(text, "query_temperature", [*HOUSE, sensor])["reply"] == "Température extérieure : 7 °C"


def test_open_gate_is_never_left_out() -> None:
    text = "le portail et le garage sont fermés ?"
    assert ask(text, "query_security")["reply"] == "Portail : fermé. Porte de garage : ouvert"
    opened = ask("bilan de la maison", "summary", cover_essai_portail="open")["reply"]
    assert opened == "Alarme Centrale : désarmée. Ouvert : Portail, Porte de garage, Fenêtre chambre. ALERTE : Fuite cuisine. Lumières allumées : 2"
    panel = (ent("alarm_control_panel.essai_a", "Alarme étage"), "armed_night")
    assert ask("bilan", "summary", [panel])["reply"] == "Alarme étage : armée (nuit). Ouvert : rien. Lumières allumées : 0"


def test_alarm_already_in_the_asked_state() -> None:
    assert ask("désarme l'alarme 1234", "alarm_disarm")["reply"] == "Centrale : déjà désarmée."
    armed = {"alarm_control_panel_essai_maison": "armed_away"}
    assert ask("arme l'alarme 1234", "alarm_arm", **armed)["reply"] == "Centrale : déjà armée (absence)."
    assert ask("arme l'alarme vacances 1234", "alarm_arm")["reply"] == "Centrale ne gère pas le mode vacances."
    out = ask("désarme l'alarme 1234", "alarm_disarm", **armed)
    assert calls(out) == [("alarm_control_panel.alarm_disarm", "alarm_control_panel.essai_maison", {"code": "1234"})]
    assert ask("désarme l'alarme", "alarm_disarm", **armed)["reply"] == "Code requis : désarme Centrale <code>"


def test_nothing_exposed() -> None:
    lamp = HOUSE[:1]
    assert ask("ajoute du pain à la liste", "todo_add", lamp)["reply"] == "Aucune liste exposée à Assist."
    assert ask("qu'est-ce que j'ai demain", "calendar_query", lamp)["reply"] == "Aucun agenda exposé à Assist."
    assert ask("arme l'alarme", "alarm_arm", lamp)["reply"] == "Aucune alarme exposée à Assist."
    assert ask("quel temps fait-il", "query_weather", lamp)["reply"] == "Je n'ai pas trouvé de service météo."
    assert ask("qui est là", "query_presence", lamp)["reply"] == "Je n'ai trouvé aucune personne suivie."
    assert ask("la maison est sûre ?", "query_security", lamp)["reason"] == "rien trouvé à lire"


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("alarme ?", "Je n'ai pas trouvé d'alarme."),
        ("le portail est ouvert ?", "Je n'ai pas trouvé de portail."),
        ("le portail et le garage sont fermés ?", "Je n'ai trouvé ni portail ni porte de garage."),
        ("la porte du garage est fermée ?", "Je n'ai pas trouvé de porte de garage."),
        ("les fenêtres sont fermées ?", "Je n'ai pas trouvé de fenêtre."),
        ("y a-t-il une fuite", "Je n'ai pas trouvé de détecteur de fuite."),
    ],
)
def test_device_the_house_does_not_have(text, reply) -> None:
    out = ask(text, "query_security", HOUSE[:1])
    assert out["handled"]
    assert out["reply"] == reply


def test_gate_known_by_its_name_only() -> None:
    """Un portail suivi par un capteur d'ouverture, ou sans catégorie, ne doit pas être déclaré absent."""
    for entity in (ent("binary_sensor.essai_portail", "Portail", device_class="opening"), ent("cover.essai_portail", "Portail")):
        state = "on" if entity["domain"] == "binary_sensor" else "open"
        assert ask("le portail est ouvert ?", "query_security", [(entity, state)])["reply"].startswith("Portail : ouvert")


def test_garage_door_is_not_any_door() -> None:
    front = (ent("binary_sensor.essai_entree", "Porte d'entrée", "salon", device_class="door"), "off")
    smoke = (ent("binary_sensor.essai_fumee", "Fumée garage", "garage", device_class="smoke"), "off")
    question = "la porte de garage est fermée ?"
    assert ask(question, "query_security", [front, smoke])["reply"] == "Je n'ai pas trouvé de porte de garage."
    assert ask("le garage est fermé ?", "query_security", [front, smoke])["reply"] == "Je n'ai pas trouvé de porte de garage."
    # suivie par un simple capteur de porte, reconnue à son nom ou à sa pièce
    for name, area in (("Porte garage", None), ("Porte", "garage")):
        door = (ent("binary_sensor.essai_garage", name, area, device_class="door"), "on")
        assert ask(question, "query_security", [front, smoke, door])["reply"] == f"{name} : ouverte"
    # deux portes demandées : l'autre n'est pas oubliée
    assert ask("la porte d'entrée et la porte de garage sont fermées ?", "query_security", [front])["reply"] == (
        "Porte d'entrée : fermée. Je n'ai pas trouvé de porte de garage.")


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("la porte d'entrée et la porte de garage sont fermées ?", "Porte d'entrée : fermée. Porte de garage : ouvert"),
        ("la porte d'entrée et la fenêtre sont fermées ?", "Porte d'entrée : fermée. Fenêtre chambre : ouverte"),
        ("la porte d'entrée, le portail et l'alarme ?", "Porte d'entrée : fermée. Portail : fermé. Centrale : désarmée"),
        ("la fenêtre et la porte d'entrée sont fermées ?", "Fenêtre chambre : ouverte. Porte d'entrée : fermée"),
        ("la serrure de l'entrée et le garage sont fermés ?", "Serrure entrée : verrouillée. Porte de garage : ouvert"),
        ("y a-t-il une fuite ou du gaz ?", "Fuite cuisine : ALERTE. Je n'ai pas trouvé de détecteur de gaz."),
        ("la porte du bureau et la porte d'entrée sont fermées ?", "Porte d'entrée : fermée. Je n'ai pas trouvé de porte."),
        # la pièce vaut pour les deux ; elle n'a pas de porte, les autres portes sont donc données
        ("la porte et la fenêtre de la chambre sont fermées ?", "Porte de garage : ouvert. Porte d'entrée : fermée. Fenêtre chambre : ouverte"),
    ],
)
def test_each_thing_named_has_its_answer(text, reply) -> None:
    assert ask(text, "query_security")["reply"] == reply


def test_no_duration_from_a_restart() -> None:
    now = datetime.now(timezone.utc)

    def at(**ago):
        return (now - timedelta(**ago)).isoformat()

    assert since({"last_changed": at(hours=3)}, at(days=2)) == " depuis 3 h"
    assert since({"last_changed": at(minutes=58)}, at(hours=1)) == ""  # appareil prêt deux minutes après le démarrage
    assert since({"last_changed": at(minutes=40)}, at(hours=1)) == " depuis 40 min"
    assert since({"last_changed": at(hours=3)}) == " depuis 3 h"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("ferme les volets du salon et de la chambre", "droit gauche chambre"),
        ("ferme les volets de la chambre et du salon", "droit gauche chambre"),
        ("ferme le volet du salon et de la chambre", "droit gauche chambre"),
        ("ferme le volet de la chambre", "chambre"),
        ("ferme le volet salon droit et le volet chambre", "droit chambre"),
        ("ferme les volets du garage", "garage"),
    ],
)
def test_no_room_is_forgotten(text, found) -> None:
    """« Volet chambre » porte le nom de sa pièce, « Volet salon droit » non : les deux pièces comptent quand même."""
    house = [
        (ent("cover.essai_droit", "Volet salon droit", "salon"), "open"),
        (ent("cover.essai_gauche", "Volet salon gauche", "salon"), "open"),
        (ent("cover.essai_chambre", "Volet chambre", "chambre"), "open"),
        (ent("cover.essai_garage", "Volet garage", "garage"), "open"),
        (ent("cover.essai_porte", "Porte de garage", "garage", device_class="garage"), "open"),
    ]
    assert [c[1] for c in calls(ask(text, "close", house))] == [f"cover.essai_{n}" for n in found.split()]


@pytest.mark.parametrize(
    "text",
    [
        "éteins la cuisine et allume le salon",
        "tu peux allumer le salon puis fermer les volets ?",
        "ferme les volets, et s'il te plaît éteins la lampe",
        "mets la clim à 20 et mets la lampe à 50 %",
        "arme l'alarme et ouvre le portail",
        "éteins le salon. Verrouille l'entrée.",
        "ouvre le portail et ferme-le dans 5 minutes",
    ],
)
def test_two_actions_do_nothing(text) -> None:
    for intent in ("turn_on", "close", "query_state"):
        out = ask(text, intent)
        assert not out.get("calls")
        assert out["reply"] == "Une seule action à la fois, s'il te plaît : je n'ai rien fait."


@pytest.mark.parametrize(
    "text",
    [
        "allume le salon et la cuisine",
        "ferme le volet du salon et ferme le volet de la cuisine",
        "allume la lampe du salon et mets-la à 50 %",
        "allume la lampe du salon et mets la à 50 %",
        "mets-la à 50 %",
        "arrête la musique et mets en pause",
        "arrête le volet du salon, il monte",
        "allume la lampe, il fait noir et je ne vois rien",
        "ferme la porte d'entrée, verrouillée",
        "ajoute du pain et du lait à la liste",
        "la porte est fermée et la lampe allumée ?",
    ],
)
def test_one_action_said_in_several_words(text) -> None:
    assert not two_actions(text)


@pytest.mark.parametrize(
    ("text", "intent", "expected"),
    [
        ("mets la lampe du salon à 40 % et celle de la cuisine à 60 %", "set_brightness", [40, 60]),
        ("mets la lampe du salon à 40 % et mets celle de la cuisine à fond", "set_brightness", [40, 100]),
        ("mets le volet du salon à 40 % la cuisine à 60 %", "set_position", [40, 60]),
        ("mets la clim du salon à 20,5 et le radiateur de la chambre à 18", "set_temperature", [20.5, 18]),
    ],
)
def test_each_setting_has_its_value(text, intent, expected) -> None:
    assert [next(iter(c["data"].values())) for c in ask(text, intent)["calls"]] == expected


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("mets la clim à 20 et la lampe du salon à 50 %", "set_temperature"),  # deux sortes de réglage
        ("mets à 40 % la lampe du salon et à 60 % la lampe de la cuisine", "set_brightness"),
        ("mets la lampe du salon à 40 % et la lampe du salon à 60 %", "set_brightness"),
        ("mets la lampe du salon à 40 % et celle du grenier à 60 %", "set_brightness"),
    ],
)
def test_settings_are_all_or_nothing(text, intent) -> None:
    out = ask(text, intent)
    assert not out.get("calls") and "un par un" in out["reply"]


def test_hour_is_not_a_second_setting() -> None:
    assert len(settings("mets la lampe du salon à 40 % à 18 h")) == 2  # le réglage, puis le reste


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("quelle température dans le salon et la chambre", "Salon 20.5, Chambre 18"),
        ("quelle température dans le salon et la cuisine", "Salon : 20.5 °C, pas de thermomètre pour Cuisine"),
        ("quelle température dans la cuisine", "Pas de thermomètre pour Cuisine."),
    ],
)
def test_every_room_asked_has_its_temperature(text, reply) -> None:
    assert ask(text, "query_temperature")["reply"] == reply


def test_office_is_not_water() -> None:
    """« eau » écarte la sonde du chauffe-eau, pas le bureau."""
    house = [*HOUSE, (ent("sensor.essai_t_bureau", "Thermomètre bureau", "bureau", **CELSIUS), "19")]
    assert ask("quelle température dans le bureau", "query_temperature", house)["reply"] == "Bureau : 19 °C"


def test_plural_is_the_whole_room() -> None:
    house = [(ent("light.essai_a", "Lampe salon", "salon"), "on"), (ent("light.essai_b", "Lampe bleue", "salon"), "on")]
    assert len(calls(ask("éteins les lampes du salon", "turn_off", house))) == 2
    assert [c[1] for c in calls(ask("éteins la lampe du salon", "turn_off", house))] == ["light.essai_a"]


def test_failed_reading_is_not_fatal(monkeypatch) -> None:
    def broken(self, *args):
        raise TimeoutError("trop long")

    monkeypatch.setattr(Readings, "todo_items", broken)
    monkeypatch.setattr(Readings, "forecast", broken)
    assert ask("lis la liste de courses", "todo_list")["reason"] == "lecture impossible : trop long"
    # sans prévision, le temps actuel reste une réponse utile
    assert ask("quel temps aujourd'hui", "query_weather")["reply"].startswith("Météo : partiellement nuageux")


@pytest.mark.parametrize(
    ("text", "intent", "entity"),
    [
        ("mets la durée du bain à 10 minutes", "set_number", ent("number.essai", "Durée du bain", min=1, max=60)),
        ("active l'automatisation Volets de 18 h", "automation_on", ent("automation.essai", "Volets de 18 h")),
        ("mets la télé en pause deux minutes", "media_pause", ent("media_player.essai", "Télé")),
        ("allume la lampe 2 du salon", "turn_on", ent("light.essai", "Lampe 2", "salon")),
    ],
)
def test_a_number_that_is_not_a_time(text, intent, entity) -> None:
    assert ask(text, intent, [(entity, "off")]).get("calls")


def test_a_question_or_a_list_keeps_its_time() -> None:
    assert not for_later("allume le salon", "turn_on", [])
    out = ask("ajoute appeler le garage à 18 h à la liste", "todo_add", [(ent("todo.essai", "Courses"), "0")])
    assert out["calls"][0]["data"]["item"]
