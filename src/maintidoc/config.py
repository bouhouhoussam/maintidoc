"""Adresses des services. Par défaut tout est sur ce PC ; Docker Compose les remplace par des variables."""
import os

HOTE = os.getenv("MAINTIDOC_HOTE", "127.0.0.1")          # adresse d'écoute des serveurs (0.0.0.0 dans Docker)
URL_OLLAMA = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
URL_API = os.getenv("API_URL", "http://127.0.0.1:8000")
URL_DOCS = os.getenv("MCP_DOCS_URL", "http://127.0.0.1:8001/mcp")
URL_MAINTENANCE = os.getenv("MCP_MAINTENANCE_URL", "http://127.0.0.1:8002/mcp")
DB_HOTE = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "5433"))
URL_BASE = f"postgresql://maintidoc:maintidoc@{DB_HOTE}:{DB_PORT}/maintidoc"
