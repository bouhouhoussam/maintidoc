"""Interface Streamlit de MaintiDoc : mode RAG classique ou mode agentique (LangChain)."""
import uuid
from pathlib import Path

import streamlit as st

from maintidoc.agent import creer_agent, interroger
from maintidoc.extraction import DATA
from maintidoc.pipeline import ingerer
from maintidoc.rag import repondre

st.set_page_config(page_title="MaintiDoc", page_icon="🔧", layout="wide")
st.title("🔧 MaintiDoc")
st.caption("Assistant documentaire : réponses sourcées à partir de vos PDF (texte, tableaux, images).")


@st.cache_resource
def get_agent():
    return creer_agent()


if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "thread" not in st.session_state:
    st.session_state["thread"] = str(uuid.uuid4())


def afficher_details(d: dict):
    """Affiche outils, images et sources d'une réponse."""
    if d.get("mode") == "agent":
        if d.get("outils"):
            st.caption("🛠️ Outils choisis par l'agent : " + " ; ".join(d["outils"]))
        else:
            st.caption("🛠️ Aucun outil appelé (salutation ou réponse depuis la mémoire).")
    for im in d.get("images", []):
        if Path(im["chemin"]).exists():
            st.image(im["chemin"], width=320,
                     caption=f"Page {im['page']} (similarité CLIP {im['similarite']})")
    if d.get("passages"):
        with st.expander("Sources"):
            for p in d["passages"]:
                st.markdown(f"**{p['type']}** · {p['document']} · page {p['page']} · score {p['score']}")
                st.caption(p["texte"][:300].replace("\n", " ") + "...")
    if d.get("sources"):
        with st.expander("Sources (résultats des outils)"):
            st.text("\n\n".join(d["sources"]))


# --- Barre latérale ---
with st.sidebar:
    st.header("Mode")
    mode_agent = st.checkbox("Mode agentique (LangChain)", value=True,
                             help="Le LLM choisit lui-même ses outils de recherche et garde la mémoire de la conversation.")
    if st.button("Nouvelle conversation"):
        st.session_state["messages"] = []
        st.session_state["thread"] = str(uuid.uuid4())
        st.rerun()

    st.header("Document")
    fichier = st.file_uploader("Téléverser un PDF", type="pdf")
    if fichier and st.button("Indexer ce PDF"):
        DATA.mkdir(exist_ok=True)
        chemin = DATA / fichier.name.replace(" ", "_")
        chemin.write_bytes(fichier.getvalue())
        with st.spinner("Extraction, embeddings, descriptions d'images, CLIP... (quelques minutes)"):
            ingerer(chemin)
        st.session_state["document"] = chemin.name
        st.session_state["messages"] = []
        st.session_state["thread"] = str(uuid.uuid4())
        st.success(f"{chemin.name} indexé.")
    st.write("Document actif :", st.session_state.get("document", "attention_is_all_you_need.pdf"))

# --- Historique ---
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("details"):
            afficher_details(msg["details"])

# --- Nouvelle question ---
question = st.chat_input("Posez votre question sur le document...")
if question:
    st.session_state["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("L'agent réfléchit..." if mode_agent else "Recherche et génération..."):
            if mode_agent:
                res = interroger(get_agent(), question, st.session_state["thread"])
                details = {"mode": "agent", "outils": res["outils"],
                           "sources": res["sources"], "images": res["images"]}
            else:
                res = repondre(question)
                details = {"mode": "classique", "passages": res["passages"],
                           "images": res["images"]}
        st.markdown(res["reponse"])
        afficher_details(details)
    st.session_state["messages"].append(
        {"role": "assistant", "content": res["reponse"], "details": details})