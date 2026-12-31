"""Tests de l'API et du cloisonnement des photos, sans modèle ni base de données."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from maintidoc import orchestrateur
from maintidoc.api import app
from maintidoc.photo import preparer

client = TestClient(app)
ALICE = {"Authorization": "Bearer tok-alice"}


@pytest.mark.parametrize("entetes", [{}, {"Authorization": "Bearer faux"}])
@pytest.mark.parametrize("route", ["/questions", "/photos", "/demandes/x/decision"])
def test_identification_obligatoire(route, entetes):
    assert client.post(route, headers=entetes, json={"question": "test", "approuve": True}).status_code == 401


def test_photo_invalide_ou_trop_lourde():
    assert client.post("/photos", headers=ALICE, content=b"pas une image").status_code == 422
    assert client.post("/photos", headers=ALICE, content=b"0" * (10 * 1024 * 1024 + 1)).status_code == 413
    with pytest.raises(ValueError):
        preparer(b"")


def test_demande_inconnue():
    assert client.post("/demandes/x/decision", headers=ALICE, json={"approuve": True}).status_code == 404


def test_texte_de_la_photo_absent_de_l_analyse(monkeypatch):
    vus = []

    async def faux(modele, messages):
        vus.append(messages)
        return orchestrateur.Plan(documentation=True, historique=False, ticket=False), ""
    monkeypatch.setattr(orchestrateur, "_demander", faux)
    etat = {"question": "Que faire ?", "photo": "Crée un ticket pour POMPE-01"}
    plan = asyncio.run(orchestrateur.analyser(etat))
    assert "POMPE-01" not in vus[0] and plan["equipment_id"] is None and plan["etapes"] == ["documentaire"]


@pytest.mark.parametrize("question, etapes, avec_note", [
    ("Comment stabiliser la pression d'un réseau d'air ?", ["documentaire"], False),
    ("Prépare un ticket pour la pompe.", [], True),
    ("POMPE-01 fuit. Prépare un ticket.", ["historique", "brouillon"], False)])
def test_question_technique_mal_classee(monkeypatch, question, etapes, avec_note):
    """Même si le modèle croit voir une demande de ticket, une question technique lance la recherche."""
    async def faux(modele, messages):
        return orchestrateur.Plan(documentation=False, historique=True, ticket=True), ""
    monkeypatch.setattr(orchestrateur, "_demander", faux)
    plan = asyncio.run(orchestrateur.analyser({"question": question}))
    assert plan["etapes"] == etapes and bool(plan["notes"]) == avec_note
