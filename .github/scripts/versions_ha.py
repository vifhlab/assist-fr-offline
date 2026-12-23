"""Affiche en JSON les versions de Home Assistant à tester, selon ce qui a lancé les tests.

- Modification du code : la plus ancienne version acceptée (hacs.json) et celle de requirements_test.txt.
- La nuit (schedule) : la dernière version stable, et la bêta s'il y en a une plus récente.
- À la main (workflow_dispatch), donc avant chaque publication : tout ce qui précède, plus la dernière
  version corrective de chaque mois depuis la plus ancienne version acceptée.

Lit sur l'entrée standard la fiche PyPI de pytest-homeassistant, qui porte le numéro de Home Assistant. Ce greffon
commence à la 2026.11 ; les versions d'avant ont le leur, avec une autre numérotation (voir OLDER).
"""

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
NEW_PLUGIN = "pytest-homeassistant"
OLD_PLUGIN = "pytest-homeassistant-custom-component"
# Version de Home Assistant -> version de l'ancien greffon qui l'installe. Ces mois sont clos : la liste ne bouge plus.
# À raccourcir quand la plus ancienne version acceptée (hacs.json) monte.
OLDER = {
    "2025.12.0": "0.13.298",
    "2025.12.4": "0.13.301",
    "2026.1.3": "0.13.308",
    "2026.2.3": "0.13.316",
    "2026.3.4": "0.13.320",
    "2026.4.4": "0.13.325",
    "2026.5.4": "0.13.333",
    "2026.6.4": "0.13.340",
    "2026.7.4": "0.13.348",
    "2026.8.3": "0.13.357",
    "2026.9.4": "0.13.367",
    "2026.10.4": "0.13.375",
}
PYTHON_314 = (2026, 3, 0, 0)  # Home Assistant demande Python 3.14 à partir de là, 3.13 avant.
STABLE = 10_000  # Une version stable passe après toutes ses bêtas.


def key(version: str) -> tuple[int, int, int, int] | None:
    """Clé de tri d'un numéro comme 2026.12.3 ou 2026.12.0b5, None pour un autre format."""
    found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", version)
    if not found:
        return None
    year, month, patch, beta = found.groups()
    return int(year), int(month), int(patch), STABLE if beta is None else int(beta)


def details(version: str) -> dict[str, str]:
    """Ce qu'il faut installer pour tester cette version."""
    plugin = f"{OLD_PLUGIN}=={OLDER[version]}" if version in OLDER else f"{NEW_PLUGIN}=={version}"
    return {"version": version, "greffon": plugin, "python": "3.14" if key(version) >= PYTHON_314 else "3.13"}


def choose(releases: dict, event: str, oldest: str, current: str) -> list[dict[str, str]]:
    """Les versions à tester : le nom affiché et le numéro à installer."""
    available = {v for v, files in releases.items() if key(v) and any(not f["yanked"] for f in files)}
    known = sorted((key(v), v) for v in available | set(OLDER))
    stable = [item for item in known if item[0][3] == STABLE]
    base = [(oldest, oldest), ("courante", current)]
    nightly = [("derniere", stable[-1][1])]
    if known[-1] > stable[-1]:
        nightly.append(("beta", known[-1][1]))
    # Triées, les versions d'un même mois se remplacent : il reste la dernière corrective.
    months = {k[:2]: v for k, v in stable if k >= key(oldest)}
    if event == "schedule":
        chosen = nightly
    elif event == "workflow_dispatch":
        done = {version for _, version in base + nightly}
        chosen = base + [(v, v) for v in months.values() if v not in done] + nightly
    else:
        chosen = base
    return [{"homeassistant": name, **details(version)} for name, version in chosen]


if __name__ == "__main__":
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    pinned = re.search(r"^pytest-homeassistant==(\S+)", (ROOT / "requirements_test.txt").read_text("utf-8"), re.M)
    print(json.dumps(choose(json.load(sys.stdin)["releases"], sys.argv[1], minimum, pinned[1])))
