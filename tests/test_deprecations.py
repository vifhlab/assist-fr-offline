"""Le greffon qui relève les fonctions bientôt retirées ne retient que ce qui vise l'intégration."""
import logging

import pytest

from tests.deprecations import from_log, from_warning


@pytest.mark.parametrize(
    ("logger", "message", "kept"),
    [
        ("homeassistant.helpers.frame", "Detected that custom integration 'assist_fr_offline' calls x at y", True),
        ("homeassistant.const", "The deprecated constant X was used from assist_fr_offline. It will be removed", True),
        ("homeassistant.const", "The deprecated constant X was used from autre_integration.", False),
        ("custom_components.assist_fr_offline.download", "Téléchargement impossible", False),
        ("homeassistant.loader", "We found a custom integration assist_fr_offline which has not been tested", False),
    ],
)
def test_log(logger, message, kept):
    record = logging.LogRecord(logger, logging.WARNING, "", 0, message, None, None)
    assert (from_log(record) is not None) is kept


@pytest.mark.parametrize(
    ("category", "path", "kept"),
    [
        (DeprecationWarning, "/x/custom_components/assist_fr_offline/engine.py", True),
        (DeprecationWarning, "/x/site-packages/backoff/_async.py", False),
        (UserWarning, "/x/custom_components/assist_fr_offline/engine.py", False),
    ],
)
def test_warning(category, path, kept):
    assert (from_warning(category, path, 1, "texte") is not None) is kept
