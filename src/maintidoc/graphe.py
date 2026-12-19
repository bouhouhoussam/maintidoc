"""Étape 2.2 : RAG agentique avec LangGraph (recherche, notation, reformulation, réponse)."""
from langchain.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from maintidoc.agent import SYSTEME, rechercher_documents, rechercher_images

OUTILS = [rechercher_documents, rechercher_images]

SYSTEME_REPONSE = (
    "Tu es MaintiDoc. Réponds à la question de l'utilisateur en français (3 à 5 phrases), "
    "uniquement à partir des résultats des outils ci-dessus. Cite la page, par exemple [p.4]. "
    "Pour les images, donne exactement la page et le fichier renvoyés. "
    "Si les résultats ne contiennent pas la réponse, dis-le : n'invente rien."
)

SYSTEME_AGENT = SYSTEME + (
    " IMPORTANT : pour toute demande de figure, d'image, de schéma ou de diagramme, tu DOIS appeler "
    "rechercher_images, même si tu as déjà parlé du sujet plus tôt. Pour toute nouvelle question sur "
    "le contenu du document, appelle rechercher_documents.")


class Etat(MessagesState):
    """État du graphe : la liste des messages + le verdict de la notation."""
    pertinent: bool


def _llm():
    return ChatOllama(model="qwen3:4b", base_url="http://127.0.0.1:11434",
                      temperature=0, reasoning=False)


# ---------- fonctions utilitaires ----------
def _est_reformulation(m) -> bool:
    return isinstance(m, HumanMessage) and m.name == "reformulation"


def _question(messages) -> str:
    """Dernière vraie question de l'utilisateur (hors reformulations automatiques)."""
    return next(m.content for m in reversed(messages)
                if isinstance(m, HumanMessage) and not _est_reformulation(m))


def _nb_reformulations(messages) -> int:
    """Nombre de reformulations faites pour la question en cours."""
    n = 0
    for m in reversed(messages):
        if _est_reformulation(m):
            n += 1
        elif isinstance(m, HumanMessage):
            break
    return n


# ---------- nœuds du graphe ----------
def agent(state: Etat):
    """Le LLM décide : appeler un outil ou répondre directement."""
    llm = _llm().bind_tools(OUTILS)
    return {"messages": [llm.invoke([SystemMessage(SYSTEME_AGENT)] + state["messages"])]}

def noter(state: Etat):
    """Vérifie si les passages trouvés sont pertinents pour la question."""
    docs = []
    for m in reversed(state["messages"]):          # résultats du dernier appel d'outils
        if not isinstance(m, ToolMessage):
            break
        if m.name == "rechercher_documents":
            docs.append(m.content)
    if not docs:                                    # pas de recherche documentaire (ex. images)
        return {"pertinent": True}
    if _nb_reformulations(state["messages"]) >= 1:  # déjà reformulé une fois : inutile de noter, on répond
        return {"pertinent": False}
    prompt = (f"Question : {_question(state['messages'])}\n\nPassages trouvés :\n{chr(10).join(docs)[:2500]}\n\n"
              "Ces passages permettent-ils de répondre à la question ? Réponds uniquement par oui ou non.")
    verdict = _llm().invoke(prompt).content.strip().lower()
    return {"pertinent": verdict.startswith("oui")}


def reecrire(state: Etat):
    """Reformule la question pour relancer la recherche."""
    prompt = (f"Reformule cette question en une courte phrase de mots-clés en anglais, "
              f"pour chercher dans un article scientifique : {_question(state['messages'])}\n"
              "Réponds uniquement par la reformulation.")
    nouvelle = _llm().invoke(prompt).content.strip()
    return {"messages": [HumanMessage(
        content=f"Les résultats n'étaient pas pertinents. Relance rechercher_documents avec : {nouvelle}",
        name="reformulation")]}


def generer(state: Etat):
    """Rédige la réponse finale à partir des résultats des outils."""
    return {"messages": [_llm().invoke([SystemMessage(SYSTEME_REPONSE)] + state["messages"])]}


# ---------- routage ----------
def apres_agent(state: Etat):
    return "outils" if state["messages"][-1].tool_calls else END


def apres_notation(state: Etat):
    if state["pertinent"] or _nb_reformulations(state["messages"]) >= 1:   # une seule reformulation
        return "generer"
    return "reecrire"


# ---------- construction ----------
def creer_graphe(checkpointer=None):
    g = StateGraph(Etat)
    g.add_node("agent", agent)
    g.add_node("outils", ToolNode(OUTILS))
    g.add_node("noter", noter)
    g.add_node("reecrire", reecrire)
    g.add_node("generer", generer)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", apres_agent, {"outils": "outils", END: END})
    g.add_edge("outils", "noter")
    g.add_conditional_edges("noter", apres_notation, {"generer": "generer", "reecrire": "reecrire"})
    g.add_edge("reecrire", "agent")
    g.add_edge("generer", END)
    return g.compile(checkpointer=checkpointer)


graph = creer_graphe()      # version sans mémoire pour LangGraph Studio (il gère la persistance)


def poser(app, question: str, thread_id: str = "graphe") -> str:
    config = {"configurable": {"thread_id": thread_id}}
    print(f"\nQuestion : {question}")
    for evenement in app.stream({"messages": [HumanMessage(question)]}, config, stream_mode="updates"):
        for noeud in evenement:
            print(f"  -> nœud : {noeud}")
    reponse = app.get_state(config).values["messages"][-1].content.split("</think>")[-1].strip()
    print(f"Réponse : {reponse}")
    return reponse


if __name__ == "__main__":
    app = creer_graphe(InMemorySaver())             # avec mémoire de conversation
    print(app.get_graph().draw_mermaid())
    poser(app, "Bonjour !")
    poser(app, "Qu'est-ce que l'attention multi-têtes ?")
    poser(app, "Montre-moi la figure de l'attention multi-têtes.")
    poser(app, "Et combien de têtes utilise-t-on ?")      # question de suivi : teste la mémoire