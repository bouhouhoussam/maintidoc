"""Évalue sur le jeu de test le modèle de base, l'adaptateur LoRA et le modèle fusionné."""
import os

os.environ["USE_HUB_KERNELS"] = "NO"

import torch
from commun import ADAPTATEUR, BASE, FUSIONNE, charger, evaluer
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained(BASE)


def charger_modele(nom):
    return AutoModelForCausalLM.from_pretrained(nom, dtype=torch.bfloat16, use_kernels=False).to("cuda").eval()


def predicteur(m):
    def predire(messages):
        texte = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        entree = tokenizer(texte, return_tensors="pt", add_special_tokens=False).to("cuda")
        with torch.no_grad():
            # Qwen2.5 active par défaut une pénalité de répétition : elle défavorise les mots déjà présents
            # dans la consigne (true, false, haute...) et fausse un classement. On la neutralise.
            sortie = m.generate(**entree, max_new_tokens=64, do_sample=False, repetition_penalty=1.0,
                                temperature=None, top_p=None, top_k=None, pad_token_id=tokenizer.pad_token_id)
        return tokenizer.decode(sortie[0][entree["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    return predire


if __name__ == "__main__":
    test = charger("test")
    modele = charger_modele(BASE)
    evaluer(predicteur(modele), test, "1_qwen2.5-1.5b_base")
    evaluer(predicteur(PeftModel.from_pretrained(modele, str(ADAPTATEUR)).eval()), test, "2_qwen2.5-1.5b_lora")
    del modele
    torch.cuda.empty_cache()
    evaluer(predicteur(charger_modele(str(FUSIONNE))), test, "3_qwen2.5-1.5b_fusionne")
