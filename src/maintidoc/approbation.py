"""Jeton d'approbation : prouve qu'un humain précis a approuvé un contenu précis."""
import base64
import hashlib
import hmac
import json
import os
import time

from dotenv import load_dotenv

load_dotenv()


def _secret() -> bytes:
    secret = os.getenv("APPROVAL_SECRET")
    if not secret:
        raise RuntimeError("APPROVAL_SECRET manquant : ajoute-le dans le fichier .env")
    return secret.encode()


def empreinte(equipment_id: str, title: str, description: str) -> str:
    """Empreinte (SHA-256) du contenu exact du ticket."""
    contenu = json.dumps([equipment_id, title, description], ensure_ascii=False)
    return hashlib.sha256(contenu.encode("utf-8")).hexdigest()


def signer(user_id: str, equipment_id: str, title: str, description: str, validite_s: int = 600) -> str:
    """Appelé par l'application APRÈS l'approbation humaine (jamais par le LLM)."""
    charge = {"user": user_id, "hash": empreinte(equipment_id, title, description),
              "exp": int(time.time()) + validite_s}
    brut = base64.urlsafe_b64encode(json.dumps(charge).encode()).decode()
    signature = hmac.new(_secret(), brut.encode(), hashlib.sha256).hexdigest()
    return f"{brut}.{signature}"


def verifier(token: str, user_id: str, equipment_id: str, title: str, description: str):
    """Appelé par le serveur. Retourne (ok, message)."""
    try:
        brut, signature = token.rsplit(".", 1)
        attendue = hmac.new(_secret(), brut.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, attendue):
            return False, "jeton d'approbation invalide (signature)"
        charge = json.loads(base64.urlsafe_b64decode(brut))
    except Exception:
        return False, "jeton d'approbation illisible"
    if charge["exp"] < time.time():
        return False, "approbation expirée"
    if charge["user"] != user_id:
        return False, "approbation donnée par un autre utilisateur"
    if charge["hash"] != empreinte(equipment_id, title, description):
        return False, "le contenu du ticket diffère de celui qui a été approuvé"
    return True, "ok"