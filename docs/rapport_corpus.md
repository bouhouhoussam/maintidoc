# Rapport de tests du corpus

Généré par `uv run python -m maintidoc.evaluer_corpus`. Questions en français, documents en anglais,
embeddings `bge-m3`. Ce sont des résultats observés sur un petit jeu écrit à la main, pas une garantie.

## Recherche documentaire

- Bon document parmi les 5 premiers passages : **12/12**
- Bon document en première position : **12/12**
- MRR@5 : **1.00**

| Question | Rang du bon document | Premier passage |
|---|---|---|
| Qu'est-ce que la cavitation d'une pompe centrifuge et comment l'éviter ? | 1 | DOE-HDBK-1018-93_VOL1.pdf p.106 (0.665) |
| Quelles actions prévoir dans un programme de maintenance des pompes ? | 1 | pump.pdf p.37 (0.677) |
| Quand faut-il rogner ou remplacer la roue d'une pompe surdimensionnée ? | 1 | trim_replace_impellers7.pdf p.2 (0.612) |
| Comment mesurer le rendement d'un système de pompage ? | 1 | pump.pdf p.62 (0.675) |
| Quel est l'intérêt de faire fonctionner des pompes en parallèle ? | 1 | optimize_parallel_pumping.pdf p.1 (0.732) |
| Comment choisir le diamètre des tuyaux pour réduire les coûts de pompage ? | 1 | pump.pdf p.33 (0.637) |
| Comment détecter et réparer les fuites d'air comprimé ? | 1 | compressed_air_sourcebook_v3.pdf p.34 (0.694) |
| À quelle fréquence entretenir le filtre d'entrée d'air du compresseur ? | 1 | compressed_air_sourcebook_v3.pdf p.60 (0.742) |
| Comment évacuer les condensats sans perdre d'air comprimé ? | 1 | compressed_air13.pdf p.1 (0.686) |
| Comment stabiliser la pression d'un réseau d'air comprimé ? | 1 | compressed_air8.pdf p.1 (0.695) |
| Comment fonctionne un compresseur d'air alternatif à piston ? | 1 | compressed_air_sourcebook_v3.pdf p.10 (0.651) |
| Quelle maintenance préventive faire sur un système d'air comprimé ? | 1 | compressed_air_sourcebook_v3.pdf p.60 (0.741) |

Le test vérifie que le bon *document* est retrouvé, pas que la réponse rédigée est correcte.

## Droits d'accès

Les 12 questions sont posées par chaque utilisateur, y compris sur les documents interdits.

| Utilisateur | Droits | Familles obtenues | Résultat |
|---|---|---|---|
| alice | pompes, compresseurs | compresseurs, pompes | OK |
| bob | compresseurs | compresseurs | OK |
| inconnu | aucun | refusé | OK |
