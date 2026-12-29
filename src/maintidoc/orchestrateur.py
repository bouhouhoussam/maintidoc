"""Étape 2.5b : orchestrateur LangGraph (documentation, historique MCP, ticket validé par un humain)."""
import asyncio
import json
import re
from typing import TypedDict

from langchain.agents import create_agent
from langchain.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from maintidoc.approbation import signer

URL_DOCS = "http://127.0.0.1:8001/mcp"           # serveur MCP documentaire (mcp_server.py)
URL_MAINTENANCE = "http://127.0.0.1:8002/mcp"    # serveur MCP de maintenance (mcp_maintenance.py)
JETONS = {"alice": "tok-alice", "bob": "tok-bob"}   # identités simulées (jeton envoyé au serveur)

SYSTEME_DOC = (
    "Tu es l'agent documentaire de MaintiDoc. Réponds en français (3 à 5 phrases) uniquement à partir "
    "de tes outils, avec la page citée, par exemple [p.4]. Si les passages trouvés ne traitent pas "
    "du sujet de la question, réponds exactement : « Le document ne contient pas cette information. » "
    "N'invente rien et ne réponds jamais à côté de la question.")


class Etat(TypedDict, total=False):
    question: str
    equipment_id: str
    etapes: list          # étapes prévues : documentaire, historique, brouillon
    reponse_doc: str
    historique: str
    tickets_ouverts: str
    brouillon: dict
    ticket: str
    notes: list           # messages d'information pour l'utilisateur
    reponse: str


def _llm():
    return ChatOllama(model="qwen3:4b", base_url="http://127.0.0.1:11434", temperature=0, reasoning=False)


def _sans_reflexion(texte: str) -> str:
    return texte.split("</think>")[-1].strip()


def _json(texte: str):
    """Extrait le premier objet JSON d'une réponse du LLM (None si illisible)."""
    m = re.search(r"\{.*\}", _sans_reflexion(texte), re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


def _utilisateur(config) -> str:
    return (config or {}).get("configurable", {}).get("utilisateur", "alice")


async def _outils_maintenance(utilisateur: str) -> dict:
    client = MultiServerMCPClient({"maintenance": {
        "transport": "streamable_http", "url": URL_MAINTENANCE,
        "headers": {"Authorization": f"Bearer {JETONS[utilisateur]}"}}})
    return {o.name: o for o in await client.get_tools()}


def _texte_outil(res) -> str:
    if isinstance(res, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in res)
    return str(res)


# ---------- nœuds ----------
async def analyser(etat: Etat):
    """Comprend la demande : quelles étapes sont nécessaires, sur quel équipement."""
    question = etat["question"]
    m = re.search(r"\b[A-Z]{3,}-\d{2}\b", question)
    equipement = m.group(0) if m else None
    prompt = (f"Demande d'un technicien de maintenance : « {question} »\n"
              "Réponds uniquement en JSON : {\"documentation\": bool, \"historique\": bool, \"ticket\": bool}\n"
              "documentation = il pose une question technique sur un document, un voyant, une procédure.\n"
              "historique = il demande les dernières interventions ou tickets d'un équipement.\n"
              "ticket = il demande de préparer ou créer un ticket de maintenance.")
    plan = _json((await _llm().ainvoke(prompt)).content) or {"documentation": True}
    etapes, notes = [], []
    if plan.get("documentation"):
        etapes.append("documentaire")
    if plan.get("historique") or plan.get("ticket"):
        if equipement:
            etapes.append("historique")
        else:
            notes.append("Précise l'équipement (ex. POMPE-01) pour consulter l'historique ou préparer un ticket.")
    if plan.get("ticket") and equipement:
        etapes.append("brouillon")
    if not etapes and not notes:
        etapes = ["documentaire"]
    return {"equipment_id": equipement, "etapes": etapes, "notes": notes}


async def documentaire(etat: Etat):
    """Agent documentaire : utilise les outils du serveur MCP documentaire."""
    client = MultiServerMCPClient({"docs": {"transport": "streamable_http", "url": URL_DOCS}})
    agent = create_agent(model=_llm(), tools=await client.get_tools(), system_prompt=SYSTEME_DOC)
    res = await agent.ainvoke({"messages": [HumanMessage(etat["question"])]})
    return {"reponse_doc": _sans_reflexion(res["messages"][-1].content)}


async def historique(etat: Etat, config: RunnableConfig):
    """Agent maintenance : lit l'historique et les tickets via le serveur MCP (contrôle d'accès serveur)."""
    outils = await _outils_maintenance(_utilisateur(config))
    eq = etat["equipment_id"]
    hist = _texte_outil(await outils["get_equipment_history"].ainvoke({"equipment_id": eq}))
    if "n'est pas autorisé" in hist or hist.startswith("Error"):
        return {"historique": f"Accès refusé : {hist}", "tickets_ouverts": "",
                "etapes": [e for e in etat["etapes"] if e != "brouillon"]}
    tickets = _texte_outil(await outils["get_open_tickets"].ainvoke({"equipment_id": eq}))
    return {"historique": hist, "tickets_ouverts": tickets}


async def brouillon(etat: Etat):
    """Le LLM rédige un BROUILLON de ticket (rien n'est créé à ce stade)."""
    prompt = ("Tu prépares le brouillon d'un ticket de maintenance.\n"
              f"Demande du technicien : {etat['question']}\n"
              f"Documentation : {etat.get('reponse_doc', 'aucune')}\n"
              f"Historique de {etat['equipment_id']} : {etat.get('historique', '')}\n"
              f"Tickets déjà ouverts : {etat.get('tickets_ouverts', '')}\n\n"
              "Réponds uniquement avec un objet JSON valide, sans aucun texte autour :\n"
              "{\"necessaire\": true, \"titre\": \"...\", \"description\": \"...\"}\n"
              "Mets necessaire à false seulement si un ticket déjà ouvert couvre exactement le même problème. "
              "Si le technicien demande un ticket, mets necessaire à true. "
              "Titre : 80 caractères maximum. Description : 2 à 4 phrases factuelles, sans guillemets doubles, "
              "sans diagnostic garanti.")
    brut = (await _llm().ainvoke(prompt)).content
    data = _json(brut)
    if not data or not data.get("necessaire") or not data.get("titre"):
        return {"brouillon": None, "notes": etat.get("notes", []) + [
            "Aucun ticket proposé. Sortie brute du modèle : " + _sans_reflexion(brut)[:300]]}
    return {"brouillon": {"equipment_id": etat["equipment_id"], "title": data["titre"][:80],
                          "description": data.get("description", "")}}


def apres_brouillon(etat: Etat):
    return "approbation" if etat.get("brouillon") else "repondre"


def approbation(etat: Etat):
    """INTERRUPTION : le workflow s'arrête et attend la décision explicite d'un humain."""
    decision = interrupt({"action": "approbation_ticket", "brouillon": etat["brouillon"],
                          "tickets_ouverts": etat.get("tickets_ouverts", "")})
    if isinstance(decision, dict) and decision.get("approuve"):
        brouillon_final = {**etat["brouillon"], **{k: v for k, v in decision.items() if k in ("title", "description")}}
        return {"brouillon": brouillon_final}            # le contenu approuvé est le contenu final
    return {"brouillon": None, "notes": etat.get("notes", []) + ["Création du ticket annulée par l'utilisateur."]}


def apres_approbation(etat: Etat):
    return "creer_ticket" if etat.get("brouillon") else "repondre"


async def creer_ticket(etat: Etat, config: RunnableConfig):
    """Crée le ticket avec un jeton signé par l'application, valable pour ce contenu exact."""
    utilisateur = _utilisateur(config)
    b = etat["brouillon"]
    jeton = signer(utilisateur, b["equipment_id"], b["title"], b["description"])
    outils = await _outils_maintenance(utilisateur)
    res = _texte_outil(await outils["create_ticket"].ainvoke({**b, "approval_token": jeton}))
    return {"ticket": res}


async def repondre(etat: Etat):
    """Assemble la réponse finale (sans LLM : rien n'est inventé)."""
    parties = []
    if etat.get("reponse_doc"):
        parties.append(f"Documentation :\n{etat['reponse_doc']}")
    if etat.get("historique"):
        parties.append(f"Historique de {etat.get('equipment_id')} :\n{etat['historique']}")
    if etat.get("ticket"):
        try:
            t = json.loads(etat["ticket"])
            etat_ticket = "déjà existant" if t.get("deja_cree") else "créé"
            parties.append(f"Ticket {t['id']} {etat_ticket} : {t['title']}")
        except (json.JSONDecodeError, KeyError):
            parties.append(f"Ticket non créé : {etat['ticket']}")
    parties += etat.get("notes", [])
    return {"reponse": "\n\n".join(parties) or "Je n'ai rien trouvé pour cette demande."}


# ---------- routage ----------
def _suivante(courant: str):
    def route(etat: Etat):
        etapes = etat.get("etapes", [])
        i = etapes.index(courant) + 1 if courant in etapes else 0
        suivant = etapes[i] if i < len(etapes) else "repondre"
        return suivant
    return route


def creer_graphe(checkpointer=None):
    g = StateGraph(Etat)
    for nom, fn in [("analyser", analyser), ("documentaire", documentaire), ("historique", historique),
                    ("brouillon", brouillon), ("approbation", approbation),
                    ("creer_ticket", creer_ticket), ("repondre", repondre)]:
        g.add_node(nom, fn)
    cibles = {"documentaire": "documentaire", "historique": "historique",
              "brouillon": "brouillon", "repondre": "repondre"}
    g.add_edge(START, "analyser")
    g.add_conditional_edges("analyser", _suivante(""), cibles)
    g.add_conditional_edges("documentaire", _suivante("documentaire"), cibles)
    g.add_conditional_edges("historique", _suivante("historique"), cibles)
    g.add_conditional_edges("brouillon", apres_brouillon, {"approbation": "approbation", "repondre": "repondre"})
    g.add_conditional_edges("approbation", apres_approbation, {"creer_ticket": "creer_ticket", "repondre": "repondre"})
    g.add_edge("creer_ticket", "repondre")
    g.add_edge("repondre", END)
    return g.compile(checkpointer=checkpointer)


graph = creer_graphe()      # pour LangGraph Studio


async def traiter(app, question: str, utilisateur: str = "alice", thread_id: str = "demo"):
    config = {"configurable": {"thread_id": thread_id, "utilisateur": utilisateur}}
    print(f"\n=== {utilisateur} : {question}")
    entree = {"question": question}
    while True:
        async for evenement in app.astream(entree, config, stream_mode="updates"):
            for noeud, maj in evenement.items():
                if noeud != "__interrupt__":
                    print(f"  -> nœud : {noeud}")
        etat = await app.aget_state(config)
        if not etat.next:                                    # terminé
            print("\n" + etat.values["reponse"])
            return etat.values
        demande = etat.tasks[0].interrupts[0].value          # en pause : validation humaine
        b = demande["brouillon"]
        print(f"\n[VALIDATION HUMAINE] Brouillon de ticket pour {b['equipment_id']}\n"
              f"  Titre : {b['title']}\n  Description : {b['description']}")
        choix = input("Approuver la création de ce ticket ? (o/n) : ").strip().lower()
        entree = Command(resume={"approuve": choix == "o"})


if __name__ == "__main__":
    app = creer_graphe(InMemorySaver())
    asyncio.run(traiter(app, "Le voyant orange de la POMPE-01 est revenu. "
                             "Consulte les dernières interventions et prépare un ticket."))