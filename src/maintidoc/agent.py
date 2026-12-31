"""Étape 8 : RAG agentique avec LangChain (outils, mémoire de conversation)."""
from pathlib import Path

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver

from maintidoc.indexation import charger_index

SYSTEME = (
    "Tu es MaintiDoc, un assistant documentaire. Tu réponds en français, de façon claire et concise "
    "(3 à 5 phrases), uniquement à partir des résultats de tes outils. "
    "Utilise rechercher_documents pour toute question sur le contenu du document. "
    "Utilise rechercher_images quand l'utilisateur parle d'une figure, d'un schéma, d'une image ou d'un diagramme. "
    "Tu peux appeler un outil plusieurs fois, avec une question reformulée en anglais si le document est en anglais. "
    "Cite toujours tes sources avec la page, par exemple [p.4]. "
    "Pour les images, donne exactement la page et le fichier renvoyés par rechercher_images, sans les modifier. "
    "Si les outils ne donnent pas la réponse, dis-le : n'invente rien. "
    "Pour une simple salutation ou une question sans rapport avec le document, réponds sans outil."
)

@tool
def rechercher_documents(question: str) -> str:
    """Cherche dans le document (texte, tableaux et descriptions de figures) les passages
    qui répondent à la question. Retourne les passages avec leur type et leur page."""
    resultats = charger_index().as_retriever(similarity_top_k=4).retrieve(question)
    return "\n\n".join(
        f"[{r.node.metadata['type']} p.{r.node.metadata['page']}] {r.node.get_content()[:700]}"
        for r in resultats)


@tool
def rechercher_images(description: str) -> str:
    """Cherche dans le document les images (figures, schémas) qui correspondent à la description
    (en anglais, courte). Retourne la page et le fichier de chaque image trouvée."""
    from maintidoc.clip_images import chercher_images       # CLIP et torch : chargés seulement si besoin
    return "\n".join(
        f"image page {page} (similarité CLIP {sim:.2f}) : {Path(chemin).name}"
        for sim, page, chemin in chercher_images(description, k=2))


def creer_agent():
    llm = ChatOllama(model="qwen3:4b", base_url="http://127.0.0.1:11434",
                     temperature=0, reasoning=True)
    return create_agent(
        model=llm,
        tools=[rechercher_documents, rechercher_images],
        system_prompt=SYSTEME,
        checkpointer=InMemorySaver(),   # mémoire de la conversation
    )


def poser(agent, question: str, thread_id: str = "demo") -> str:
    """Pose une question à l'agent, affiche les outils choisis ce tour-ci, retourne la réponse."""
    res = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    print(f"\nQuestion : {question}")
    msgs = res["messages"]
    dernier = max(i for i, m in enumerate(msgs) if isinstance(m, HumanMessage))
    outils = []
    for m in msgs[dernier:]:                      # uniquement le tour en cours
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                outils.append(tc["name"])
                print(f"  -> outil choisi : {tc['name']}({tc['args']})")
    if not outils:
        print("  -> aucun outil appelé")
    reponse = msgs[-1].content.split("</think>")[-1].strip()
    print(f"Réponse : {reponse}")
    return reponse


def interroger(agent, question: str, thread_id: str = "streamlit") -> dict:
    """Comme poser(), mais retourne tout ce qu'il faut pour l'interface :
    réponse, outils choisis, résultats de la recherche documentaire et images CLIP."""
    res = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    msgs = res["messages"]
    dernier = max(i for i, m in enumerate(msgs) if isinstance(m, HumanMessage))
    outils, sources, images = [], [], []
    for m in msgs[dernier:]:                       # uniquement le tour en cours
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                outils.append(f"{tc['name']}({tc['args']})")
                if tc["name"] == "rechercher_images":
                    description = next(iter(tc["args"].values()), "")
                    images = [{"similarite": round(sim, 3), "page": page, "chemin": chemin}
                              for sim, page, chemin in chercher_images(description, k=2)]
        elif isinstance(m, ToolMessage) and m.name == "rechercher_documents":
            sources.append(m.content)
    reponse = msgs[-1].content.split("</think>")[-1].strip()
    return {"reponse": reponse, "outils": outils, "sources": sources, "images": images}


if __name__ == "__main__":
    agent = creer_agent()
    poser(agent, "Bonjour !")
    poser(agent, "Qu'est-ce que l'attention multi-têtes ?")
    poser(agent, "Montre-moi la figure de l'attention multi-têtes.")
    poser(agent, "Et combien de têtes utilise-t-on ?")   # question de suivi : teste la mémoire