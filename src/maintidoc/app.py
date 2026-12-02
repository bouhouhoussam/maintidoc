"""Étape 7 : interface Streamlit de MaintiDoc."""
from pathlib import Path

import streamlit as st

from maintidoc.extraction import DATA
from maintidoc.pipeline import ingerer
from maintidoc.rag import repondre

st.set_page_config(page_title="MaintiDoc", page_icon="🔧", layout="wide")
st.title("🔧 MaintiDoc")
st.caption("Assistant documentaire : réponses sourcées à partir de vos PDF (texte, tableaux, images).")

# --- Barre latérale : téléversement d'un PDF ---
with st.sidebar:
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
        st.success(f"{chemin.name} indexé.")
    st.write("Document actif :", st.session_state.get("document", "attention_is_all_you_need.pdf"))

# --- Historique du chat ---
if "messages" not in st.session_state:
    st.session_state["messages"] = []

for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        for im in msg.get("images", []):
            if Path(im["chemin"]).exists():
                st.image(im["chemin"], caption=f"Page {im['page']} (similarité CLIP {im['similarite']})", width=320)
        if msg.get("passages"):
            with st.expander("Sources"):
                for p in msg["passages"]:
                    st.markdown(f"**{p['type']}** · {p['document']} · page {p['page']} · score {p['score']}")
                    st.caption(p["texte"][:300].replace("\n", " ") + "...")

# --- Nouvelle question ---
question = st.chat_input("Posez votre question sur le document...")
if question:
    st.session_state["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Recherche et génération..."):
            res = repondre(question)
        st.markdown(res["reponse"])
        for im in res["images"]:
            if Path(im["chemin"]).exists():
                st.image(im["chemin"], caption=f"Page {im['page']} (similarité CLIP {im['similarite']})", width=320)
        with st.expander("Sources"):
            for p in res["passages"]:
                st.markdown(f"**{p['type']}** · {p['document']} · page {p['page']} · score {p['score']}")
                st.caption(p["texte"][:300].replace("\n", " ") + "...")
    st.session_state["messages"].append({
        "role": "assistant", "content": res["reponse"],
        "images": res["images"], "passages": res["passages"]})