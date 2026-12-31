"""Étape 2.5a : serveur MCP simulant le service de maintenance (historique, tickets)."""
import json

from mcp.server.fastmcp import Context, FastMCP

from maintidoc.approbation import empreinte, verifier
from maintidoc.config import HOTE

mcp = FastMCP("MaintiDoc-Maintenance", host=HOTE, port=8002)    # http://127.0.0.1:8002/mcp

# ---------- données simulées ----------
# Authentification : le client envoie l'en-tête  Authorization: Bearer <jeton>
UTILISATEURS = {
    "tok-alice": {"id": "alice", "equipements": ["POMPE-01", "COMPRESSEUR-02"]},
    "tok-bob": {"id": "bob", "equipements": ["COMPRESSEUR-02"]},
}

HISTORIQUE = {
    "POMPE-01": [
        {"date": "2026-11-20", "intervention": "Remplacement du joint d'arbre", "technicien": "alice"},
        {"date": "2026-12-02", "intervention": "Voyant orange allumé : filtre encrassé, nettoyage effectué", "technicien": "alice"},
    ],
    "COMPRESSEUR-02": [
        {"date": "2026-10-15", "intervention": "Vidange et changement du filtre à air", "technicien": "bob"},
    ],
}

TICKETS = [
    {"id": "TCK-0001", "equipment_id": "POMPE-01", "title": "Vibrations anormales",
     "description": "Vibrations signalées à pleine charge.", "statut": "ouvert", "cree_par": "alice"},
]
CLES_IDEMPOTENCE = {}      # (utilisateur, empreinte du contenu) -> id du ticket


# ---------- contrôles côté serveur ----------
def _utilisateur(ctx: Context) -> dict:
    en_tetes = ctx.request_context.request.headers
    jeton = en_tetes.get("authorization", "").removeprefix("Bearer ").strip()
    utilisateur = UTILISATEURS.get(jeton)
    if utilisateur is None:
        raise PermissionError("Utilisateur non authentifié")
    return utilisateur


def _controler_acces(utilisateur: dict, equipment_id: str):
    if equipment_id not in utilisateur["equipements"]:
        raise PermissionError(f"{utilisateur['id']} n'est pas autorisé à accéder à {equipment_id}")


# ---------- les 3 outils ----------
@mcp.tool()
def get_equipment_history(equipment_id: str, ctx: Context) -> str:
    """Retourne l'historique des interventions d'un équipement (ex. POMPE-01)."""
    _controler_acces(_utilisateur(ctx), equipment_id)
    return json.dumps(HISTORIQUE.get(equipment_id, []), ensure_ascii=False)


@mcp.tool()
def get_open_tickets(equipment_id: str, ctx: Context) -> str:
    """Retourne les tickets de maintenance ouverts d'un équipement."""
    _controler_acces(_utilisateur(ctx), equipment_id)
    ouverts = [t for t in TICKETS if t["equipment_id"] == equipment_id and t["statut"] == "ouvert"]
    return json.dumps(ouverts, ensure_ascii=False)


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str, ctx: Context) -> str:
    """Crée un ticket de maintenance. Exige un jeton d'approbation humaine valide pour ce contenu exact."""
    utilisateur = _utilisateur(ctx)
    _controler_acces(utilisateur, equipment_id)
    ok, message = verifier(approval_token, utilisateur["id"], equipment_id, title, description)
    if not ok:
        raise PermissionError(f"Création refusée : {message}")
    cle = (utilisateur["id"], empreinte(equipment_id, title, description))
    if cle in CLES_IDEMPOTENCE:                          # idempotence : pas de doublon
        existant = next(t for t in TICKETS if t["id"] == CLES_IDEMPOTENCE[cle])
        return json.dumps({**existant, "deja_cree": True}, ensure_ascii=False)
    ticket = {"id": f"TCK-{len(TICKETS) + 1:04d}", "equipment_id": equipment_id, "title": title,
              "description": description, "statut": "ouvert", "cree_par": utilisateur["id"]}
    TICKETS.append(ticket)
    CLES_IDEMPOTENCE[cle] = ticket["id"]
    return json.dumps({**ticket, "deja_cree": False}, ensure_ascii=False)


def main():
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()