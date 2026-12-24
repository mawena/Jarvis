"""Petits fichiers JSON lisibles par leur seul propriétaire, remplacés d'un coup."""
import json
import os
from pathlib import Path


def lire(chemin, defaut):
    try:
        data = json.loads(Path(chemin).read_text())
    except (OSError, ValueError):
        return defaut
    return data if isinstance(data, type(defaut)) else defaut


def ecrire(chemin, data):
    chemin = Path(chemin)
    chemin.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    tmp.replace(chemin)
