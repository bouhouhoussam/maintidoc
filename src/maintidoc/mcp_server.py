"""Étape 2.3 / 2.4b : serveur MCP exposant les deux outils de MaintiDoc (streamable-http)."""
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from maintidoc.agent import rechercher_documents as _docs, rechercher_images as _images

# n8n tourne dans Docker et appelle http://host.docker.internal:8001/mcp :
# on autorise ce nom d'hôte en plus de localhost (sinon le serveur répond 421 Invalid Host header)
securite = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", "host.docker.internal:*"],
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://host.docker.internal:*"],
)

mcp = FastMCP("MaintiDoc", host="127.0.0.1", port=8001, transport_security=securite)


@mcp.tool()
def rechercher_documents(question: str) -> str:
    """Cherche dans le document (texte, tableaux et descriptions de figures) les passages
    qui répondent à la question. Retourne les passages avec leur type et leur page."""
    return _docs.invoke({"question": question})


@mcp.tool()
def rechercher_images(description: str) -> str:
    """Cherche dans le document les images (figures, schémas) qui correspondent à la description
    (en anglais, courte). Retourne la page et le fichier de chaque image trouvée."""
    return _images.invoke({"description": description})


def main():
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()