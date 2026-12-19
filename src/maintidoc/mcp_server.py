"""Étape 2.3 : serveur MCP exposant les deux outils de MaintiDoc (streamable-http)."""
from mcp.server.fastmcp import FastMCP

from maintidoc.agent import rechercher_documents as _docs, rechercher_images as _images

mcp = FastMCP("MaintiDoc", host="127.0.0.1", port=8001)   # URL : http://127.0.0.1:8001/mcp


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