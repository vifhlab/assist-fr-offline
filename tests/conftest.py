"""Outils communs aux tests."""
import pytest

from custom_components.assist_fr_offline import engine


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Autorise le chargement de l'intégration pendant les tests."""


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

    async def ensure(hass, model):
        return download.model_dir(hass, model)

    monkeypatch.setattr(integ, "async_ensure_model", ensure)
    monkeypatch.setattr(engine, "NumpyClassifier", FakeClassifier)
    FakeClassifier.table = {}
    return FakeClassifier
