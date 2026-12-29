"""Données, prompt et métriques communs au fine-tuning (démarche du TP 6 appliquée à MaintiDoc)."""
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
BASE = "Qwen/Qwen2.5-1.5B-Instruct"
ADAPTATEUR, FUSIONNE, RESULTATS = ICI / "adaptateur", ICI / "modele_fusionne", ICI / "resultats"

CATEGORIES = {"F": "fuite", "V": "vibration_bruit", "S": "surchauffe", "P": "pression_debit",
              "E": "electrique", "L": "lubrification", "T": "filtration", "A": "autre"}
PRIORITES = {"h": "haute", "m": "moyenne", "b": "basse"}
CLES = ["categorie", "priorite", "bloquant"]

SYSTEME = (
    "Tu es un assistant de maintenance pour des pompes et des compresseurs. Classe le signalement du "
    "technicien et réponds uniquement avec un objet JSON valide, sans texte autour. Champs : "
    f"categorie ({', '.join(CATEGORIES.values())}), "
    "priorite (haute : danger, arrêt ou casse proche ; moyenne : fonctionnement dégradé ; "
    "basse : sans effet ou planifiable), "
    "bloquant (true si l'équipement est arrêté ou inutilisable, sinon false).")


def charger(partie: str) -> list[dict]:
    """Lit une partie (train, val ou test) au format messages du TP 6."""
    exemples, courant = [], None
    for ligne in (ICI / "data" / "exemples.txt").read_text(encoding="utf-8").splitlines():
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("["):
            courant = ligne.strip("[]")
        elif courant == partie:
            texte, c, p, b = ligne.split("|")
            attendu = {"categorie": CATEGORIES[c], "priorite": PRIORITES[p], "bloquant": b == "1"}
            exemples.append({"messages": [
                {"role": "system", "content": SYSTEME}, {"role": "user", "content": texte},
                {"role": "assistant", "content": json.dumps(attendu, ensure_ascii=False)}]})
    return exemples


def evaluer(predire, exemples, nom: str) -> dict:
    """Compare les sorties aux réponses attendues. Le JSON doit être valide sans nettoyage."""
    compte = dict.fromkeys(["json_valide", *CLES, "exact"], 0)
    details = []
    for ex in exemples:
        systeme, utilisateur, reponse = ex["messages"]
        attendu, brut = json.loads(reponse["content"]), predire([systeme, utilisateur])
        try:
            obtenu = json.loads(brut)
            valide = isinstance(obtenu, dict)
        except json.JSONDecodeError:
            obtenu, valide = {}, False
        bons = {k: valide and obtenu.get(k) == attendu[k] for k in CLES}
        compte["json_valide"] += valide
        for k in CLES:
            compte[k] += bons[k]
        compte["exact"] += all(bons.values())
        details.append({"texte": utilisateur["content"], "attendu": attendu, "sortie": brut,
                        "exact": all(bons.values())})
    metriques = {k: round(100 * v / len(exemples), 1) for k, v in compte.items()}
    print(f"{nom:34s}", metriques, flush=True)
    RESULTATS.mkdir(exist_ok=True)
    (RESULTATS / f"{nom}.json").write_text(json.dumps(
        {"modele": nom, "exemples": len(exemples), "metriques": metriques, "details": details},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return metriques
