"""Point de comparaison : qwen3:4b (Ollama), déjà utilisé par MaintiDoc, avec schéma JSON imposé et sans fine-tuning."""
import httpx
from commun import CATEGORIES, PRIORITES, charger, evaluer

SCHEMA = {"type": "object", "required": ["categorie", "priorite", "bloquant"], "properties": {
    "categorie": {"enum": list(CATEGORIES.values())}, "priorite": {"enum": list(PRIORITES.values())},
    "bloquant": {"type": "boolean"}}}


def predire(messages):
    r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=120, json={
        "model": "qwen3:4b", "stream": False, "think": False, "messages": messages, "format": SCHEMA,
        "options": {"temperature": 0, "num_ctx": 8192}})
    r.raise_for_status()
    return r.json()["message"]["content"]


if __name__ == "__main__":
    evaluer(predire, charger("test"), "4_qwen3-4b_schema")
