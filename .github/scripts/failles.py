"""Cherche les failles connues (CVE) des dépendances de l'intégration, déclarées dans manifest.json.

Home Assistant les installe avec ses propres contraintes, qui changent d'une version à l'autre. Pour chaque version
donnée en argument, le script demande donc à pip ce qu'il installerait, sans rien installer, et contrôle cette liste,
dépendances indirectes comprises. Il contrôle aussi les versions minimales du manifeste : une installation ancienne
peut les garder.

Il faut pip-audit, et un accès à Internet. Le code de sortie est 1 si une faille est trouvée.
Si une faille n'a pas de correctif et ne touche pas l'intégration, ajouter son identifiant à IGNORED, avec la raison.
"""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "custom_components" / "assist_fr_offline" / "manifest.json"
CONSTRAINTS = "https://raw.githubusercontent.com/home-assistant/core/{}/homeassistant/package_constraints.txt"
IGNORED: list[str] = []


def installed(requirements: list[str], version: str, folder: Path) -> list[str]:
    """Ce que pip installerait dans cette version de Home Assistant, « nom==version »."""
    constraints, report = folder / "constraints.txt", folder / "report.json"
    with urlopen(CONSTRAINTS.format(version), timeout=60) as answer:
        constraints.write_bytes(answer.read())
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--dry-run", "--ignore-installed", "--report", report, "-c", constraints, *requirements],
        check=True,
    )
    found = [item["metadata"] for item in json.loads(report.read_text("utf-8"))["install"]]
    return sorted(f"{item['name']}=={item['version']}" for item in found)


def audit(title: str, packages: list[str], folder: Path) -> bool:
    """Vrai si aucune faille n'est connue."""
    print(f"\n{title} : {', '.join(packages)}", flush=True)
    listing = folder / "packages.txt"
    listing.write_text("\n".join(packages), "utf-8")
    ignored = [arg for name in IGNORED for arg in ("--ignore-vuln", name)]
    command = [sys.executable, "-m", "pip_audit", "--strict", "--no-deps", "--disable-pip", "--progress-spinner", "off", "--desc", "off"]
    return subprocess.run([*command, *ignored, "-r", listing], check=False).returncode == 0


def main(versions: list[str]) -> int:
    requirements = json.loads(MANIFEST.read_text("utf-8"))["requirements"]
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        clean = [audit("Versions minimales", [re.sub(r">=", "==", r) for r in requirements], folder)]
        clean += [audit(f"Home Assistant {v}", installed(requirements, v, folder), folder) for v in dict.fromkeys(versions)]
    return 0 if all(clean) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
