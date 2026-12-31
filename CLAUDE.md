# MaintiDoc : consignes pour Claude Code

Projet universitaire « IA Générative Multi-Modale et Agentique » (Pr. Youssfi). Dépôt :
https://github.com/bouhouhoussam/maintidoc. Dossier local : `C:\Users\bouho\Desktop\maintidoc`.

## Qui est l'utilisateur et comment travailler avec lui

- Étudiant débutant, francophone, sous **Windows / PowerShell / VS Code**. Réponds **en français**, simplement.
- Il veut que tu fasses **tout** : créer et modifier les fichiers, lancer les commandes, tester, prendre les captures d'écran et les ranger dans `docs/`, cocher le README.
- À la fin de **chaque étape**, tu t'arrêtes, tu résumes en 2 ou 3 phrases ce qui marche, tu dis ce qui est coché dans le README, puis tu lui dis qu'il peut **pousser** (commit et push). Ne pousse jamais sans qu'il te l'ait dit, et ne passe pas à l'étape suivante avant son feu vert.
- Messages de commit courts, en français, au format `Etape 2.6 : ...`. Un commit par étape.
- Avance par petites étapes. Quand tu changes un fichier, donne-lui le fichier complet plutôt que des patchs partiels.

## Règles de sécurité (obligatoires)

- Le fichier `.env` contient `APPROVAL_SECRET`. **Ne l'affiche jamais, ne le copie jamais, ne le commite jamais.** Vérifie avant chaque commit que `.env` n'apparaît pas dans `git status` (`git check-ignore .env` doit afficher `.env`).
- Les clés d'API (Tavily, etc.) vont uniquement dans `.env`.
- L'IA ne crée jamais un ticket seule : l'approbation humaine est obligatoire (contrainte du prof).

## Environnement technique

- Python 3.12 géré par **uv** : on lance avec `uv run python -m maintidoc.<module>`, on ajoute des paquets avec `uv add`.
- Prérequis à allumer avant les tests : **Docker Desktop** (`docker compose up -d` pour PostgreSQL + pgvector) et **Ollama** (modèles `qwen3:4b`, `nomic-embed-text`, `qwen2.5vl:3b`).
- Le LLM est `qwen3:4b` via `ChatOllama(..., reasoning=False)`. Même avec `reasoning=False`, la réponse peut contenir du texte de réflexion avant `</think>` : toujours garder uniquement ce qui suit `</think>` (fonction `_sans_reflexion`). Un petit modèle peut mal classer ou mal rédiger : toujours prévoir un repli et afficher la sortie brute en cas d'échec.
- Le PDF indexé est « Attention Is All You Need » (article de recherche, pas un manuel d'équipement). Il ne contient donc rien sur les voyants d'une pompe : l'agent documentaire doit répondre « Le document ne contient pas cette information. » dans ce cas.
- Ports : 8001 serveur MCP documentaire, 8002 serveur MCP de maintenance, 2024 LangGraph Studio, 5678 n8n, 11434 Ollama, 8501 Streamlit.

## Architecture (`src/maintidoc/`)

| Fichier | Rôle |
|---|---|
| `agent.py` | Étape 1 : agent LangChain (outils `rechercher_documents`, `rechercher_images`, mémoire) |
| `app.py` | Interface Streamlit de l'étape 1 (mode classique ou agentique) |
| `agent_avance.py` | 2.1 : outils prédéfinis (DuckDuckGo, Tavily, Python REPL) et middlewares (prompt dynamique, modèle dynamique, erreurs d'outils, garde-fou, PII, human-in-the-loop) |
| `graphe.py` | 2.2 : RAG agentique LangGraph (agent, outils, notation, reformulation, réponse), testé avec LangGraph Studio (`langgraph.json`) |
| `mcp_server.py` | 2.3 : serveur MCP documentaire (port 8001, streamable-http), testé avec l'inspector |
| `agent_mcp.py` | 2.4a : agent LangChain client MCP (streamable-http). 2.4b : agent n8n (captures dans `docs/`) |
| `approbation.py` | 2.5a : jeton d'approbation signé (HMAC) lié à l'utilisateur et au contenu exact du ticket |
| `mcp_maintenance.py` | 2.5a : serveur MCP de maintenance simulé (port 8002) : `get_equipment_history`, `get_open_tickets`, `create_ticket` ; contrôle d'accès côté serveur (en-tête `Authorization: Bearer tok-alice` ou `tok-bob`), idempotence |
| `demo_maintenance.py` | 2.5a : démonstration des 7 contrôles du serveur de maintenance |
| `app_orchestrateur.py` | 2.6 : interface Streamlit de l'orchestrateur (approbation ou annulation du brouillon exact) |
| `tri.py` | TP 6 : classement du ticket par le modèle fine-tuné `maintidoc-tri` (Ollama) |
| `api.py` | API FastAPI (port 8000) : questions, photos, décision, historique, tickets |
| `config.py` | Adresses des services, remplacées par des variables dans Docker |
| `scenarios.py`, `evaluer_scenarios.py`, `rapport_scenarios.py` | Étape 4 : évaluation sur 150 scénarios |
| `photo.py` | Étape 4 : description d'une photo (`qwen2.5vl:3b`) |
| `bot_telegram.py` | Étape 4 : bot Telegram (aiogram), client de l'API ; `TELEGRAM_BOT_TOKEN` et `TELEGRAM_COMPTES` dans `.env` |
| `orchestrateur.py` | 2.5b : orchestrateur LangGraph : analyser, documentaire (MCP docs), historique (MCP maintenance), brouillon de ticket, **approbation humaine (`interrupt`)**, création du ticket, réponse |

## Avancement de l'Étape 2 (checklist du README)

- [x] 2.0 dépendances ; [x] 2.1 agent avancé ; [x] 2.2 LangGraph + Studio ; [x] 2.3 serveur MCP + inspector ; [x] 2.4 agent client MCP + n8n
- [x] 2.5 orchestrateur ; [x] 2.6 interface `app_orchestrateur.py` et README final
- L'utilisateur fait lui-même les commits et les push : lui donner seulement les commandes.

## Ce qu'il reste à faire

- À confirmer avec le prof : le reranker de l'étape 2 (feuille de route) est-il remplacé par le fine-tuning du TP 6 ?
- Optionnel : ajouter le graphe de l'orchestrateur dans `langgraph.json` pour LangGraph Studio.

## Contraintes du prof (feuille de route, Étape 3)

Graphe LangGraph ; serveur MCP simulant le service de maintenance (`get_equipment_history(equipment_id)`, `get_open_tickets(equipment_id)`, `create_ticket(equipment_id, title, description, approval_token)`) ; client MCP ; autorisation côté serveur ; brouillon de ticket ; **interruption pour approbation humaine explicite** liée au contenu exact et à l'utilisateur ; idempotence. Critère : l'assistant consulte l'historique, propose un ticket et ne le crée qu'après approbation.
