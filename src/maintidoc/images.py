"""Étape 5a : descriptions des images (qwen2.5vl) indexées dans PGVector."""
import io
import json

import ollama
import psycopg
from llama_index.core.schema import TextNode
from PIL import Image

from maintidoc.extraction import DATA, SORTIE, extraire
from maintidoc.indexation import TABLE, charger_index

MODELE_VISION = "qwen2.5vl:3b"
client = ollama.Client(host="http://127.0.0.1:11434")

PROMPT = (
    "You are looking at a figure from a scientific paper. "
    "Describe it precisely in English in 4-6 sentences: what kind of figure it is, "
    "the components, the text labels you can read, and how they are connected."
)


def decrire(chemin: str) -> str:
    """Envoie l'image (réduite à 1024 px max, pour aller plus vite) au modèle de vision."""
    img = Image.open(chemin).convert("RGB")
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    rep = client.chat(
        model=MODELE_VISION,
        messages=[{"role": "user", "content": PROMPT, "images": [buf.getvalue()]}],
    )
    return rep["message"]["content"].strip()


def supprimer_anciennes_descriptions():
    with psycopg.connect("postgresql://maintidoc:maintidoc@127.0.0.1:5433/maintidoc") as conn:
        conn.execute(
            f"DELETE FROM data_{TABLE} WHERE metadata_->>'type' = 'image_description'")


def indexer_descriptions(pdf):
    _textes, _tableaux, images = extraire(pdf)
    cache_fichier = SORTIE / pdf.stem / "descriptions.json"
    cache = json.loads(cache_fichier.read_text(encoding="utf-8")) if cache_fichier.exists() else {}

    nodes = []
    for im in images:
        nom = im.image_path.replace("\\", "/").split("/")[-1]
        if nom not in cache:
            print(f"Description de {nom} (peut prendre 1 à 3 min)...")
            cache[nom] = decrire(im.image_path)
            cache_fichier.write_text(
                json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[{nom}] page {im.metadata['page']}\n{cache[nom]}")
        nodes.append(TextNode(
            text=cache[nom],
            metadata={"type": "image_description", "document": pdf.name,
                      "page": im.metadata["page"], "image_path": im.image_path},
        ))

    supprimer_anciennes_descriptions()
    index = charger_index()
    index.insert_nodes(nodes)
    print(f"\n{len(nodes)} descriptions d'images indexées.")
    return index


if __name__ == "__main__":
    index = indexer_descriptions(DATA / "attention_is_all_you_need.pdf")

    question = "Show the architecture of the Transformer with encoder and decoder"
    print(f"\nQuestion : {question}")
    for r in index.as_retriever(similarity_top_k=3).retrieve(question):
        m = r.node.metadata
        print(f"[score {r.score:.3f}] {m['type']} - page {m['page']}")