# MaintiDoc : RAG agentique multi-modal

Assistant documentaire pour techniciens de maintenance : il répond à partir d'un PDF
(texte, tableaux, images) avec des **références vérifiables** (page, type, score).
Projet « IA Générative Multi-Modale et Agentique », **Étape 1 : RAG agentique multi-modal** et
**Étape 3 : orchestration agentique et MCP** (plus bas).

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

![Réponse](docs/streamlit_reponse.png)
![Sources](docs/streamlit_sources1.png)
![Sources (suite)](docs/streamlit_sources2.png)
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

## Corpus de maintenance (complément de l'étape 1)

- [x] 30 documents techniques, deux familles : pompes (13) et compresseurs d'air (17)
- [x] Catalogue : titre, famille, version, source, droits d'accès (`data/catalogue.json`)
- [x] Indexation `bge-m3` dans pgvector, recherche filtrée selon l'utilisateur
- [x] Tests documentaires et d'accès : [docs/rapport_corpus.md](docs/rapport_corpus.md)
- [x] Corpus branché sur le serveur MCP, l'orchestrateur et son interface Streamlit
- [x] API FastAPI (`api.py`, port 8000)

Les documents viennent du ministère américain de l'Énergie et de la marine américaine. Ils sont en
anglais ; `bge-m3` est multilingue, les questions peuvent donc être posées en français.

```powershell
ollama pull bge-m3
uv run python -m maintidoc.corpus              # télécharge les 30 PDF (19 Mo) dans data/corpus
uv run python -m maintidoc.indexation_corpus   # indexe environ 1 170 passages
uv run python -m maintidoc.evaluer_corpus      # tests, écrit docs/rapport_corpus.md
```

| Fichier (`src/maintidoc/`) | Rôle |
|---|---|
| `corpus.py` | Lecture du catalogue et téléchargement des PDF |
| `indexation_corpus.py` | Découpage, embeddings, recherche avec filtre d'accès |
| `evaluer_corpus.py` | Tests de recherche et de droits d'accès |
| `identites.py` | Jetons des utilisateurs simulés |
| `api.py` | API FastAPI : questions, historique, tickets, décision humaine |

**Réponses citées** : le LLM remplit un schéma Pydantic où chaque phrase indique les passages qui la
prouvent. Une phrase sans passage est retirée ; titres et pages viennent de la base, pas du LLM.

**API** : `uv run python -m maintidoc.api`, puis documentation interactive sur http://127.0.0.1:8000/docs.
Chaque requête exige l'en-tête `Authorization: Bearer <jeton>`.

| Route | Rôle |
|---|---|
| `POST /questions` | Pose une question ; peut renvoyer un brouillon à approuver |
| `POST /demandes/{id}/decision` | Approuve ou annule, une seule fois, par l'auteur de la demande |
| `GET /equipements/{id}/historique` et `/tickets` | Lecture, selon les droits |

![Réponse citée](docs/orchestrateur_streamlit_sources.png)

**Limite observée** : une page citée ne garantit pas que la phrase soit exacte. Exemple relevé pendant
les tests : « tous les 3 mois » pour un filtre d'entrée d'air, alors que la page citée indique 6 mois.
L'interface affiche donc les passages complets, à relire avant d'agir.

**Choix de pgvector au lieu de Qdrant** : la base PostgreSQL existait déjà. Elle stocke les vecteurs
et les métadonnées, et applique le filtre des droits pendant la recherche, sans service en plus.

**OCR** : inutile ici, les PDF contiennent déjà du texte. Les pages ignorées sont vides ou ne
contiennent qu'une figure.

## Fine-tuning LoRA (TP 6 appliqué au projet)

- [x] Données : 184 signalements de pannes de pompes et de compresseurs
- [x] Modèle de base évalué, entraînement LoRA, adaptateur et modèle fusionné évalués
- [x] Modèle converti pour Ollama et branché sur les tickets de MaintiDoc

Classement entièrement juste sur 40 signalements de test : **22,5 % avant, 50 % après**
(`qwen3:4b` sans fine-tuning : 40 %). Méthode, résultats et limites : [finetuning/README.md](finetuning/README.md).

Dans l'orchestrateur, `tri.py` fait proposer par ce modèle la catégorie, la priorité et l'état bloqué ou non.
L'humain peut les corriger avant d'approuver ; le jeton signé porte sur le texte final. Si le modèle est
absent, le ticket reste possible et l'humain choisit lui-même.

## Étape 3 : orchestration agentique et MCP

- [x] 2.0 Dépendances (mcp, langchain-mcp-adapters, langgraph-cli)
- [x] 2.1 Agent LangChain : tools prédéfinis et middlewares
- [x] 2.2 RAG agentique avec LangGraph (+ LangGraph Studio)
- [x] 2.3 Serveur MCP (tools de MaintiDoc) testé avec l'inspector
- [x] 2.4 Agent client MCP en streamable-http (+ n8n)
- [x] 2.5 Orchestrateur multi-agents (documentation, historique, ticket HITL)
- [x] 2.6 Interface Streamlit et README final

L'assistant consulte la documentation et l'historique d'un équipement, propose un ticket de
maintenance, et ne le crée **qu'après l'approbation explicite d'un humain**.

### Graphe de l'orchestrateur

```mermaid
flowchart TD
    D([Question]) --> A[analyser]
    A -.-> DOC["documentaire<br/>MCP 8001"]
    A -.-> H["historique<br/>MCP 8002"]
    A -.-> R[repondre]
    DOC -.-> H
    DOC -.-> R
    H -.-> B[brouillon]
    H -.->|accès refusé| R
    B -.-> AP{{"approbation<br/>interrupt : décision humaine"}}
    B -.->|aucun ticket proposé| R
    AP -.->|approuvé| C["creer_ticket<br/>MCP 8002"]
    AP -.->|annulé| R
    C --> R
    R --> F([Réponse])
```

### Fichiers

| Fichier (`src/maintidoc/`) | Rôle |
|---|---|
| `agent_avance.py` | Agent LangChain : outils prédéfinis et middlewares |
| `graphe.py` | RAG agentique LangGraph (testé dans LangGraph Studio) |
| `mcp_server.py` | Serveur MCP documentaire (port 8001) |
| `agent_mcp.py` | Agent LangChain client du serveur MCP documentaire |
| `approbation.py` | Jeton d'approbation signé (HMAC) |
| `mcp_maintenance.py` | Serveur MCP de maintenance simulé (port 8002) |
| `demo_maintenance.py` | Démonstration des contrôles du serveur de maintenance |
| `orchestrateur.py` | Orchestrateur LangGraph avec interruption humaine |
| `app_orchestrateur.py` | Interface Streamlit de l'orchestrateur |

### Sécurité des tickets

- **Autorisation côté serveur** : alice accède à POMPE-01 et COMPRESSEUR-02, bob à COMPRESSEUR-02
  seulement. Le serveur vérifie les droits à chaque appel.
- **Approbation liée au contenu** : après le clic, l'application signe un jeton valable 10 minutes
  pour cet utilisateur et ce contenu exact. Le LLM n'y a jamais accès ; si le titre ou la
  description change, le serveur refuse.
- **Idempotence** : la même demande approuvée deux fois ne crée qu'un seul ticket.

### Lancement

Une seule fois, créer le secret de signature dans `.env` (fichier ignoré par git) :

```powershell
Add-Content .env "APPROVAL_SECRET=$([guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))"
```

Allumer Docker Desktop et Ollama, puis `docker compose up -d`. Le corpus doit déjà être indexé
(voir « Corpus de maintenance »). Ouvrir ensuite trois terminaux :

```powershell
uv run python -m maintidoc.mcp_server        # terminal 1 : documentation (port 8001)
uv run python -m maintidoc.mcp_maintenance   # terminal 2 : maintenance (port 8002)
uv run streamlit run src/maintidoc/app_orchestrateur.py   # terminal 3 : interface (port 8501)
```

Sans interface : `uv run python -m maintidoc.orchestrateur` (démonstration dans le terminal).
Contrôles de sécurité seuls : `uv run python -m maintidoc.demo_maintenance`.
LangGraph Studio (graphe de `graphe.py`) : `uv run langgraph dev`.

### Captures de l'étape 3

Brouillon exact soumis à l'approbation, puis ticket créé :

![Approbation humaine](docs/orchestrateur_streamlit_approbation.png)
![Ticket créé](docs/orchestrateur_streamlit_ticket.png)

Accès refusé par le serveur (bob sur POMPE-01) :

![Accès refusé](docs/orchestrateur_streamlit_acces_refuse.png)

Orchestrateur dans le terminal :

![Orchestrateur](docs/orchestrateur_validation.png)

LangGraph Studio, inspector MCP et n8n :

![LangGraph Studio](docs/langgraph_studio.png)
![Outils dans l'inspector MCP](docs/mcp_inspector_outils.png)
![Appel dans l'inspector MCP](docs/mcp_inspector_appel.png)
![Workflow n8n](docs/n8n_workflow.png)
![Conversation n8n](docs/n8n_chat.png)

### Limites de l'étape 3

- **Corpus** : les documents sont généraux. Ils ne décrivent pas les voyants de la POMPE-01, l'agent
  répond alors « Les documents ne contiennent pas cette information. » L'interface de l'étape 1
  (`app.py`) et n8n utilisent encore l'article « Attention Is All You Need ».
- **Petit modèle** : `qwen3:4b` peut mal classer une demande ou mal rédiger un brouillon, d'où la
  relecture humaine.
- **Service simulé** : utilisateurs, historique et tickets sont en mémoire. Les tickets créés
  disparaissent au redémarrage du serveur ; les demandes en attente, à celui de l'interface.
- **Identités simulées** : le choix alice / bob remplace une vraie connexion.

## Étape 4 : bot Telegram

- [x] Bot Telegram (aiogram) relié à l'API FastAPI
- [x] Questions, photos, historique, tickets, approbation et annulation
- [x] Comptes Telegram reliés à des utilisateurs autorisés, droits vérifiés côté serveur
- [x] Tests automatiques du bot et de l'API (`uv run pytest tests`)
- [x] Démonstration avec un vrai compte Telegram
- [x] Docker Compose complet (`Dockerfile`, `docker-compose.yml`)
- [x] Évaluation sur 150 scénarios : **143/150** réussis, dont 100 % des 65 tests d'accès, d'injection et d'approbation
  ([rapport](docs/rapport_evaluation.md))

| Commande | Fonction |
|---|---|
| `/start` | Commencer |
| `/ask <question>` ou texte libre | Question documentaire, réponse avec sources |
| photo avec légende (`/analyze` rappelle comment faire) | Description de la photo, puis réponse documentaire |
| `/history POMPE-01`, `/tickets POMPE-01` | Historique, tickets ouverts |
| `/create_ticket POMPE-01 <problème>` | Préparer un brouillon |
| boutons, `/approve`, `/cancel` | Corriger la priorité, approuver le contenu affiché, annuler |

### Captures du bot

Connexion, historique de la POMPE-01, puis réponse avec ses sources :

![Bot Telegram : historique et question](docs/telegram_question.png)

Photo analysée, puis réponse avec sa source (image de test fabriquée : `data/photo_test_pompe.png`) :

![Bot Telegram : photo](docs/telegram_photo.png)

Ticket créé seulement après l'approbation du technicien :

![Bot Telegram : ticket approuvé](docs/telegram_ticket.png)

### Installer le bot

1. Dans Telegram, écrire `/newbot` à **@BotFather** et choisir un nom.
2. Ajouter deux lignes dans `.env`, sans jamais publier ce fichier :

   ```
   TELEGRAM_BOT_TOKEN=le_token_donne_par_BotFather
   TELEGRAM_COMPTES=
   ```

3. Lancer Docker Desktop, Ollama, `docker compose up -d`, puis un terminal par ligne :

   ```powershell
   uv run python -m maintidoc.mcp_server
   uv run python -m maintidoc.mcp_maintenance
   uv run python -m maintidoc.api
   uv run python -m maintidoc.bot_telegram
   ```

4. Écrire `/start` au bot : il refuse l'accès et affiche l'identifiant du compte. Le mettre dans `.env`
   (`TELEGRAM_COMPTES=123456789:alice`), puis relancer le bot.

### Tout lancer avec Docker

Il faut Docker Desktop, Ollama avec ses modèles (`qwen3:4b`, `bge-m3`, `qwen2.5vl:3b`, et `maintidoc-tri` créé par
`finetuning/exporter_ollama.py`), le corpus indexé et le fichier `.env`.

```powershell
docker compose --profile app up -d --build                    # API et interface web
docker compose --profile app --profile telegram up -d         # avec le bot Telegram en plus
docker compose --profile app --profile telegram down          # tout arrêter (la base est conservée)
```

Interface : http://127.0.0.1:8501. API : http://127.0.0.1:8000/docs. `docker compose up -d` seul lance uniquement la base.

- Une seule image pour les cinq services ; les versions des bibliothèques sont figées par `uv.lock`.
- Les serveurs MCP ne sont pas accessibles depuis l'extérieur de Docker ; l'API et l'interface, seulement depuis ce PC.
- `.env` n'est pas copié dans l'image, et chaque service ne reçoit que les secrets dont il a besoin.
- Les modèles restent dans Ollama, sur le PC, pour utiliser la carte graphique.
- Un seul bot à la fois : arrêter celui du terminal avant de lancer celui de Docker.
- L'image ne contient ni torch ni CLIP : la recherche d'images de l'étape 1 fonctionne seulement hors Docker.

### Sécurité

- Un compte absent de la liste est refusé, et le bot ne répond pas dans les groupes.
- Rien n'est créé sans l'accord de l'auteur de la demande ; un double clic ne crée qu'un ticket.
- La description de la photo est transmise à part de la question : un texte photographié ne peut ni
  déclencher un ticket, ni choisir l'équipement. Les métadonnées de la photo (GPS) sont retirées.

### Limites

- Le modèle de vision (`qwen2.5vl:3b`) peut mal décrire une photo, et un texte trompeur sur l'image peut
  orienter la recherche documentaire. La description est donc affichée « à vérifier ».
- Les demandes en attente sont en mémoire : elles sont perdues si le bot ou l'API redémarre.
- Les messages passent par les serveurs de Telegram ; les modèles, eux, restent locaux.
