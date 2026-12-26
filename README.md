# MaintiDoc : RAG agentique multi-modal

Assistant documentaire pour techniciens de maintenance : il répond à partir d'un PDF
(texte, tableaux, images) avec des **références vérifiables** (page, type, score).
Projet « IA Générative Multi-Modale et Agentique », **Étape 1 : RAG agentique multi-modal**.

## Avancement

- [x] Étape 0 : initialisation du projet (uv, Python 3.12, git)
- [x] Étape 1 : PostgreSQL + pgvector (Docker)
- [x] Étape 2 : document PDF (« Attention Is All You Need »)
- [x] Étape 3 : extraction LlamaIndex / PyMuPDF (texte, tableaux, images)
- [x] Étape 4 : embeddings `nomic-embed-text` + indexation PGVector avec métadonnées
- [x] Étape 5 : images (descriptions `qwen2.5vl:3b` indexées + vecteurs CLIP)
- [x] Étape 6 : pipeline RAG avec Qwen (Ollama), réponses sourcées
- [x] Étape 7 : interface Streamlit (upload PDF, questions, réponses, images, sources)
- [x] Étape 8 : orchestration agentique LangChain (outils, mémoire de conversation)
- [x] Étape 9 : rendu

## Architecture

```
PDF ──► extraction (PyMuPDF + LlamaIndex) ──► texte / tableaux / images
          │                                      │
          │ chunks (512 tokens)                  ├─► descriptions (qwen2.5vl:3b) ─┐
          ▼                                      └─► vecteurs CLIP (ViT-B-32)     │
   embeddings nomic-embed-text (768 d)                         │                │
          └──────────────► PostgreSQL + pgvector ◄─────────────┘ (clip_images, 512 d)
                                   ▲
   Question ──► agent LangChain (qwen3:4b) ── outils : rechercher_documents
                                                       rechercher_images
                                   │
                    réponse + pages citées + images ──► Streamlit
```

| Fichier (`src/maintidoc/`) | Rôle |
|---|---|
| `db.py` | Test de connexion PostgreSQL / pgvector |
| `extraction.py` | Extraction du texte, des tableaux et des images |
| `indexation.py` | Chunking, embeddings Ollama, stockage PGVector |
| `images.py` | Descriptions d'images par un modèle de vision, indexées |
| `clip_images.py` | Vecteurs CLIP des images et recherche texte → image |
| `rag.py` | RAG classique (récupération + génération sourcée) |
| `agent.py` | RAG agentique LangChain (2 outils, mémoire) |
| `pipeline.py` | Ingestion complète d'un PDF |
| `app.py` | Interface Streamlit (mode classique ou agentique) |

## Installation

Prérequis : Python 3.12, [uv](https://docs.astral.sh/uv/), Docker Desktop, [Ollama](https://ollama.com).

```powershell
git clone https://github.com/bouhouhoussam/maintidoc.git
cd maintidoc
uv sync
ollama pull qwen3:4b
ollama pull nomic-embed-text
ollama pull qwen2.5vl:3b
docker compose up -d
```

Sous Windows, si `nltk` refuse un fichier (« Security Violation… multiply-linked file »),
installez en mode copie : `$env:UV_LINK_MODE = "copy"` puis `uv sync --reinstall-package llama-index-core`.

## Utilisation

Indexer le PDF fourni (`data/attention_is_all_you_need.pdf`) :

```powershell
uv run python -m maintidoc.indexation   # texte + tableaux (repart de zéro)
uv run python -m maintidoc.images       # descriptions d'images (quelques minutes)
uv run python -m maintidoc.clip_images  # vecteurs CLIP
```

Lancer l'interface :

```powershell
uv run streamlit run src/maintidoc/app.py
```

Dans la barre latérale : case **Mode agentique** (le LLM choisit ses outils et garde la
mémoire de la conversation) ou RAG classique ; un PDF peut être téléversé et indexé.

## Captures

![Accueil](docs/streamlit_accueil.png)
![Réponse](docs/streamlit_reponse.png)
![Sources](docs/streamlit_sources.png)
![Mode agentique](docs/streamlit_agent.png)

## Limites connues

- Les descriptions d'images sont écrites par un petit modèle de vision (3 milliards de
  paramètres) et peuvent contenir des erreurs de détail ; elles guident la recherche, la
  réponse cite toujours la page pour vérification.
- CLIP est plus performant sur des photos que sur des schémas techniques ; les scores
  de similarité sont bas (0,15 à 0,40) et seul le classement compte.
- Un petit LLM (`qwen3:4b`) peut mal recopier une référence ; l'interface affiche donc
  les images et les passages bruts renvoyés par les outils.
- Les tableaux sans traits de séparation sont détectés de façon approximative.

## Suite du projet

Fine-tuning, orchestration multi-agents avec MCP (historique d'interventions, ticket de
maintenance validé par un humain), clients web / Telegram / Discord, sécurité, déploiement.
## Étape 2 : orchestration multi-agents et MCP

- [x] 2.0 Dépendances (mcp, langchain-mcp-adapters, langgraph-cli)
- [x] 2.1 Agent LangChain : tools prédéfinis et middlewares
- [x] 2.2 RAG agentique avec LangGraph (+ LangGraph Studio)
- [x] 2.3 Serveur MCP (tools de MaintiDoc) testé avec l'inspector
- [x] 2.4 Agent client MCP en streamable-http (+ n8n)
- [ ] 2.5 Orchestrateur multi-agents (documentation, historique, ticket HITL)
- [ ] 2.6 Interface Streamlit et README final
## Suite du projet

Fine-tuning, clients web / Telegram / Discord, sécurité, déploiement.