"""Fabrique un minuscule modèle RoBERTa aléatoire, l'enregistre comme les modèles publiés sans compression (float32, au
format safetensors) avec un petit tokenizer, et note les sorties de PyTorch : sert de fichier de test au moteur float32."""
import json, sys
import numpy as np, torch
from tokenizers import Tokenizer, models, pre_tokenizers, processors
from transformers import RobertaConfig, RobertaForSequenceClassification
dst = sys.argv[1]
torch.manual_seed(0)
cfg = RobertaConfig(vocab_size=40, hidden_size=32, num_hidden_layers=2, num_attention_heads=4, intermediate_size=64,
                    max_position_embeddings=70, type_vocab_size=1, pad_token_id=1, bos_token_id=5, eos_token_id=6, num_labels=7,
                    layer_norm_eps=1e-5, id2label={i: f"intention_{i}" for i in range(7)}, label2id={f"intention_{i}": i for i in range(7)})
m = RobertaForSequenceClassification(cfg).eval()
with torch.no_grad():
    for p in m.parameters():
        if p.ndim == 2: p.mul_(12.0)
        else: p.add_(torch.randn_like(p) * 0.2)
m.save_pretrained(dst)
# Un mot par jeton, et la troncature à 48 jetons que porte le dépôt des vrais modèles.
words = "allume éteins la le lampe volet du salon de cuisine et aussi ouvre ferme".split()
vocab = {"<s>": 5, "</s>": 6, "<unk>": 3, **{word: 7 + i for i, word in enumerate(words)}}
t = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
t.pre_tokenizer = pre_tokenizers.Whitespace()
t.post_processor = processors.TemplateProcessing(single="<s> $A </s>", special_tokens=[("<s>", 5), ("</s>", 6)])
t.enable_truncation(48)
t.save(dst + "/tokenizer.json")
rng = np.random.default_rng(0); ref = []
for n in (1, 2, 3, 5, 8, 13, 21, 40, 62):
    seq = [5] + [int(i) for i in rng.integers(7, 40, n)] + [6]
    with torch.no_grad():
        z = m(torch.tensor([seq])).logits[0]
    ref.append({"ids": seq, "logits": [float(v) for v in z]})
json.dump(ref, open(dst + "/reference.json", "w"))
