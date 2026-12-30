"""Cherche les failles connues (CVE) des dépendances de l'intégration, déclarées dans manifest.json.

Home Assistant les installe avec ses propres contraintes, qui changent d'une version à l'autre. Pour chaque version
donnée en argument, le script demande donc à pip ce qu'il installerait, sans rien installer, et contrôle cette liste,
dépendances indirectes comprises. Il contrôle aussi les versions minimales du manifeste : une installation ancienne
peut les garder.

Une ancienne version de Home Assistant peut figer un paquet qui a une faille corrigée depuis. L'intégration n'y peut
rien, seule une mise à jour de Home Assistant la corrige : c'est un avertissement, pas un échec.

Il faut pip-audit, et un accès à Internet. Le code de sortie est 1 si une faille est trouvée.
Si une faille n'a pas de correctif et ne touche pas l'intégration, ajouter son identifiant à IGNORED, avec la raison.
"""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "custom_components" / "assist_fr_offline" / "manifest.json"
CONSTRAINTS = "https://raw.githubusercontent.com/home-assistant/core/{}/homeassistant/package_constraints.txt"
IGNORED: list[str] = []


def installed(requirements: list[str], version: str, folder: Path) -> tuple[list[str], set[str]]:
    """Ce que pip installerait dans cette version de Home Assistant, « nom==version », et ce qu'elle fige elle-même."""
    constraints, report = folder / "constraints.txt", folder / "report.json"
    # curl réessaie quand GitHub refuse un moment (429)
    url = CONSTRAINTS.format(version)
    subprocess.run(["curl", "-fsSL", "--retry", "8", "--retry-max-time", "300", "-o", constraints, url], check=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--dry-run", "--ignore-installed", "--report", report, "-c", constraints, *requirements],
        check=True,
    )
    found = [item["metadata"] for item in json.loads(report.read_text("utf-8"))["install"]]
    pinned = re.findall(r"^([\w.-]+)==", constraints.read_text("utf-8"), re.M)
    return sorted(f"{item['name']}=={item['version']}" for item in found), {canonical(name) for name in pinned}


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def audit(title: str, packages: list[str], folder: Path, accepted: set[str] = frozenset()) -> bool:
    """Vrai si aucune faille n'est connue, sauf dans les paquets acceptés, où elle est seulement signalée."""
    print(f"\n{title} : {', '.join(packages)}", flush=True)
    listing, report = folder / "packages.txt", folder / "audit.json"
    listing.write_text("\n".join(packages), "utf-8")
    report.unlink(missing_ok=True)
    options = ["--strict", "--no-deps", "--disable-pip", "--progress-spinner", "off", "-f", "json", "-o", report, "-r", listing]
    done = subprocess.run([sys.executable, "-m", "pip_audit", *options], check=False, capture_output=True, text=True)
    if not report.is_file():
        raise SystemExit(f"pip-audit n'a pas répondu :\n{done.stderr}")
    clean = True
    for package in json.loads(report.read_text("utf-8"))["dependencies"]:
        for name in sorted({vuln["id"] for vuln in package["vulns"]} - set(IGNORED)):
            ours = canonical(package["name"]) not in accepted
            clean = clean and not ours
            level, why = ("error", "") if ours else ("warning", " (version imposée par cette ancienne version de Home Assistant)")
            print(f"::{level}::{title} : {name} dans {package['name']} {package['version']}{why}", flush=True)
    return clean


def order(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def main(versions: list[str]) -> int:
    requirements = json.loads(MANIFEST.read_text("utf-8"))["requirements"]
    versions = sorted(set(versions), key=order)
    # La dernière version stable, et sa bêta s'il y en a une : là, toute faille compte.
    latest = max((v for v in versions if "b" not in v), key=order)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        clean = [audit("Versions minimales", [re.sub(r">=", "==", r) for r in requirements], folder)]
        for version in versions:
            packages, pinned = installed(requirements, version, folder)
            clean.append(audit(f"Home Assistant {version}", packages, folder, pinned if order(version) < order(latest) else set()))
    return 0 if all(clean) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
