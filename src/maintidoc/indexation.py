"""Étape 4 : embeddings (Ollama) + indexation dans PGVector."""
import psycopg
from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.postgres import PGVectorStore

from maintidoc.config import DB_HOTE, DB_PORT, URL_BASE, URL_OLLAMA
from maintidoc.extraction import DATA, extraire

TABLE = "chunks_texte"          # LlamaIndex la préfixe par "data_"
EMBED_DIM = 768                 # dimension de nomic-embed-text

embed_model = OllamaEmbedding(
    model_name="nomic-embed-text",
    base_url=URL_OLLAMA,
)


def get_vector_store() -> PGVectorStore:
    return PGVectorStore.from_params(
        database="maintidoc", host=DB_HOTE, port=DB_PORT,
        user="maintidoc", password="maintidoc",
        table_name=TABLE, embed_dim=EMBED_DIM,
    )


def reset_table():
    """Repart de zéro pour éviter les doublons si on relance."""
    with psycopg.connect(URL_BASE) as conn:
        conn.execute(f"DROP TABLE IF EXISTS data_{TABLE}")


def indexer(pdf):
    textes, tableaux, _images = extraire(pdf)
    splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
    nodes = splitter.get_nodes_from_documents(textes + tableaux)
    print(f"{len(nodes)} chunks à indexer")

    reset_table()
    storage = StorageContext.from_defaults(vector_store=get_vector_store())
    return VectorStoreIndex(
        nodes, storage_context=storage,
        embed_model=embed_model, show_progress=True,
    )


def charger_index() -> VectorStoreIndex:
    return VectorStoreIndex.from_vector_store(
        get_vector_store(), embed_model=embed_model)


if __name__ == "__main__":
    indexer(DATA / "attention_is_all_you_need.pdf")

    retriever = charger_index().as_retriever(similarity_top_k=3)
    question = "What is multi-head attention?"
    print(f"\nQuestion : {question}")
    for r in retriever.retrieve(question):
        m = r.node.metadata
        print(f"\n[score {r.score:.3f}] {m['type']} - page {m['page']}")
        print(r.node.get_content()[:250].replace("\n", " "))