"""Démonstration des contrôles du serveur de maintenance (accès, approbation, idempotence)."""
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from maintidoc.approbation import signer

URL = "http://127.0.0.1:8002/mcp"


async def appeler(jeton: str, outil: str, arguments: dict) -> str:
    async with streamablehttp_client(URL, headers={"Authorization": f"Bearer {jeton}"}) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            res = await session.call_tool(outil, arguments)
            texte = res.content[0].text
            return ("REFUSÉ : " if res.isError else "OK : ") + texte


async def main():
    titre, desc = "Voyant orange récurrent", "Voyant orange revenu 3 semaines après le nettoyage du filtre."
    jeton_ok = signer("alice", "POMPE-01", titre, desc)           # approbation humaine simulée

    print("1) alice lit l'historique de POMPE-01")
    print("  ", await appeler("tok-alice", "get_equipment_history", {"equipment_id": "POMPE-01"}))
    print("2) bob lit l'historique de POMPE-01 (non autorisé)")
    print("  ", await appeler("tok-bob", "get_equipment_history", {"equipment_id": "POMPE-01"}))
    print("3) alice crée un ticket avec un faux jeton")
    print("  ", await appeler("tok-alice", "create_ticket", {"equipment_id": "POMPE-01", "title": titre,
                                                           "description": desc, "approval_token": "faux.jeton"}))
    print("4) alice crée le ticket approuvé")
    print("  ", await appeler("tok-alice", "create_ticket", {"equipment_id": "POMPE-01", "title": titre,
                                                           "description": desc, "approval_token": jeton_ok}))
    print("5) même demande répétée (idempotence : pas de doublon)")
    print("  ", await appeler("tok-alice", "create_ticket", {"equipment_id": "POMPE-01", "title": titre,
                                                           "description": desc, "approval_token": jeton_ok}))
    print("6) alice modifie le titre après approbation")
    print("  ", await appeler("tok-alice", "create_ticket", {"equipment_id": "POMPE-01", "title": "Autre titre",
                                                           "description": desc, "approval_token": jeton_ok}))
    print("7) tickets ouverts de POMPE-01")
    print("  ", await appeler("tok-alice", "get_open_tickets", {"equipment_id": "POMPE-01"}))


if __name__ == "__main__":
    asyncio.run(main())