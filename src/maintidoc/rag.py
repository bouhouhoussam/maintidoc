"""Étape 6 : pipeline RAG (récupération PGVector + CLIP, génération Qwen via Ollama)."""
import ollama

from maintidoc.clip_images import chercher_images
from maintidoc.indexation import charger_index

MODELE_LLM = "qwen3:4b"
client = ollama.Client(host="http://127.0.0.1:11434")

SYSTEME = (
    "Tu es MaintiDoc, un assistant qui répond uniquement à partir du CONTEXTE fourni. "
    "Réponds en français, en 3 à 5 phrases claires, et réponds à toutes les parties de la question. "
    "Après chaque affirmation importante, indique la source entre crochets, par exemple [p.4]. "
    "Si le contexte ne contient pas la réponse, dis-le simplement : n'invente rien. "
    "Ne montre jamais ton raisonnement : donne uniquement la réponse finale."
)


def recuperer(question: str, k: int = 5):
    """Retourne (passages, images) pertinents pour la question."""
    index = charger_index()
    resultats = index.as_retriever(similarity_top_k=k).retrieve(question)
    passages = [{
        "texte": r.node.get_content(),
        "type": r.node.metadata["type"],
        "page": r.node.metadata["page"],
        "document": r.node.metadata["document"],
        "score": round(float(r.score), 3),
    } for r in resultats]
    images = [{"similarite": round(sim, 3), "page": page, "chemin": chemin}
              for sim, page, chemin in chercher_images(question, k=2)]
    return passages, images


def repondre(question: str, k: int = 5) -> dict:
    passages, images = recuperer(question, k)
    contexte = "\n\n".join(
        f"[{p['type']} p.{p['page']}] {p['texte']}" for p in passages)
    rep = client.chat(
        model=MODELE_LLM,
        messages=[
            {"role": "system", "content": SYSTEME},
            {"role": "user", "content": f"CONTEXTE :\n{contexte}\n\nQUESTION : {question}"},
        ],
        think=True,
    )
    texte = rep["message"]["content"]
    texte = texte.split("</think>")[-1].strip()   # sécurité si le raisonnement fuit quand même
    return {"reponse": texte, "passages": passages, "images": images}


if __name__ == "__main__":
    question = "Qu'est-ce que l'attention multi-têtes et pourquoi est-elle utile ?"
    res = repondre(question)
    print(f"Question : {question}\n")
    print(res["reponse"])
    print("\n--- Sources (texte, tableaux, descriptions) ---")
    for p in res["passages"]:
        print(f"- {p['type']} | {p['document']} | page {p['page']} | score {p['score']}")
    print("\n--- Images proches (CLIP) ---")
    for im in res["images"]:
        print(f"- page {im['page']} | similarité {im['similarite']} | {im['chemin'].split(chr(92))[-1]}")