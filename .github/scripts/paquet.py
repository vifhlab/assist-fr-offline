"""Prépare une publication : le zip que le Marketplace et HACS installent, et les notes de version.

Le zip contient exactement le dossier de l'intégration tel qu'il est dans le commit, sans dossier parent : c'est la
forme attendue quand hacs.json contient zip_release. Tout est contrôlé ici, car une version publiée est verrouillée :
un zip oublié ou faux ne pourrait plus être remplacé, et personne ne pourrait installer cette version.

Usage : python paquet.py <dossier de sortie>. Écrit version, zip et bêta dans GITHUB_OUTPUT s'il existe.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
FOLDER = "custom_components/assist_fr_offline"
NOTES = ".github/notes_de_version.md"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True, text=True).stdout


def committed(path: str) -> str:
    """Le contenu d'un fichier dans le commit, pas sur le disque."""
    return git("show", f"HEAD:{path}")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"::error::{message}")


def main(output: Path) -> None:
    version = json.loads(committed(f"{FOLDER}/manifest.json"))["version"]
    hacs = json.loads(committed("hacs.json"))
    name = hacs.get("filename") or ""
    check(hacs.get("zip_release") is True and name.endswith(".zip"), "hacs.json ne demande pas de zip")
    check(f"\n## [{version}] - " in committed("CHANGELOG.md"), f"CHANGELOG.md n'a pas de section {version}")

    # La première ligne dit pour quelle version les notes ont été écrites.
    first, _, notes = committed(NOTES).partition("\n")
    check(first == f"<!-- {version} -->", f"{NOTES} n'est pas écrit pour la version {version}")
    check(bool(notes.strip()), f"{NOTES} est vide")

    output.mkdir(parents=True, exist_ok=True)
    package = output / name
    git("archive", "--format=zip", f"--output={package.resolve()}", f"HEAD:{FOLDER}")
    with zipfile.ZipFile(package) as archive:
        check(archive.testzip() is None, "le zip est abîmé")
        packed = {member for member in archive.namelist() if not member.endswith("/")}
        expected = set(git("-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", f"HEAD:{FOLDER}").splitlines())
        check(packed == expected, f"le zip ne contient pas les bons fichiers : {sorted(packed ^ expected)}")
        check(json.loads(archive.read("manifest.json"))["version"] == version, "le zip n'a pas la bonne version")
    (output / "notes.md").write_text(notes.strip() + "\n", encoding="utf-8")

    print(f"{name} : {len(packed)} fichiers, {package.stat().st_size // 1024} Ko, version {version}")
    if target := os.environ.get("GITHUB_OUTPUT"):
        with open(target, "a", encoding="utf-8") as file:
            file.write(f"version={version}\nzip={name}\nbeta={'true' if '-' in version else 'false'}\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
