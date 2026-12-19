"""Étape 3 : extraction du texte, des tableaux et des images d'un PDF."""
from pathlib import Path

import pymupdf
from llama_index.core import Document
from llama_index.core.schema import ImageNode
from llama_index.readers.file import PyMuPDFReader

RACINE = Path(__file__).resolve().parents[2]
DATA = RACINE / "data"
SORTIE = RACINE / "extraction"

TAILLE_MIN_IMAGE = 50  # on ignore les icônes et filets (en pixels)


def extraire(pdf: Path):
    """Retourne (textes, tableaux, images) sous forme d'objets LlamaIndex."""
    pdf = Path(pdf)
    dossier = SORTIE / pdf.stem
    (dossier / "images").mkdir(parents=True, exist_ok=True)
    (dossier / "tableaux").mkdir(parents=True, exist_ok=True)

    # 1. Texte : lecteur LlamaIndex, un Document par page
    textes = []
    for num, d in enumerate(PyMuPDFReader().load(file_path=str(pdf)), start=1):
        page = int(d.metadata.get("source", num))
        textes.append(Document(
            text=d.text,
            metadata={"type": "texte", "document": pdf.name, "page": page},
        ))

    # 2. Tableaux et images : PyMuPDF
    tableaux, images = [], []
    with pymupdf.open(pdf) as doc:
        for num, page in enumerate(doc, start=1):
            for i, tab in enumerate(page.find_tables().tables, start=1):
                markdown = tab.to_markdown().strip()
                if not markdown:
                    continue
                (dossier / "tableaux" / f"page_{num:03d}_tableau_{i}.md").write_text(
                    markdown, encoding="utf-8")
                tableaux.append(Document(
                    text=markdown,
                    metadata={"type": "tableau", "document": pdf.name,
                              "page": num, "tableau": i},
                ))

            vus = set()
            for i, info in enumerate(page.get_images(full=True), start=1):
                xref = info[0]
                if xref in vus:
                    continue
                vus.add(xref)
                img = doc.extract_image(xref)
                if not img or min(img["width"], img["height"]) < TAILLE_MIN_IMAGE:
                    continue
                chemin = dossier / "images" / f"page_{num:03d}_img_{i}.{img['ext']}"
                chemin.write_bytes(img["image"])
                images.append(ImageNode(
                    image_path=str(chemin),
                    metadata={"type": "image", "document": pdf.name,
                              "page": num, "largeur": img["width"],
                              "hauteur": img["height"]},
                ))

    return textes, tableaux, images


if __name__ == "__main__":
    pdf = DATA / "attention_is_all_you_need.pdf"
    textes, tableaux, images = extraire(pdf)

    print(f"Document : {pdf.name}")
    print(f"Pages de texte : {len(textes)} | caractères : {sum(len(t.text) for t in textes)}")
    print(f"Tableaux détectés : {len(tableaux)}")
    print(f"Images extraites : {len(images)}")

    print("\n--- Début de la page 1 ---")
    print(textes[0].text[:300])
    for t in tableaux[:2]:
        print(f"\n--- Tableau (page {t.metadata['page']}) ---")
        print(t.text[:400])
    for im in images:
        m = im.metadata
        print(f"\nImage page {m['page']} : {m['largeur']}x{m['hauteur']} -> {im.image_path}")   