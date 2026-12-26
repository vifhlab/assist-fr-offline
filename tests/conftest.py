"""Outils communs aux tests."""
import importlib
import sys

import pytest

try:
    import pytest_homeassistant  # noqa: F401
except ModuleNotFoundError:
    # Avant Home Assistant 2026.11, le greffon de test portait un autre nom.
    OLD_PLUGIN = "pytest_homeassistant_custom_component"
    for part in ("", ".common", ".test_util", ".test_util.aiohttp"):
        sys.modules["pytest_homeassistant" + part] = importlib.import_module(OLD_PLUGIN + part)

    @pytest.fixture(autouse=True)
    def _find_integration(enable_custom_integrations):
        """L'ancien greffon ne cherche l'intégration dans custom_components que si on le demande."""


from custom_components.assist_fr_offline import engine


class FakeClassifier:
    """Classifieur de test : l'intention est donnée par une table phrase -> (intention, confiance)."""

    table: dict[str, tuple[str, float]] = {}
    labels = ["unknown"]

    def __init__(self, *args, **kwargs) -> None:
        pass

    def classify(self, text):
        intent, conf = self.table.get(text, ("unknown", 0.99))
        return [(intent, conf), ("unknown", 0.0), ("help", 0.0)]


@pytest.fixture
def fake_model(monkeypatch):
    """Remplace le téléchargement et le calcul du modèle par un classifieur de test."""
    from custom_components.assist_fr_offline import download
    import custom_components.assist_fr_offline as integ

    async def ensure(hass, model, on_previous=None, version=None):
        return download.model_dir(hass, model)

    monkeypatch.setattr(integ, "async_ensure_model", ensure)
    monkeypatch.setattr(engine, "NumpyClassifier", FakeClassifier)
    FakeClassifier.table = {}
    return FakeClassifier
