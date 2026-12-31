# Fine-tuning LoRA pour MaintiDoc (démarche du TP 6)

`Qwen/Qwen2.5-1.5B-Instruct` apprend à classer le signalement d'un technicien :

```json
{"categorie": "fuite", "priorite": "haute", "bloquant": true}
```

## Résultats sur 40 signalements de test

| Modèle | JSON valide tel quel | Catégorie | Priorité | Bloquant | Tout juste | Urgences sous-estimées |
|---|---|---|---|---|---|---|
| Qwen2.5-1.5B de base | 0 % | 57.5 % | 52.5 % | 42.5 % | **22.5 %** | 2/16 |
| Qwen2.5-1.5B + LoRA | 100 % | 77.5 % | 77.5 % | 87.5 % | **50.0 %** | 5/16 |
| Qwen2.5-1.5B fusionné | 100 % | 77.5 % | 77.5 % | 90.0 % | **52.5 %** | 5/16 |
| qwen3:4b, schéma imposé | 100 % | 72.5 % | 65.0 % | 87.5 % | **40.0 %** | 8/16 |
| LoRA dans Ollama (8 bits) | 100 % | 77.5 % | 77.5 % | 87.5 % | **50.0 %** | 5/16 |

![Comparaison](resultats/comparaison.png)
![Courbes de loss](resultats/courbes_loss.png)

- Le modèle de base entoure son JSON de balises Markdown : 0 % est lisible tel quel par un programme.
  Pour une comparaison juste, les autres colonnes extraient d'abord l'objet JSON.
- Adaptateur, modèle fusionné et version Ollama : un seul exemple d'écart au plus, dû aux arrondis.
- **Correction** : une première mesure donnait 17,5 % avant et 57,5 % après. Elle appliquait sans le dire
  la pénalité de répétition par défaut de Qwen2.5 (`repetition_penalty = 1.1`), qui modifie les réponses.
  Les chiffres ci-dessus sont mesurés sans elle.
- « Urgences sous-estimées » : signalements de priorité haute classés plus bas.

## Méthode

| Élément | Valeur |
|---|---|
| Données | 120 entraînement, 24 validation, 40 test, sans doublon exact |
| LoRA | r = 16, alpha = 32, dropout = 0,05, toutes les couches linéaires (1,18 % des paramètres) |
| Entraînement | 5 époques, lot 2 x 4, learning rate 2e-4, cosine, bf16, meilleur point de validation gardé |
| Durée | 142 s sur une RTX 3060 Laptop (6 Go) |
| Validation | eval_loss 0,044 |

## Limites

- Les signalements sont **synthétiques**, rédigés avec l'aide d'une IA. Ils sont à relire par un humain
  et ne remplacent pas de vrais comptes rendus d'atelier.
- Avec 40 exemples de test, un seul cas vaut 2,5 points.
- 5 urgences sur 16 sont sous-estimées : la priorité est une **proposition à valider par un humain**.

## Lancer

Il faut un GPU NVIDIA et un environnement avec PyTorch CUDA, `transformers`, `peft`, `trl`, `datasets`
et `matplotlib` (celui du [TP 6](https://github.com/bouhouhoussam/tp6-finetuning)).

```powershell
python finetuning/entrainer.py                 # entraînement, adaptateur, fusion
python finetuning/evaluer.py                   # mesure : base, adaptateur, modèle fusionné
uv run --with gguf python finetuning/exporter_ollama.py   # crée le modèle Ollama maintidoc-tri
uv run python finetuning/evaluer_ollama.py     # vérifie la version Ollama
uv run python finetuning/evaluer_qwen3.py      # comparaison avec qwen3:4b (Ollama)
python finetuning/rapport.py                   # tableau et graphique
```

`adaptateur/` et `modele_fusionne/` (2,9 Go) ne sont pas dans git : ils sont recréés par le script.
