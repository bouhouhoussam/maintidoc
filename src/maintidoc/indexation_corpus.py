"""Corpus de maintenance : indexation BGE-M3 dans pgvector et recherche filtrée par droits d'accès."""
import re

import psycopg
import pymupdf
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.vector_stores import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.postgres import PGVectorStore

from maintidoc.config import DB_HOTE, DB_PORT, URL_OLLAMA
from maintidoc.corpus import charger_catalogue, chemin
from maintidoc.db import DATABASE_URL

TABLE = "chunks_corpus"         # LlamaIndex la préfixe par "data_"
EMBED_DIM = 1024                # dimension de bge-m3 (multilingue : question fr, document en)

# Droits documentaires (identités simulées, comme dans mcp_maintenance.py)
DROITS = {"alice": ["pompes", "compresseurs"], "bob": ["compresseurs"]}

embed_model = OllamaEmbedding(model_name="bge-m3", base_url=URL_OLLAMA,
                              embed_batch_size=16)


def _vector_store() -> PGVectorStore:
    return PGVectorStore.from_params(
        database="maintidoc", host=DB_HOTE, port=DB_PORT,
        user="maintidoc", password="maintidoc",
        table_name=TABLE, embed_dim=EMBED_DIM)


def _pages(doc: dict) -> list[Document]:
    """Un Document par page de texte, avec toutes ses métadonnées."""
    pages = []
    with pymupdf.open(chemin(doc)) as pdf:
        for num, page in enumerate(pdf, start=1):
            texte = page.get_text().replace("\x00", "").strip()
            if len(texte) < 40:                 # page vide ou figure seule
                continue
            meta = {"titre": doc["titre"], "document": doc["fichier"], "page": num, "type": "texte",
                    "famille": doc["famille"], "version": doc["version"], "source": doc["source"],
                    "acces": doc["acces"]}
            pages.append(Document(text=texte, metadata=meta,
                                  # seul le titre aide la recherche ; le reste sert au filtrage et aux citations
                                  excluded_embed_metadata_keys=[k for k in meta if k != "titre"]))
    return pages


def indexer_corpus():
    """Réindexe tout le corpus (repart de zéro pour éviter les doublons)."""
    docs = charger_catalogue()
    absents = [d["fichier"] for d in docs if not chemin(d).exists()]
    if absents:
        raise FileNotFoundError(f"PDF absents, lance d'abord maintidoc.corpus : {absents}")
    pages = [p for d in docs for p in _pages(d)]
    noeuds = SentenceSplitter(chunk_size=512, chunk_overlap=64).get_nodes_from_documents(pages)
    print(f"{len(docs)} documents, {len(pages)} pages, {len(noeuds)} passages à indexer")
    embed_model.get_text_embedding("test")      # échoue ici, avant de vider la table, si Ollama est éteint
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(f"DROP TABLE IF EXISTS data_{TABLE}")
    VectorStoreIndex(noeuds, embed_model=embed_model, show_progress=False,
                     storage_context=StorageContext.from_defaults(vector_store=_vector_store()))
    return len(noeuds)


def _mots(texte: str) -> set:
    return set(re.findall(r"\w{4,}", texte.lower()))


def rechercher(question: str, utilisateur: str, k: int = 5) -> list[dict]:
    """Passages les plus proches parmi les documents autorisés. Le filtre est appliqué par la base."""
    droits = DROITS.get(utilisateur)
    if not droits:
        raise PermissionError(f"{utilisateur} n'a accès à aucun document")
    filtres = MetadataFilters(filters=[
        MetadataFilter(key="acces", operator=FilterOperator.IN, value=droits)])
    index = VectorStoreIndex.from_vector_store(_vector_store(), embed_model=embed_model)
    passages, vus = [], []
    for r in index.as_retriever(similarity_top_k=k * 3, filters=filtres).retrieve(question):
        mots = _mots(r.node.get_content())
        # certaines fiches sont recopiées en annexe des guides : on écarte les quasi-doublons
        if any(len(mots & v) > 0.8 * min(len(mots), len(v)) for v in vus):
            continue
        vus.append(mots)
        m = r.node.metadata
        passages.append({"texte": r.node.get_content(), "score": round(float(r.score), 3),
                         **{c: m[c] for c in ("document", "titre", "page", "type", "famille", "version")}})
        if len(passages) == k:
            break
    return passages


if __name__ == "__main__":
    indexer_corpus()
    for p in rechercher("Comment éviter la cavitation d'une pompe ?", "alice", k=3):
        print(f"[{p['score']}] {p['titre']}, p.{p['page']} : {p['texte'][:150]!r}")
