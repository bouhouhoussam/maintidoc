"""Tableau et graphique comparatifs à partir de resultats/*.json (sans relancer les modèles)."""
import json
import re

import matplotlib
from commun import CLES, RESULTATS

matplotlib.use("Agg")
import matplotlib.pyplot as plt

NOMS = {"1_qwen2.5-1.5b_base": "Qwen2.5-1.5B de base", "2_qwen2.5-1.5b_lora": "Qwen2.5-1.5B + LoRA",
        "3_qwen2.5-1.5b_fusionne": "Qwen2.5-1.5B fusionné", "4_qwen3-4b_schema": "qwen3:4b, schéma imposé",
        "5_ollama_q8": "LoRA dans Ollama (8 bits)"}


def extraire(sortie: str) -> dict:
    """Lecture tolérante : prend l'objet JSON même entouré de texte ou de balises Markdown."""
    m = re.search(r"\{.*\}", sortie, re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


lignes, exacts = [], []
for fichier, nom in NOMS.items():
    r = json.loads((RESULTATS / f"{fichier}.json").read_text(encoding="utf-8"))
    paires = [(extraire(d["sortie"]), d["attendu"]) for d in r["details"]]
    n = len(paires)
    par_champ = [100 * sum(o.get(k) == a[k] for o, a in paires) / n for k in CLES]
    exact = 100 * sum(all(o.get(k) == a[k] for k in CLES) for o, a in paires) / n
    hautes = [o for o, a in paires if a["priorite"] == "haute"]
    ratees = sum(o.get("priorite") != "haute" for o in hautes)
    exacts.append(exact)
    lignes.append(f"| {nom} | {r['metriques']['json_valide']:.0f} % | " + " | ".join(f"{v:.1f} %" for v in par_champ)
                  + f" | **{exact:.1f} %** | {ratees}/{len(hautes)} |")

print("| Modèle | JSON valide tel quel | Catégorie | Priorité | Bloquant | Tout juste | Urgences sous-estimées |")
print("|---|---|---|---|---|---|---|")
print("\n".join(lignes))

plt.figure(figsize=(9.5, 4))
barres = plt.bar(list(NOMS.values()), exacts, color=["#9aa5b1", "#2f6fab", "#2f6fab", "#d08c3f", "#2f6fab"])
plt.bar_label(barres, fmt="%.1f %%")
plt.ylabel("Réponses entièrement justes (%)")
plt.title(f"Classement de {n} signalements de test")
plt.ylim(0, 100)
plt.xticks(fontsize=8)
plt.tight_layout()
plt.savefig(RESULTATS / "comparaison.png", dpi=130)
