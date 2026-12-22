"""Logique des réponses : une phrase dite dans une maison inventée, et ce qui doit en sortir.

L'intention est donnée par la table : ces tests ne disent rien de la compréhension, qui dépend du modèle.
"""
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.assist_fr_offline.const import DOMAINS
from custom_components.assist_fr_offline.core.brain import Brain

from .conftest import FakeClassifier
from .test_unknown import ent

NOW = datetime(2027, 3, 9, 14, 5, tzinfo=timezone(timedelta(hours=1)))  # un mardi
ROOMS = ("salon", "cuisine", "chambre", "garage", "bureau")
AREAS = [{"id": r, "name": r.capitalize(), "aliases": []} for r in ROOMS]
CELSIUS = {"device_class": "temperature", "unit_of_measurement": "°C"}

HOUSE = [
    (ent("light.salon", "Lampe du salon", "salon", brightness=128), "on"),
    (ent("light.plafond", "Plafonnier", "salon"), "off"),
    (ent("light.cuisine", "Lampe de la cuisine", "cuisine"), "on"),
    (ent("light.bureau", "Lampe du bureau", "bureau"), "unavailable"),
    (ent("cover.salon", "Volet du salon", "salon", current_position=40), "open"),
    (ent("cover.cuisine", "Volet de la cuisine", "cuisine", current_position=0), "closed"),
    (ent("cover.portail", "Portail", device_class="gate"), "closed"),
    (ent("cover.garage", "Porte de garage", "garage", device_class="garage"), "open"),
    (ent("climate.clim", "Clim du salon", "salon", temperature=21, supported_features=384), "cool"),
    (ent("climate.radiateur", "Radiateur chambre", "chambre", supported_features=1), "heat"),
    (ent("fan.chambre", "Ventilateur", "chambre"), "off"),
    (ent("media_player.tele", "Télé", "salon"), "playing"),
    (ent("media_player.enceinte", "Enceinte cuisine", "cuisine"), "idle"),
    (ent("vacuum.robot", "Aspirateur"), "docked"),
    (ent("lawn_mower.tonte", "Tondeuse"), "docked"),
    (ent("valve.jardin", "Vanne du jardin"), "closed"),
    (ent("switch.bureau", "Prise bureau", "bureau"), "on"),
    (ent("button.imprimante", "Redémarrer imprimante"), "unknown"),
    (ent("select.lave", "Lave-vaisselle programme", "cuisine", options=["Éco", "Intensif", "Rapide 30"]), "Éco"),
    (ent("number.charge", "Limite charge voiture", min=50, max=100), "80"),
    (ent("automation.soir", "Automatisation du soir"), "on"),
    (ent("scene.film", "Soirée film"), "unknown"),
    (ent("scene.lecture", "Soirée lecture"), "unknown"),
    (ent("script.depart", "Départ"), "off"),
    (ent("lock.entree", "Serrure entrée", supported_features=1), "locked"),
    (ent("lock.cave", "Serrure cave", code_format="number"), "locked"),
    (ent("alarm_control_panel.maison", "Centrale", code_format="number", supported_features=7), "disarmed"),
    (ent("sensor.t_salon", "Thermomètre salon", "salon", **CELSIUS), "20.54"),
    (ent("sensor.t_chambre", "Thermomètre chambre", "chambre", **CELSIUS), "18"),
    (ent("sensor.h_salon", "Hygromètre salon", "salon", device_class="humidity", unit_of_measurement="%"), "45"),
    (ent("sensor.co2", "CO2 chambre", "chambre", device_class="carbon_dioxide", unit_of_measurement="ppm"), "812"),
    (ent("sensor.puissance", "Puissance maison", device_class="power", unit_of_measurement="W"), "1240.2"),
    (ent("sensor.batterie", "Batterie aspirateur", device_class="battery", unit_of_measurement="%"), "87"),
    (ent("sensor.lessive", "Durée lessive", device_class="duration", unit_of_measurement="s"), "5400"),
    (ent("binary_sensor.entree", "Porte d'entrée", "salon", device_class="door"), "off"),
    (ent("binary_sensor.fenetre", "Fenêtre chambre", "chambre", device_class="window"), "on"),
    (ent("binary_sensor.fumee", "Détecteur de fumée", "cuisine", device_class="smoke"), "off"),
    (ent("binary_sensor.fuite", "Fuite cuisine", "cuisine", device_class="moisture"), "on"),
    (ent("weather.maison", "Maison", temperature=12.3, temperature_unit="°C", humidity=70), "partlycloudy"),
    (ent("person.zoe", "Zoé Exemple"), "home"),
    (ent("person.tom", "Tom Exemple"), "not_home"),
    (ent("todo.courses", "Liste de courses"), "2"),
    (ent("todo.bricolage", "Bricolage"), "0"),
    (ent("calendar.famille", "Famille"), "off"),
    (ent("calendar.travail", "Travail"), "off"),
]
ITEMS = {
    "todo.courses": [("Pain", "needs_action"), ("Lait", "completed"), ("Café moulu", "needs_action")],
    "todo.bricolage": [("Vis", "completed")],
}
EVENTS = [
    ("calendar.famille", "2027-03-09T18:30:00+01:00", "Piscine"),
    ("calendar.famille", "2027-03-10", "Anniversaire"),
    ("calendar.travail", "2027-03-10T09:00:00+01:00", "Réunion"),
    ("calendar.famille", "2027-03-14T12:00:00+01:00", "Repas"),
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


def ask(text, intent, house=HOUSE, conf=0.99, **changes):
    """Le plan pour une phrase. `changes` remplace l'état d'une entité : cover_portail="open"."""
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
    reg = {"areas": AREAS, "entities": [e for e in everything if e["domain"] in DOMAINS], "all": everything}
    return Brain(classifier).process(text, reg, states, io=Readings())


def calls(out):
    return [(c["service"], c["entity_id"], c["data"]) for c in out.get("calls", [])]


@pytest.mark.parametrize(
    ("intent", "text", "service", "entities", "data"),
    [
        # allumer, éteindre
        ("turn_on", "allume le salon", "light.turn_on", ["light.salon", "light.plafond"], {}),
        ("turn_on", "allume la cuisine et le salon", "light.turn_on", ["light.salon", "light.plafond", "light.cuisine"], {}),
        ("turn_off", "éteins tout", "light.turn_off", ["light.salon", "light.plafond", "light.cuisine", "light.bureau"], {}),
        ("turn_on", "allume la prise bureau", "switch.turn_on", ["switch.bureau"], {}),
        ("turn_off", "éteins la télé", "media_player.turn_off", ["media_player.tele"], {}),
        ("turn_off", "éteins la clim", "climate.turn_off", ["climate.clim"], {}),
        ("turn_off", "éteins le radiateur de la chambre", "climate.set_hvac_mode", ["climate.radiateur"], {"hvac_mode": "off"}),
        # régler
        ("increase", "monte la lumière du salon", "light.turn_on", ["light.salon", "light.plafond"], {"brightness_step_pct": 20}),
        ("decrease", "baisse la lampe du salon", "light.turn_on", ["light.salon"], {"brightness_step_pct": -20}),
        ("decrease", "baisse la clim", "climate.set_temperature", ["climate.clim"], {"temperature": 20}),
        ("increase", "monte le son de la télé", "media_player.volume_up", ["media_player.tele"], {}),
        ("set_brightness", "mets la lampe du salon à 40 %", "light.turn_on", ["light.salon"], {"brightness_pct": 40}),
        ("set_brightness", "lampe du salon au minimum", "light.turn_on", ["light.salon"], {"brightness_pct": 1}),
        ("set_brightness", "mets la lampe du salon à fond", "light.turn_on", ["light.salon"], {"brightness_pct": 100}),
        ("set_color", "mets la lampe du salon en bleu", "light.turn_on", ["light.salon"], {"rgb_color": [0, 0, 255]}),
        ("set_color", "mets la lampe du salon en blanc chaud", "light.turn_on", ["light.salon"], {"color_temp_kelvin": 2700}),
        ("set_color", "mets la lampe du salon en blanc", "light.turn_on", ["light.salon"], {"rgb_color": [255, 255, 255]}),
        ("set_temperature", "mets la clim à 20,5 degrés", "climate.set_temperature", ["climate.clim"], {"temperature": 20.5}),
        ("set_mode", "mets le radiateur de la chambre en auto", "climate.set_hvac_mode", ["climate.radiateur"], {"hvac_mode": "auto"}),
        ("set_fan_speed", "mets le ventilateur à fond", "fan.set_percentage", ["fan.chambre"], {"percentage": 100}),
        ("set_fan_speed", "mets le ventilateur vitesse 2", "fan.set_percentage", ["fan.chambre"], {"percentage": 67}),
        ("set_fan_speed", "mets le ventilateur en vitesse 4", "fan.set_percentage", ["fan.chambre"], {"percentage": 80}),
        ("set_fan_speed", "mets le ventilateur à vitesse moyenne", "fan.set_percentage", ["fan.chambre"], {"percentage": 66}),
        ("set_fan_speed", "ventilateur à 35 %", "fan.set_percentage", ["fan.chambre"], {"percentage": 35}),
        ("set_fan_speed", "ventilateur au minimum", "fan.set_percentage", ["fan.chambre"], {"percentage": 20}),
        ("select_option", "mets le lave-vaisselle programme sur rapide 30", "select.select_option", ["select.lave"], {"option": "Rapide 30"}),
        ("set_number", "limite la charge de la voiture à 90", "number.set_value", ["number.charge"], {"value": 90.0}),
        # volets et vannes
        ("open", "ouvre les volets", "cover.open_cover", ["cover.salon", "cover.cuisine"], {}),
        ("close", "ferme le volet de la cuisine", "cover.close_cover", ["cover.cuisine"], {}),
        ("stop", "arrête le volet du salon", "cover.stop_cover", ["cover.salon"], {}),
        ("set_position", "mets le volet du salon à 30 %", "cover.set_cover_position", ["cover.salon"], {"position": 30}),
        ("set_position", "ouvre le volet du salon à moitié", "cover.set_cover_position", ["cover.salon"], {"position": 50}),
        ("set_position", "entrouvre le volet du salon", "cover.set_cover_position", ["cover.salon"], {"position": 30}),
        ("valve_open", "ouvre la vanne du jardin", "valve.open_valve", ["valve.jardin"], {}),
        # son
        ("media_mute", "coupe le son de la télé", "media_player.volume_mute", ["media_player.tele"], {"is_volume_muted": True}),
        ("media_unmute", "remets le son de la télé", "media_player.volume_mute", ["media_player.tele"], {"is_volume_muted": False}),
        ("set_volume", "mets le volume de la télé à 30", "media_player.volume_set", ["media_player.tele"], {"volume_level": 0.3}),
        ("media_next", "morceau suivant sur l'enceinte cuisine", "media_player.media_next_track", ["media_player.enceinte"], {}),
        # le reste
        ("vacuum_start", "renvoie l'aspirateur à la base", "vacuum.return_to_base", ["vacuum.robot"], {}),
        ("mower_dock", "rentre la tondeuse", "lawn_mower.dock", ["lawn_mower.tonte"], {}),
        ("press_button", "redémarrer imprimante", "button.press", ["button.imprimante"], {}),
        ("automation_off", "désactive l'automatisation du soir", "automation.turn_off", ["automation.soir"], {}),
        ("activate", "lance la scène soirée film", "scene.turn_on", ["scene.film"], {}),
        ("activate", "active départ", "script.turn_on", ["script.depart"], {}),
        ("lock", "verrouille la serrure cave", "lock.lock", ["lock.cave"], {}),
        # listes
        ("todo_add", "ajoute du pain à la liste de courses", "todo.add_item", ["todo.courses"], {"item": "pain"}),
        ("todo_add", "rajoute 6 yaourts sur la liste", "todo.add_item", ["todo.courses"], {"item": "6 yaourts"}),
        ("todo_add", "mets de l'huile d'olive sur ma liste", "todo.add_item", ["todo.courses"], {"item": "huile d'olive"}),
        ("todo_add", "ajoute des vis à la liste bricolage", "todo.add_item", ["todo.bricolage"], {"item": "vis"}),
        ("todo_complete", "j'ai acheté le café", "todo.update_item", ["todo.courses"], {"item": "Café moulu", "status": "completed"}),
        ("todo_complete", "coche le pain", "todo.update_item", ["todo.courses"], {"item": "Pain", "status": "completed"}),
    ],
)
def test_action(intent, text, service, entities, data) -> None:
    out = ask(text, intent)
    assert calls(out) == [(service, e, data) for e in entities], out
    assert "confirm_question" not in out or out["confirm_question"] is None


@pytest.mark.parametrize(
    ("intent", "text", "call", "question"),
    [
        ("open", "ouvre la porte de garage", ("cover.open_cover", "cover.garage", {}), "Ouvrir Porte de garage"),
        ("open", "tu peux ouvrir le portail ?", ("cover.open_cover", "cover.portail", {}), "Ouvrir Portail"),
        ("open", "ouvre la serrure entrée", ("lock.open", "lock.entree", {}), "Ouvrir Serrure entrée"),
        ("unlock", "déverrouille la serrure entrée", ("lock.unlock", "lock.entree", {}), "Déverrouiller Serrure entrée"),
        ("unlock", "déverrouille la serrure cave 1234", ("lock.unlock", "lock.cave", {"code": "1234"}), "Déverrouiller Serrure cave"),
        ("alarm_arm", "arme l'alarme 1234", ("alarm_control_panel.alarm_arm_away", "alarm_control_panel.maison", {"code": "1234"}), "Armer Centrale (absence)"),
        ("alarm_arm", "arme l'alarme nuit 1234", ("alarm_control_panel.alarm_arm_night", "alarm_control_panel.maison", {"code": "1234"}), "Armer Centrale (nuit)"),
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


def test_alarm_already_in_the_asked_state() -> None:
    assert ask("désarme l'alarme 1234", "alarm_disarm")["reply"] == "Centrale : déjà désarmée."
    armed = {"alarm_control_panel_maison": "armed_away"}
    assert ask("arme l'alarme 1234", "alarm_arm", **armed)["reply"] == "Centrale : déjà armée (absence)."
    assert ask("arme l'alarme vacances 1234", "alarm_arm")["reply"] == "Centrale ne gère pas le mode vacances."
    out = ask("désarme l'alarme 1234", "alarm_disarm", **armed)
    assert calls(out) == [("alarm_control_panel.alarm_disarm", "alarm_control_panel.maison", {"code": "1234"})]
    assert ask("désarme l'alarme", "alarm_disarm", **armed)["reply"] == "Code requis : désarme Centrale <code>"


def test_nothing_exposed() -> None:
    lamp = HOUSE[:1]
    assert ask("ajoute du pain à la liste", "todo_add", lamp)["reply"] == "Aucune liste exposée à Assist."
    assert ask("qu'est-ce que j'ai demain", "calendar_query", lamp)["reply"] == "Aucun agenda exposé à Assist."
    assert ask("arme l'alarme", "alarm_arm", lamp)["reply"] == "Aucune alarme exposée à Assist."
    for text, intent in (("quel temps fait-il", "query_weather"), ("qui est là", "query_presence"), ("alarme ?", "query_security")):
        assert ask(text, intent, lamp)["reason"] == "rien trouvé à lire"


def test_failed_reading_is_not_fatal(monkeypatch) -> None:
    def broken(self, *args):
        raise TimeoutError("trop long")

    monkeypatch.setattr(Readings, "todo_items", broken)
    monkeypatch.setattr(Readings, "forecast", broken)
    assert ask("lis la liste de courses", "todo_list")["reason"] == "lecture impossible : trop long"
    # sans prévision, le temps actuel reste une réponse utile
    assert ask("quel temps aujourd'hui", "query_weather")["reply"].startswith("Météo : partiellement nuageux")
