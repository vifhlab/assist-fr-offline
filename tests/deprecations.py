"""Greffon pytest : échoue si l'intégration utilise quelque chose qui sera bientôt retiré.

Home Assistant et Python ne font qu'avertir avant de retirer une fonction : les tests restent verts. Ce greffon
relève les avertissements qui visent l'intégration, et seulement ceux-là. À lancer à part :

    python -m pytest -q -p tests.deprecations
"""

import logging
import os
import re

import pytest

DOMAIN = "assist_fr_offline"
PACKAGE = f"custom_components.{DOMAIN}"
# Les formules de homeassistant/helpers/frame.py et homeassistant/helpers/deprecation.py.
NOTICE = re.compile(r"deprecated|Detected that custom integration|will stop working|will be removed", re.I)
FUTURE = (DeprecationWarning, PendingDeprecationWarning, FutureWarning)

found: list[str] = []


def from_log(record: logging.LogRecord) -> str | None:
    """Le message de Home Assistant s'il annonce un retrait qui concerne l'intégration."""
    message = record.getMessage()
    ours = DOMAIN in message or record.name.startswith(PACKAGE)
    return message if ours and NOTICE.search(message) else None


def from_warning(category: type[Warning], filename: str, line: int, text: str) -> str | None:
    """L'avertissement de Python s'il vient d'un fichier de l'intégration."""
    path = filename.replace(os.sep, "/")
    if not issubclass(category, FUTURE) or f"custom_components/{DOMAIN}/" not in path:
        return None
    return f"{path[path.index('custom_components/') :]}:{line}: {text}"


def note(message: str | None) -> None:
    if message and message not in found:
        found.append(message)


class Collector(logging.Handler):
    """Posé dès le chargement du greffon, pour voir aussi les avertissements émis à l'import."""

    def emit(self, record: logging.LogRecord) -> None:
        note(from_log(record))


def pytest_warning_recorded(warning_message) -> None:
    w = warning_message
    note(from_warning(w.category, w.filename, w.lineno, str(w.message)))


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    if found and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter) -> None:
    if not found:
        terminalreporter.write_line("Aucune fonction bientôt retirée n'est utilisée par l'intégration.")
        return
    terminalreporter.section("Bientôt retiré, à corriger dans l'intégration")
    for message in found:
        terminalreporter.write_line(message)
        if os.environ.get("GITHUB_ACTIONS"):
            # Une annotation tient sur une ligne : elle s'affiche en tête de la page du lancement.
            terminalreporter.write_line(f"::error title=Bientôt retiré::{' '.join(message.split())}")


logging.getLogger().addHandler(Collector())
