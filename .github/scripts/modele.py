"""Télécharge un modèle publié dans un dossier et contrôle ses empreintes, pour l'essayer dans les tests.

Usage : python modele.py <nom dans const.MODELS> <dossier de sortie>.
"""

import hashlib
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from custom_components.assist_fr_offline.const import HF_URL, model_spec  # noqa: E402


def main(model: str, output: Path) -> None:
    spec = model_spec(model)
    for name, digest in spec["files"].items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        url = HF_URL.format(repo=spec["repo"], revision=spec["revision"], file=name)
        # curl réessaie quand Hugging Face refuse un moment (429)
        subprocess.run(["curl", "-fsSL", "--retry", "8", "--retry-max-time", "300", "-o", path, url], check=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"::error::{name} n'a pas l'empreinte attendue")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
