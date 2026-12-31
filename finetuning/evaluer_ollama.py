"""Vérifie que le modèle converti (Ollama, processeur) garde les scores du modèle fusionné."""
import httpx
from commun import charger, evaluer


def predire(messages):
    r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=120, json={
        "model": "maintidoc-tri", "stream": False, "messages": messages,
        "options": {"temperature": 0, "num_ctx": 1024, "num_gpu": 0}})     # laisse la carte graphique à qwen3
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


if __name__ == "__main__":
    evaluer(predire, charger("test"), "5_ollama_q8")
