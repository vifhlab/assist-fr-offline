"""Un capteur demandé qui ne répond pas est annoncé, au lieu de « rien trouvé à lire »."""
import pytest

from custom_components.assist_fr_offline.core.brain import Brain

from .conftest import FakeClassifier
from .test_unknown import ent

AREAS = [{"id": i, "name": n, "aliases": []} for i, n in (("salon", "Salon"), ("chambre", "Chambre"), ("grenier", "Grenier"))]


def thermo(area, state):
    return ent(f"sensor.{area}", f"Thermomètre {area}", area, device_class="temperature", unit_of_measurement="°C"), state


def ask(text, intent, *pairs):
    classifier = FakeClassifier()
    classifier.table = {text: (intent, 0.99)}
    entities = [e for e, _ in pairs]
    states = {e["entity_id"]: {"state": s, "attributes": e["attributes"]} for e, s in pairs}
    return Brain(classifier).process(text, {"areas": AREAS, "entities": entities, "all": entities}, states)


@pytest.mark.parametrize(
    ("text", "pairs", "reply"),
    [
        ("température du salon", [thermo("salon", "unavailable"), thermo("chambre", "20")], "Salon : capteur indisponible"),
        ("température du salon", [thermo("salon", "unknown")], "Salon : capteur indisponible"),
        ("température du salon", [thermo("salon", "21")], "Salon : 21 °C"),
        ("température du salon et de la chambre", [thermo("salon", "unavailable"), thermo("chambre", "20")], "Chambre : 20 °C, Salon indisponible"),
        ("quelle température", [thermo("salon", "unavailable"), thermo("chambre", "20"), thermo("grenier", "9")], "Chambre 20, Grenier 9"),
        ("quelle température", [thermo("salon", "unavailable"), thermo("chambre", "unavailable")], "Salon, Chambre : capteurs indisponibles"),
    ],
)
def test_unavailable_thermometer(text, pairs, reply) -> None:
    assert ask(text, "query_temperature", *pairs)["reply"] == reply


def test_nothing_to_read_when_no_sensor() -> None:
    assert ask("température du salon", "query_temperature", thermo("chambre", "20"))["reply"] == "Pas de thermomètre pour Salon."


def test_unavailable_state_is_in_french() -> None:
    door = ent("binary_sensor.p", "Porte du salon", "salon", device_class="door")
    assert ask("la porte du salon est ouverte", "query_security", (door, "unavailable"))["reply"] == "Porte du salon : indisponible"
    person = ent("person.zoe", "Zoé")
    assert ask("où est Zoé", "query_presence", (person, "unknown"))["reply"] == "Zoé : état inconnu"
