"""Classement d'un signalement par le modèle fine-tuné (TP 6), servi par Ollama : maintidoc-tri."""
import re
from typing import Literal

from langchain_ollama import ChatOllama
from pydantic import BaseModel

from maintidoc.config import URL_OLLAMA

MODELE = "maintidoc-tri"        # créé par finetuning/exporter_ollama.py, avec sa consigne système
CATEGORIES = ["fuite", "vibration_bruit", "surchauffe", "pression_debit", "electrique",
              "lubrification", "filtration", "autre"]
PRIORITES = ["haute", "moyenne", "basse"]


class Classement(BaseModel):
    categorie: Literal[tuple(CATEGORIES)]
    priorite: Literal[tuple(PRIORITES)]
    bloquant: bool


def signalement(question: str) -> str:
    """Garde la description du problème, sans les demandes adressées à l'assistant."""
    phrases = re.split(r"(?<=[.!?])\s+", question.strip())
    utiles = [p for p in phrases if not re.search(
        r"\b(consulte|prépare|crée|montre|ouvre|cherche|documentation|historique|ticket)", p, re.IGNORECASE)]
    return " ".join(utiles) or question


async def classer(question: str) -> Classement | None:
    """Propose un classement. Retourne None si le modèle est absent ou si sa réponse est invalide."""
    llm = ChatOllama(model=MODELE, base_url=URL_OLLAMA, temperature=0, num_ctx=1024,
                     num_gpu=0, num_predict=64)     # petit modèle : le processeur suffit
    try:
        c = Classement.model_validate_json((await llm.ainvoke(signalement(question))).content)
    except Exception as e:                          # le ticket reste possible sans classement
        print(f"Classement indisponible : {type(e).__name__} : {e}")
        return None
    if c.bloquant:
        c.priorite = "haute"                        # règle métier : un équipement arrêté est urgent
    return c


def description_finale(brouillon: dict) -> str:
    """Texte exact envoyé au serveur : la description suivie du classement validé par l'humain."""
    c = brouillon["classement"]
    return (f"{brouillon['description']}\n\nCatégorie : {c['categorie']} | Priorité : {c['priorite']} | "
            f"Équipement bloqué : {'oui' if c['bloquant'] else 'non'}")
