"""Enchaîne l'ingestion complète d'un PDF : texte, tableaux, images (descriptions + CLIP)."""
from pathlib import Path

from maintidoc.clip_images import indexer_images
from maintidoc.images import indexer_descriptions
from maintidoc.indexation import indexer


def ingerer(pdf: Path, avec_images: bool = True):
    pdf = Path(pdf)
    indexer(pdf)                    # texte + tableaux (repart de zéro)
    if avec_images:
        indexer_descriptions(pdf)   # descriptions qwen2.5vl
        indexer_images(pdf)         # vecteurs CLIP