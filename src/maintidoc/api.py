"""API FastAPI de MaintiDoc : questions, historique, et décision humaine sur les tickets (port 8000).

Le bot Telegram et les autres clients passent par cette API. Documentation : http://127.0.0.1:8000/docs
"""
import json
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field, ValidationError

from maintidoc.config import HOTE
from maintidoc.identites import utilisateur_du_jeton
from maintidoc.orchestrateur import AVERTISSEMENT, _outils_maintenance, _texte_outil, creer_graphe, message_erreur
from maintidoc.photo import DescriptionPhoto, decrire
from maintidoc.tri import Classement, description_finale

app = FastAPI(title="MaintiDoc", version="1.0",
              description="Assistant documentaire de maintenance. Un ticket n'est créé qu'après approbation humaine.")
graphe = creer_graphe(InMemorySaver())
en_attente: dict[str, str] = {}        # identifiant de la demande -> utilisateur qui doit décider

TAILLE_PHOTO = 10 * 1024 * 1024


# ---------- modèles ----------
class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    photo: str | None = Field(None, max_length=1500, description="Description renvoyée par /photos")


class Source(BaseModel):
    numero: int
    titre: str
    document: str
    page: int
    version: str
    score: float


class Brouillon(BaseModel):
    equipment_id: str
    title: str
    classement: Classement
    description: str = Field(description="Texte exact du ticket, classement compris")


class Reponse(BaseModel):
    demande_id: str
    statut: str = Field(description="terminee ou approbation_requise")
    reponse: str | None = None
    sources: list[Source] = []
    avertissement: str = AVERTISSEMENT
    brouillon: Brouillon | None = Field(None, description="Contenu exact soumis à l'approbation")


class Decision(BaseModel):
    approuve: bool
    classement: Classement | None = Field(None, description="Classement corrigé par l'humain, sinon celui du brouillon")


# ---------- sécurité ----------
def utilisateur_courant(
        ident: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]) -> str:
    try:
        return utilisateur_du_jeton(ident.credentials if ident else None)
    except PermissionError as e:
        raise HTTPException(401, str(e), headers={"WWW-Authenticate": "Bearer"}) from e


Utilisateur = Annotated[str, Depends(utilisateur_courant)]


# ---------- exécution ----------
async def _executer(demande_id: str, utilisateur: str, entree) -> Reponse:
    config = {"configurable": {"thread_id": demande_id, "utilisateur": utilisateur}}
    try:
        await graphe.ainvoke(entree, config)
        etat = await graphe.aget_state(config)
    except Exception as e:
        raise HTTPException(503, message_erreur(e)) from e
    v = etat.values
    if etat.next:                                   # en pause : un humain doit décider
        en_attente[demande_id] = utilisateur
        return Reponse(demande_id=demande_id, statut="approbation_requise", reponse=v.get("reponse_doc"),
                       sources=v.get("sources") or [], brouillon={**v["brouillon"], "description": description_finale(v["brouillon"])})
    return Reponse(demande_id=demande_id, statut="terminee", reponse=v["reponse"], sources=v.get("sources") or [])


# ---------- routes ----------
@app.get("/health")
def sante():
    return {"statut": "ok"}


@app.post("/questions", response_model=Reponse)
async def poser_question(corps: Question, utilisateur: Utilisateur):
    """Lance l'orchestrateur. Si un ticket est proposé, le statut est `approbation_requise`."""
    return await _executer(str(uuid.uuid4()), utilisateur, {"question": corps.question, "photo": corps.photo})


@app.post("/photos", response_model=DescriptionPhoto)
async def analyser_photo(requete: Request, utilisateur: Utilisateur):
    """Décrit une photo (corps de la requête : l'image, 10 Mo maximum). La photo n'est pas conservée."""
    contenu = bytearray()
    async for morceau in requete.stream():
        contenu += morceau
        if len(contenu) > TAILLE_PHOTO:
            raise HTTPException(413, "Photo trop lourde (10 Mo maximum)")
    try:
        return await decrire(bytes(contenu))
    except ValidationError as e:
        raise HTTPException(502, "Le modèle n'a pas su décrire la photo. Réessaie avec une autre.") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise HTTPException(503, message_erreur(e)) from e


@app.post("/demandes/{demande_id}/decision", response_model=Reponse)
async def decider(demande_id: str, corps: Decision, utilisateur: Utilisateur):
    """Approuve ou annule le brouillon. Seul l'auteur de la demande peut décider, une seule fois."""
    # même réponse si la demande n'existe pas ou appartient à quelqu'un d'autre
    if en_attente.get(demande_id) != utilisateur:
        raise HTTPException(404, "Aucune demande en attente avec cet identifiant")
    del en_attente[demande_id]
    decision = corps.model_dump(exclude_none=True)
    return await _executer(demande_id, utilisateur, Command(resume=decision))


async def _lire(outil: str, equipement: str, utilisateur: str) -> list[dict]:
    try:
        outils = await _outils_maintenance(utilisateur)
        texte = _texte_outil(await outils[outil].ainvoke({"equipment_id": equipement}))
    except Exception as e:
        raise HTTPException(503, message_erreur(e)) from e
    try:
        return json.loads(texte)
    except json.JSONDecodeError as e:               # refus renvoyé par le serveur de maintenance
        raise HTTPException(403, f"Accès refusé à {equipement}") from e


@app.get("/equipements/{equipement}/historique")
async def historique(equipement: str, utilisateur: Utilisateur) -> list[dict]:
    return await _lire("get_equipment_history", equipement, utilisateur)


@app.get("/equipements/{equipement}/tickets")
async def tickets_ouverts(equipement: str, utilisateur: Utilisateur) -> list[dict]:
    return await _lire("get_open_tickets", equipement, utilisateur)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HOTE, port=8000)
