# MaintiDoc

Assistant documentaire pour techniciens de maintenance : RAG agentique multimodal
(texte, images, tableaux) avec réponses sourcées.

**Stack :** LlamaIndex · PostgreSQL + PGVector · CLIP · Ollama (Qwen) · LangChain · Streamlit

## Progression (Étape 1 : RAG agentique multimodal)
- [x] Étape 0 : Initialisation du projet
- [x] Étape 1 : PostgreSQL + pgvector (Docker)
- [x] Étape 2 : Sélection du document PDF
- [x] Étape 3 : Extraction avec LlamaIndex (texte, images, tableaux)
- [x] Étape 4 : Embeddings open source + indexation dans PGVector
- [x] Étape 5 : Images (CLIP + descriptions textuelles indexées)
- [X] Étape 6 : Pipeline RAG avec Qwen (Ollama)
- [x] Étape 7 : Interface Streamlit
- [ ] Étape 8 : Orchestration agentique avec LangChain
- [ ] Étape 9 : Rendu (README, captures)

## Installation
    uv sync
## Document de test
`data/attention_is_all_you_need.pdf` : article « Attention Is All You Need » (texte, figures, tableaux).
## Interface Streamlit

![Accueil](docs/streamlit_accueil.png)
![Réponse](docs/streamlit_reponse.png)
![Sources](docs/streamlit_sources.png)