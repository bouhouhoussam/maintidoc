"""Étape 5b : vecteurs CLIP des images, stockés dans PGVector (table clip_images)."""
from functools import lru_cache

import open_clip
import psycopg
import torch
from PIL import Image

from maintidoc.extraction import DATA, extraire

DSN = "postgresql://maintidoc:maintidoc@127.0.0.1:5433/maintidoc"
NOM_MODELE = "ViT-B-32"
PRETRAINED = "laion2b_s34b_b79k"   # même modèle que dans le TP3 (512 dimensions)


@lru_cache(maxsize=1)
def _charger():
    model, _, preprocess = open_clip.create_model_and_transforms(
        NOM_MODELE, pretrained=PRETRAINED)
    model.eval()
    return model, preprocess, open_clip.get_tokenizer(NOM_MODELE)


def _normaliser(v):
    return (v / v.norm(dim=-1, keepdim=True))[0].tolist()


def vecteur_image(chemin: str) -> list[float]:
    model, preprocess, _ = _charger()
    x = preprocess(Image.open(chemin).convert("RGB")).unsqueeze(0)
    with torch.no_grad():
        return _normaliser(model.encode_image(x))


def vecteur_texte(texte: str) -> list[float]:
    model, _, tokenizer = _charger()
    with torch.no_grad():
        return _normaliser(model.encode_text(tokenizer([texte])))


def sql_vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def indexer_images(pdf):
    _t, _tab, images = extraire(pdf)
    with psycopg.connect(DSN) as conn:
        conn.execute("DROP TABLE IF EXISTS clip_images")
        conn.execute("""
            CREATE TABLE clip_images (
                id SERIAL PRIMARY KEY,
                document TEXT, page INT, image_path TEXT,
                embedding vector(512))""")
        for im in images:
            conn.execute(
                "INSERT INTO clip_images (document, page, image_path, embedding) "
                "VALUES (%s, %s, %s, %s::vector)",
                (im.metadata["document"], im.metadata["page"], im.image_path,
                 sql_vec(vecteur_image(im.image_path))))
    print(f"{len(images)} images indexées avec CLIP.")


def chercher_images(question: str, k: int = 3):
    """Retourne [(similarité, page, chemin)] des k images les plus proches."""
    with psycopg.connect(DSN) as conn:
        lignes = conn.execute(
            "SELECT 1 - (embedding <=> %s::vector), page, image_path "
            "FROM clip_images ORDER BY embedding <=> %s::vector LIMIT %s",
            (sql_vec(vecteur_texte(question)), sql_vec(vecteur_texte(question)), k),
        ).fetchall()
    return lignes


if __name__ == "__main__":
    indexer_images(DATA / "attention_is_all_you_need.pdf")
    for question in ["a diagram of the Transformer architecture with encoder and decoder",
                     "scaled dot-product attention with matmul, scale, mask and softmax",
                     "multi-head attention with several linear layers and concat"]:
        print(f"\nQuestion : {question}")
        for sim, page, chemin in chercher_images(question):
            print(f"  [similarité {sim:.3f}] page {page} - {chemin.split(chr(92))[-1]}")