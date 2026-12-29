"""Tests documentaires et tests d'accès du corpus. Écrit docs/rapport_corpus.md."""
from maintidoc.extraction import RACINE
from maintidoc.indexation_corpus import DROITS, rechercher

GP, GC = "pump.pdf", "compressed_air_sourcebook_v3.pdf"
V1, V2, MO = "DOE-HDBK-1018-93_VOL1.pdf", "DOE-HDBK-1018-93_VOL2.pdf", "mo206.pdf"
# (question en français, documents qui contiennent la réponse)
QUESTIONS = [
    ("Qu'est-ce que la cavitation d'une pompe centrifuge et comment l'éviter ?", {V1, GP, "pump_selection.pdf"}),
    ("Quelles actions prévoir dans un programme de maintenance des pompes ?", {"maintain_pumping_systemsts5.pdf", GP}),
    ("Quand faut-il rogner ou remplacer la roue d'une pompe surdimensionnée ?", {"trim_replace_impellers7.pdf", GP}),
    ("Comment mesurer le rendement d'un système de pompage ?", {"test_pumping_system__pumping_systemts4.pdf", GP}),
    ("Quel est l'intérêt de faire fonctionner des pompes en parallèle ?", {"optimize_parallel_pumping.pdf", GP, V1}),
    ("Comment choisir le diamètre des tuyaux pour réduire les coûts de pompage ?", {"reduce_pumping_costs.pdf", GP}),
    ("Comment détecter et réparer les fuites d'air comprimé ?", {"compressed_air3.pdf", GC, MO}),
    ("À quelle fréquence entretenir le filtre d'entrée d'air du compresseur ?",
     {"compressed_air14.pdf", "compressed_air6.pdf", GC, MO}),
    ("Comment évacuer les condensats sans perdre d'air comprimé ?", {"compressed_air13.pdf", GC, MO}),
    ("Comment stabiliser la pression d'un réseau d'air comprimé ?", {"compressed_air8.pdf", "compressed_air9.pdf", GC}),
    ("Comment fonctionne un compresseur d'air alternatif à piston ?", {V2, GC, MO}),
    ("Quelle maintenance préventive faire sur un système d'air comprimé ?", {"compressed_air6.pdf", GC, MO}),
]


def evaluer(k: int = 5) -> str:
    lignes, rangs = [], []
    for question, attendus in QUESTIONS:
        passages = rechercher(question, "alice", k)
        rang = next((i for i, p in enumerate(passages, 1) if p["document"] in attendus), None)
        rangs.append(rang)
        p = passages[0]
        lignes.append(f"| {question} | {rang or 'absent'} | {p['document']} p.{p['page']} ({p['score']}) |")

    acces = []
    for utilisateur, droits in DROITS.items():
        trouvees = {p["famille"] for q, _ in QUESTIONS for p in rechercher(q, utilisateur, k)}
        verdict = "OK" if trouvees <= set(droits) else "FUITE"
        acces.append(f"| {utilisateur} | {', '.join(droits)} | {', '.join(sorted(trouvees))} | {verdict} |")
    try:
        rechercher("pompe", "inconnu")
        acces.append("| inconnu | aucun | des passages | FUITE |")
    except PermissionError:
        acces.append("| inconnu | aucun | refusé | OK |")

    n = len(QUESTIONS)
    return "\n".join([
        "# Rapport de tests du corpus", "",
        "Généré par `uv run python -m maintidoc.evaluer_corpus`. Questions en français, documents en anglais,",
        "embeddings `bge-m3`. Ce sont des résultats observés sur un petit jeu écrit à la main, pas une garantie.", "",
        "## Recherche documentaire", "",
        f"- Bon document parmi les {k} premiers passages : **{sum(r is not None for r in rangs)}/{n}**",
        f"- Bon document en première position : **{rangs.count(1)}/{n}**",
        f"- MRR@{k} : **{sum(1 / r for r in rangs if r) / n:.2f}**", "",
        "| Question | Rang du bon document | Premier passage |", "|---|---|---|", *lignes, "",
        "Le test vérifie que le bon *document* est retrouvé, pas que la réponse rédigée est correcte.", "",
        "## Droits d'accès", "",
        f"Les {n} questions sont posées par chaque utilisateur, y compris sur les documents interdits.", "",
        "| Utilisateur | Droits | Familles obtenues | Résultat |", "|---|---|---|---|", *acces, ""])


if __name__ == "__main__":
    rapport = evaluer()
    (RACINE / "docs" / "rapport_corpus.md").write_text(rapport, encoding="utf-8")
    print(rapport)
