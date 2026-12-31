"""Convertit le modèle fusionné en GGUF (8 bits) et l'enregistre dans Ollama sous le nom maintidoc-tri.

Lancer avec : uv run --with gguf python finetuning/exporter_ollama.py
"""
import json
import subprocess

import gguf
import torch
from commun import FUSIONNE, ICI, SYSTEME
from safetensors import safe_open

SORTIE = ICI / "modele_fusionne" / "maintidoc-tri-q8.gguf"

cfg = json.loads((FUSIONNE / "config.json").read_text(encoding="utf-8"))
tok = json.loads((FUSIONNE / "tokenizer.json").read_text(encoding="utf-8"))
assert cfg["architectures"] == ["Qwen2ForCausalLM"], "convertisseur prévu pour Qwen2 seulement"

w = gguf.GGUFWriter(str(SORTIE), "qwen2")
w.add_name("maintidoc-tri")
w.add_block_count(cfg["num_hidden_layers"])
w.add_context_length(cfg["max_position_embeddings"])
w.add_embedding_length(cfg["hidden_size"])
w.add_feed_forward_length(cfg["intermediate_size"])
w.add_head_count(cfg["num_attention_heads"])
w.add_head_count_kv(cfg["num_key_value_heads"])
w.add_layer_norm_rms_eps(cfg["rms_norm_eps"])
w.add_rope_freq_base(cfg.get("rope_theta") or cfg["rope_parameters"]["rope_theta"])
w.add_file_type(gguf.LlamaFileType.MOSTLY_Q8_0)

# tokenizer BPE : le vocabulaire est complété jusqu'à la taille de la matrice d'embeddings
taille = cfg["vocab_size"]
tokens = [f"[PAD{i}]" for i in range(taille)]
types = [gguf.TokenType.UNUSED] * taille
for texte, i in tok["model"]["vocab"].items():
    tokens[i], types[i] = texte, gguf.TokenType.NORMAL
for a in tok["added_tokens"]:
    tokens[a["id"]] = a["content"]
    types[a["id"]] = gguf.TokenType.CONTROL if a["special"] else gguf.TokenType.USER_DEFINED
fusions = [m if isinstance(m, str) else " ".join(m) for m in tok["model"]["merges"]]
w.add_tokenizer_model("gpt2")
w.add_tokenizer_pre("qwen2")
w.add_token_list(tokens)
w.add_token_types(types)
w.add_token_merges(fusions)
w.add_eos_token_id(tokens.index("<|im_end|>"))
w.add_pad_token_id(tokens.index("<|endoftext|>"))
w.add_add_bos_token(False)

noms = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN2, cfg["num_hidden_layers"])
n = 0
for fichier in sorted(FUSIONNE.glob("*.safetensors")):
    with safe_open(str(fichier), framework="pt") as f:
        for nom in f.keys():
            if nom == "lm_head.weight" and cfg.get("tie_word_embeddings"):
                continue                                    # identique aux embeddings
            cible = noms.get_name(nom, try_suffixes=(".weight", ".bias"))
            assert cible, f"tenseur inconnu : {nom}"
            t = f.get_tensor(nom).to(torch.float32).numpy()
            if t.ndim == 2:
                q8 = gguf.GGMLQuantizationType.Q8_0
                w.add_tensor(cible, gguf.quants.quantize(t, q8), raw_dtype=q8)
            else:
                w.add_tensor(cible, t)
            n += 1
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_tensors_to_file()
w.close()
print(f"{n} tenseurs, {SORTIE.stat().st_size / 1e9:.2f} Go")
modelfile = FUSIONNE / "Modelfile"
modelfile.write_text(f'''FROM ./{SORTIE.name}
TEMPLATE """{{{{ range .Messages }}}}<|im_start|>{{{{ .Role }}}}
{{{{ .Content }}}}<|im_end|>
{{{{ end }}}}<|im_start|>assistant
"""
SYSTEM """{SYSTEME}"""
PARAMETER stop "<|im_end|>"
PARAMETER temperature 0
PARAMETER repeat_penalty 1.0
''', encoding="utf-8")
subprocess.run(["ollama", "create", "maintidoc-tri", "-f", str(modelfile)], check=True)
