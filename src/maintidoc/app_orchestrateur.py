"""Étape 2.6 : interface Streamlit de l'orchestrateur (étapes, brouillon exact, approbation humaine)."""
import asyncio
import json
import uuid

import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from maintidoc.identites import JETONS
from maintidoc.orchestrateur import AVERTISSEMENT, creer_graphe, message_erreur
from maintidoc.tri import CATEGORIES, PRIORITES, description_finale

NOMS_ETAPES = {
    "analyser": "🧭 Analyse de la demande",
    "documentaire": "📄 Agent documentaire (serveur MCP 8001)",
    "historique": "🛠️ Historique et tickets ouverts (serveur MCP 8002)",
    "brouillon": "📝 Rédaction du brouillon de ticket",
    "approbation": "🙋 Décision humaine reçue",
    "creer_ticket": "🎫 Création du ticket (serveur MCP 8002)",
    "repondre": "✅ Réponse finale",
}
EXEMPLE = ("Le voyant orange de la POMPE-01 est revenu. "
           "Consulte les dernières interventions et prépare un ticket.")

st.set_page_config(page_title="MaintiDoc : orchestrateur", page_icon="🔧", layout="wide")


@st.cache_resource
def get_graphe():
    return creer_graphe(InMemorySaver())     # garde le workflow en pause pendant l'approbation


# demandes : liste de {question, utilisateur, thread, etapes, valeurs, attente, erreur}
if "demandes" not in st.session_state:
    st.session_state["demandes"] = []


# ---------- exécution du workflow ----------
async def _executer(demande: dict, entree, afficher):
    app = get_graphe()
    # l'utilisateur est celui qui a posé la question : il ne change pas pendant l'approbation
    config = {"configurable": {"thread_id": demande["thread"], "utilisateur": demande["utilisateur"]}}
    async for evenement in app.astream(entree, config, stream_mode="updates"):
        for noeud in evenement:
            if noeud != "__interrupt__":
                demande["etapes"].append(noeud)
                afficher(NOMS_ETAPES.get(noeud, noeud))
    etat = await app.aget_state(config)
    demande["valeurs"] = dict(etat.values)
    demande["attente"] = etat.tasks[0].interrupts[0].value if etat.next else None


def lancer(demande: dict, entree, titre: str):
    """Exécute le workflow jusqu'à la fin ou jusqu'à la prochaine demande d'approbation."""
    with st.status(titre, expanded=True) as statut:
        try:
            asyncio.run(_executer(demande, entree, st.write))
            statut.update(label="Terminé", state="complete")
        except Exception as e:
            demande["erreur"] = message_erreur(e)
            demande["attente"] = None
            statut.update(label="Échec", state="error")


def decider(demande: dict, decision: dict):
    """Clic sur un bouton : la décision est enregistrée une seule fois, puis le workflow reprend."""
    if demande["attente"]:
        demande["decision"] = decision
        demande["attente"] = None


# ---------- affichage ----------
def _liste(texte):
    try:
        donnees = json.loads(texte)
        return donnees if isinstance(donnees, list) else None
    except (json.JSONDecodeError, TypeError):
        return None


def afficher_resultat(demande: dict):
    v = demande.get("valeurs") or {}
    if demande["etapes"]:
        with st.expander(f"Étapes exécutées ({len(demande['etapes'])})"):
            for noeud in demande["etapes"]:
                st.write(NOMS_ETAPES.get(noeud, noeud))
    if v.get("reponse_doc"):
        st.markdown("**Documentation**")
        st.markdown(v["reponse_doc"])
    if v.get("sources"):
        st.caption(f"⚠️ {AVERTISSEMENT}")
        with st.expander(f"Sources citées ({len(v['sources'])}) : à relire avant d'agir"):
            for s in v["sources"]:
                st.markdown(f"**[{s['numero']}] {s['titre']}**, page {s['page']} (version {s['version']})")
                st.caption(f"{s['document']} · score {s['score']}")
                st.text(" ".join(s["texte"].split()))     # passage complet, pour vérifier la réponse
    if v.get("historique"):
        st.markdown(f"**Historique de {v.get('equipment_id')}**")
        interventions = _liste(v["historique"])
        if interventions:
            st.table(interventions)
        elif interventions == []:
            st.write("Aucune intervention enregistrée.")
        else:
            st.error(v["historique"])            # accès refusé par le serveur
    tickets = _liste(v.get("tickets_ouverts"))
    if tickets:
        st.markdown("**Tickets déjà ouverts au moment de la demande**")
        st.table([{k: t.get(k) for k in ("id", "title", "description", "cree_par")} for t in tickets])
    if v.get("ticket"):
        try:
            t = json.loads(v["ticket"])
            etat = "existait déjà (pas de doublon)" if t.get("deja_cree") else "créé"
            st.success(f"Ticket {t['id']} {etat} : {t['title']}")
        except (json.JSONDecodeError, KeyError, TypeError):
            st.error(f"Ticket non créé : {v['ticket']}")
    for note in v.get("notes") or []:
        st.info(note)
    if demande.get("erreur"):
        st.error(demande["erreur"])


def afficher_approbation(demande: dict):
    """Affiche le contenu exact du ticket (texte brut) et les deux boutons."""
    b = demande["attente"]["brouillon"]
    with st.container(border=True):
        st.subheader("🙋 Validation humaine requise")
        st.write(f"Aucun ticket n'est encore créé. Voici le contenu exact qui sera envoyé "
                 f"au nom de **{demande['utilisateur']}** :")
        # classement proposé par le modèle fine-tuné : l'humain peut le corriger avant d'approuver
        st.caption("Classement proposé par le modèle fine-tuné : corrigez-le si besoin, surtout la priorité.")
        c, cle_c = b["classement"], demande["thread"]
        c1, c2, c3 = st.columns(3)
        classement = {
            "categorie": c1.selectbox("Catégorie", CATEGORIES, CATEGORIES.index(c["categorie"]), key=f"cat-{cle_c}"),
            "priorite": c2.selectbox("Priorité", PRIORITES, PRIORITES.index(c["priorite"]), key=f"prio-{cle_c}"),
            "bloquant": c3.selectbox("Équipement bloqué", [False, True], int(c["bloquant"]), key=f"bloq-{cle_c}",
                                     format_func=lambda v: "oui" if v else "non")}
        b = {**b, "classement": classement}
        b["description"] = description_finale(b)
        for nom, cle in (("Équipement", "equipment_id"), ("Titre", "title"), ("Description", "description")):
            st.caption(nom)
            st.code(b[cle], language=None, wrap_lines=True)
        gauche, droite = st.columns(2)
        gauche.button("✅ Approuver et créer le ticket", type="primary", width="stretch",
                      key=f"oui-{demande['thread']}", on_click=decider, args=(demande, {"approuve": True, "classement": classement}))
        droite.button("❌ Annuler", width="stretch",
                      key=f"non-{demande['thread']}", on_click=decider, args=(demande, {"approuve": False}))


# ---------- page ----------
demandes = st.session_state["demandes"]
en_attente = any(d["attente"] for d in demandes)

st.title("🔧 MaintiDoc : orchestrateur")
st.caption("Documentation, historique de maintenance et tickets. "
           "Un ticket n'est jamais créé sans votre approbation.")

with st.sidebar:
    st.header("Utilisateur")
    utilisateur = st.selectbox("Je suis", list(JETONS), disabled=en_attente,
                               help="Identité simulée. Le serveur de maintenance vérifie les droits.")
    st.caption("alice : POMPE-01 et COMPRESSEUR-02  \nbob : COMPRESSEUR-02 seulement")
    st.header("Exemple")
    st.code(EXEMPLE, language=None, wrap_lines=True)
    if st.button("Effacer les demandes", disabled=en_attente or not demandes):
        st.session_state["demandes"] = []
        st.rerun()

for demande in demandes:
    with st.chat_message("user"):
        st.caption(demande["utilisateur"])
        st.markdown(demande["question"])
    with st.chat_message("assistant"):
        if "decision" in demande:                # reprise après le clic
            decision = demande.pop("decision")
            lancer(demande, Command(resume=decision),
                   "Création du ticket..." if decision["approuve"] else "Annulation...")
            st.rerun()
        afficher_resultat(demande)
        if demande["attente"]:
            afficher_approbation(demande)

question = st.chat_input("Décidez d'abord pour le ticket ci-dessus" if en_attente
                         else "Décrivez le problème ou posez votre question...", disabled=en_attente)
if question:
    demande = {"question": question, "utilisateur": utilisateur, "thread": str(uuid.uuid4()),
               "etapes": [], "valeurs": None, "attente": None, "erreur": None}
    with st.chat_message("user"):
        st.caption(utilisateur)
        st.markdown(question)
    with st.chat_message("assistant"):
        lancer(demande, {"question": question}, "Traitement de la demande...")
    demandes.append(demande)
    st.rerun()
