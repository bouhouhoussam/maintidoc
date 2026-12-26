"""Étape 2.4a : agent LangChain qui utilise le serveur MCP de MaintiDoc (streamable-http)."""
import asyncio

from langchain.agents import create_agent
from langchain.messages import AIMessage, HumanMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver

URL_MCP = "http://127.0.0.1:8001/mcp"      # serveur lancé avec : uv run python -m maintidoc.mcp_server

SYSTEME = (
    "Tu es MaintiDoc, un assistant documentaire. Tu réponds en français, de façon claire et concise "
    "(3 à 5 phrases), uniquement à partir des résultats de tes outils. "
    "Utilise rechercher_documents pour toute question sur le contenu du document. "
    "Utilise rechercher_images quand l'utilisateur parle d'une figure, d'un schéma ou d'une image. "
    "Cite toujours la page, par exemple [p.4]. Si les outils ne donnent pas la réponse, dis-le."
)


async def creer_agent():
    client = MultiServerMCPClient({
        "maintidoc": {"transport": "streamable_http", "url": URL_MCP},
    })
    outils = await client.get_tools()                       # outils découverts via MCP
    print("Outils MCP découverts :", [o.name for o in outils])
    llm = ChatOllama(model="qwen3:4b", base_url="http://127.0.0.1:11434",
                     temperature=0, reasoning=False)
    return create_agent(model=llm, tools=outils, system_prompt=SYSTEME,
                        checkpointer=InMemorySaver())


async def poser(agent, question: str, thread_id: str = "mcp") -> str:
    res = await agent.ainvoke({"messages": [HumanMessage(question)]},
                              config={"configurable": {"thread_id": thread_id}})
    msgs = res["messages"]
    dernier = max(i for i, m in enumerate(msgs) if isinstance(m, HumanMessage))
    print(f"\nQuestion : {question}")
    for m in msgs[dernier:]:
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                print(f"  -> outil MCP appelé : {tc['name']}({tc['args']})")
    reponse = msgs[-1].content.split("</think>")[-1].strip()
    print(f"Réponse : {reponse}")
    return reponse


async def main():
    agent = await creer_agent()
    await poser(agent, "Bonjour !")
    await poser(agent, "Qu'est-ce que l'attention multi-têtes ?")
    await poser(agent, "Montre-moi la figure de l'attention multi-têtes.")
    await poser(agent, "Et combien de têtes utilise-t-on ?")


if __name__ == "__main__":
    asyncio.run(main())