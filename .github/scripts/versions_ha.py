"""Affiche en JSON les versions de Home Assistant à tester, selon ce qui a lancé les tests.

- Modification du code : la plus ancienne version acceptée (hacs.json) et celle de requirements_test.txt.
- La nuit (schedule) : la dernière version stable, et la bêta s'il y en a une plus récente.
- À la main (workflow_dispatch), donc avant chaque publication : tout ce qui précède, plus la dernière
  version corrective de chaque mois depuis la plus ancienne version acceptée.

Lit sur l'entrée standard la fiche PyPI de pytest-homeassistant, qui porte le numéro de Home Assistant.
"""

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
STABLE = 10_000  # Une version stable passe après toutes ses bêtas.


def key(version: str) -> tuple[int, int, int, int] | None:
    """Clé de tri d'un numéro comme 2026.12.3 ou 2026.12.0b5, None pour un autre format."""
    found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", version)
    if not found:
        return None
    year, month, patch, beta = found.groups()
    return int(year), int(month), int(patch), STABLE if beta is None else int(beta)


def choose(releases: dict, event: str, oldest: str, current: str) -> list[dict[str, str]]:
    """Les versions à tester : le nom affiché et le numéro à installer."""
    known = sorted((key(v), v) for v, files in releases.items() if key(v) and any(not f["yanked"] for f in files))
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
    return [{"homeassistant": name, "version": version} for name, version in chosen]


if __name__ == "__main__":
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    pinned = re.search(r"^pytest-homeassistant==(\S+)", (ROOT / "requirements_test.txt").read_text("utf-8"), re.M)
    print(json.dumps(choose(json.load(sys.stdin)["releases"], sys.argv[1], minimum, pinned[1])))
