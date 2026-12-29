"""Fine-tuning LoRA : modèle de base évalué, entraînement, adaptateur évalué, puis fusion évaluée."""
import math
import os

os.environ["USE_HUB_KERNELS"] = "NO"        # les kernels du Hub exigent triton, absent sous Windows

import matplotlib
import torch
from commun import ADAPTATEUR, BASE, FUSIONNE, ICI, RESULTATS, charger, evaluer
from datasets import Dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import SFTConfig, SFTTrainer

matplotlib.use("Agg")
import matplotlib.pyplot as plt

if not torch.cuda.is_available():
    raise SystemExit("Un GPU NVIDIA et une version CUDA de PyTorch sont nécessaires.")

tokenizer = AutoTokenizer.from_pretrained(BASE)
modele = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, use_kernels=False).to("cuda")


def predicteur(m):
    def predire(messages):
        texte = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        entree = tokenizer(texte, return_tensors="pt", add_special_tokens=False).to("cuda")
        with torch.no_grad():
            sortie = m.generate(**entree, max_new_tokens=64, do_sample=False, temperature=None,
                                top_p=None, top_k=None, pad_token_id=tokenizer.pad_token_id)
        return tokenizer.decode(sortie[0][entree["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    return predire


# prompt / completion : la loss n'est calculée que sur la réponse JSON
def jeu(partie):
    return Dataset.from_list([{"prompt": e["messages"][:2], "completion": e["messages"][2:]}
                              for e in charger(partie)])


test = charger("test")
evaluer(predicteur(modele.eval()), test, "1_qwen2.5-1.5b_base")

trainer = SFTTrainer(
    model=modele, processing_class=tokenizer, train_dataset=jeu("train"), eval_dataset=jeu("val"),
    peft_config=LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear",
                           task_type="CAUSAL_LM"),
    args=SFTConfig(
        output_dir=str(ICI / "checkpoints"), num_train_epochs=5, per_device_train_batch_size=2,
        per_device_eval_batch_size=2, gradient_accumulation_steps=4, learning_rate=2e-4,
        lr_scheduler_type="cosine", warmup_steps=0.1, logging_steps=1, eval_strategy="epoch",
        save_strategy="epoch", save_total_limit=1, load_best_model_at_end=True,
        metric_for_best_model="eval_loss", greater_is_better=False, bf16=True, max_length=512,
        seed=42, report_to="none", disable_tqdm=True))
trainer.model.print_trainable_parameters()
trainer.train()

hist = trainer.state.log_history
plt.figure(figsize=(8, 4.5))
plt.plot([h["step"] for h in hist if "loss" in h], [h["loss"] for h in hist if "loss" in h], label="Entraînement")
plt.plot([h["step"] for h in hist if "eval_loss" in h], [h["eval_loss"] for h in hist if "eval_loss" in h],
         "s-", color="tab:red", label="Validation")
plt.xlabel("Pas")
plt.ylabel("Loss")
plt.title("Fine-tuning LoRA : signalements de maintenance")
plt.grid(alpha=0.3)
plt.legend()
plt.tight_layout()
RESULTATS.mkdir(exist_ok=True)
plt.savefig(RESULTATS / "courbes_loss.png", dpi=130)

meilleure = trainer.evaluate()["eval_loss"]
print(f"eval_loss {meilleure:.4f} | perplexité {math.exp(meilleure):.3f}")
trainer.save_model(str(ADAPTATEUR))
tokenizer.save_pretrained(str(ADAPTATEUR))
evaluer(predicteur(trainer.model.eval()), test, "2_qwen2.5-1.5b_lora")

# fusion : l'adaptateur est ajouté aux poids, le modèle se charge ensuite sans PEFT
trainer.model.merge_and_unload().save_pretrained(str(FUSIONNE))
tokenizer.save_pretrained(str(FUSIONNE))
del trainer, modele
torch.cuda.empty_cache()
fusionne = AutoModelForCausalLM.from_pretrained(str(FUSIONNE), dtype=torch.bfloat16, use_kernels=False).to("cuda")
evaluer(predicteur(fusionne.eval()), test, "3_qwen2.5-1.5b_fusionne")
