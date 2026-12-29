"""Corpus de maintenance : catalogue des documents (data/catalogue.json) et téléchargement des PDF."""
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from maintidoc.extraction import DATA

CATALOGUE = DATA / "catalogue.json"
DOSSIER = DATA / "corpus"


def charger_catalogue() -> list[dict]:
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


def chemin(doc: dict) -> Path:
    return DOSSIER / doc["famille"] / doc["fichier"]


def telecharger(doc: dict) -> str:
    """Télécharge un PDF s'il n'est pas déjà là. Retourne un message."""
    cible = chemin(doc)
    if cible.exists():
        return f"déjà là   {doc['fichier']}"
    requete = urllib.request.Request(doc["url"], headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(requete, timeout=60) as reponse:
            contenu = reponse.read()
    except OSError as e:
        return f"ÉCHEC     {doc['fichier']} : {e}"
    if not contenu.startswith(b"%PDF"):
        return f"ÉCHEC     {doc['fichier']} : ce n'est pas un PDF"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(contenu)
    return f"téléchargé {doc['fichier']} ({len(contenu) // 1024} Ko)"


if __name__ == "__main__":
    docs = charger_catalogue()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for message in pool.map(telecharger, docs):
            print(message)
    print(f"{sum(chemin(d).exists() for d in docs)} documents sur {len(docs)} dans {DOSSIER}")
