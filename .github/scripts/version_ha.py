"""Affiche la version de Home Assistant à tester : « derniere » (stable) ou « beta ».

Lit sur l'entrée standard la fiche PyPI de pytest-homeassistant, qui porte le numéro de Home Assistant.
Pour « beta », n'affiche rien si aucune bêta n'est plus récente que la dernière version stable.
"""

import json
import re
import sys

STABLE = 10_000  # Une version stable passe après toutes ses bêtas.


def key(version: str) -> tuple[int, ...] | None:
    """Clé de tri d'un numéro comme 2026.12.3 ou 2026.12.0b5, None pour un autre format."""
    found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", version)
    if not found:
        return None
    year, month, patch, beta = found.groups()
    return int(year), int(month), int(patch), STABLE if beta is None else int(beta)


def pick(releases: dict, wanted: str) -> str:
    """La version demandée parmi celles qui sont publiées et pas retirées, ou une chaîne vide."""
    known = sorted((key(v), v) for v, files in releases.items() if key(v) and any(not f["yanked"] for f in files))
    stable = [item for item in known if item[0][3] == STABLE][-1]
    if wanted == "derniere":
        return stable[1]
    return known[-1][1] if known[-1] > stable else ""


if __name__ == "__main__":
    print(pick(json.load(sys.stdin)["releases"], sys.argv[1]))
