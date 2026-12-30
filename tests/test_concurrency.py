"""Deux phrases en même temps, et ce qui doit rester hors de la boucle d'événements ou du journal."""
from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
import threading
import time

import numpy as np
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.assist_fr_offline import engine
from custom_components.assist_fr_offline.const import DOMAIN
from custom_components.assist_fr_offline.engine_fp16 import Fp16Model
from custom_components.assist_fr_offline.engine_int8 import Int8Model
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

FIXTURES = Path(__file__).parent / "fixtures"


class Decoupage:
    """Découpage de test : la phrase est la suite de ses identifiants."""

    def encode(self, text):
        return type("Encodage", (), {"ids": text.split()})


def _classifier(model) -> engine.NumpyClassifier:
    classifier = engine.NumpyClassifier.__new__(engine.NumpyClassifier)
    classifier.model, classifier.tokenizer, classifier.max_tokens = model, Decoupage(), 64
    classifier._threads = engine.ThreadpoolController() if engine.ThreadpoolController else None
    return classifier


@pytest.mark.parametrize(("folder", "kind"), [("mini_int8", Int8Model), ("mini_fp16", Fp16Model)])
def test_phrases_at_the_same_time(folder, kind, monkeypatch) -> None:
    """Chaque phrase garde son résultat, même si l'autre fil passe la main juste après avoir rempli le tampon."""
    classifier = _classifier(kind(FIXTURES / folder))
    phrases = ["5 35 6", "5 28 23 6", "5 12 9 31 6", "5 7 6"]
    alone = [classifier.classify(p) for p in phrases]
    copyto = np.copyto

    def slow(*args, **kwargs):
        copyto(*args, **kwargs)
        time.sleep(0.0005)

    monkeypatch.setattr(np, "copyto", slow)
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(classifier.classify, phrases * 3)) == alone * 3


def test_two_models_at_the_same_time() -> None:
    """Pendant un changement de modèle, l'ancien et le nouveau partagent le même verrou."""
    a, b = _classifier(Int8Model(FIXTURES / "mini_int8")), _classifier(Fp16Model(FIXTURES / "mini_fp16"))
    assert a._lock is b._lock


async def _start(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Assist FR hors ligne")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_engine_is_loaded_outside_the_event_loop(hass: HomeAssistant, fake_model, monkeypatch) -> None:
    """L'import du moteur et la lecture du modèle se font tous les deux dans un fil d'exécution."""
    from custom_components.assist_fr_offline import runtime

    seen = []
    load = runtime._load_classifier
    monkeypatch.setattr(runtime, "_load_classifier", lambda *args: (seen.append(threading.get_ident()), load(*args))[1])
    await _start(hass)
    assert seen and threading.get_ident() not in seen


@pytest.mark.parametrize(
    ("domain", "state", "features", "intent", "phrase", "service"),
    [
        ("alarm_control_panel", "armed_away", 3, "alarm_disarm", "désarme l'alarme 4821", "alarm_control_panel.alarm_disarm"),
        ("lock", "locked", 0, "unlock", "déverrouille la serrure du chalet 4821", "lock.unlock"),
    ],
)
async def test_codes_are_not_logged(
    hass: HomeAssistant, fake_model, caplog, domain, state, features, intent, phrase, service
) -> None:
    from homeassistant.components.homeassistant.exposed_entities import async_expose_entity

    await _start(hass)
    entity_id = f"{domain}.chalet"
    name = "Alarme" if domain == "alarm_control_panel" else "Serrure du chalet"
    hass.states.async_set(entity_id, state, {"friendly_name": name, "code_format": "number", "supported_features": features})
    async_expose_entity(hass, "conversation", entity_id, True)
    fake_model.table = {phrase: (intent, 0.99)}
    caplog.set_level(logging.DEBUG, logger="custom_components.assist_fr_offline")
    caplog.clear()
    runtime = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    plan = await runtime.async_plan(phrase)
    assert [(c["service"], c["data"]) for c in plan["calls"]] == [(service, {"code": "4821"})]
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("custom_components.assist_fr_offline")]
    assert any(service in m and entity_id in m for m in ours)
    assert not any("4821" in m for m in ours)
