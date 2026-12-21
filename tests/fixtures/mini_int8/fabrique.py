"""Fabrique un minuscule modèle RoBERTa aléatoire, l'exporte en ONNX, le quantifie en int8 (même recette que les
modèles publiés) et enregistre les sorties d'ONNX Runtime : sert de fichier de test au moteur int8."""
import json, sys
import numpy as np, torch
from transformers import RobertaConfig, RobertaForSequenceClassification
from onnxruntime.quantization import quantize_dynamic, QuantType
from onnxruntime.quantization.shape_inference import quant_pre_process
import onnxruntime as ort
dst = sys.argv[1]
torch.manual_seed(0)
cfg = RobertaConfig(vocab_size=40, hidden_size=32, num_hidden_layers=2, num_attention_heads=4, intermediate_size=64,
                    max_position_embeddings=70, type_vocab_size=1, pad_token_id=1, bos_token_id=5, eos_token_id=6, num_labels=7,
                    layer_norm_eps=1e-5, id2label={i: f"intention_{i}" for i in range(7)}, label2id={f"intention_{i}": i for i in range(7)})
m = RobertaForSequenceClassification(cfg).eval()
with torch.no_grad():
    for p in m.parameters():  # aucun tenseur à zéro ou à un : l'export fusionnerait les tenseurs identiques
        if p.ndim == 2: p.mul_(12.0)
        else: p.add_(torch.randn_like(p) * 0.2)
m.config.save_pretrained(dst)
ids = torch.tensor([[5, 10, 11, 12, 6]])
import os
os.makedirs(dst + "/onnx", exist_ok=True)
torch.onnx.export(m, (ids, torch.ones_like(ids)), dst + "/fp32.onnx", input_names=["input_ids", "attention_mask"], output_names=["logits"],
                  dynamic_axes={"input_ids": {0: "b", 1: "n"}, "attention_mask": {0: "b", 1: "n"}}, opset_version=17, dynamo=False)
quant_pre_process(dst + "/fp32.onnx", dst + "/pre.onnx")
quantize_dynamic(dst + "/pre.onnx", dst + "/onnx/model_int8.onnx", op_types_to_quantize=["MatMul", "Gather"], weight_type=QuantType.QInt8, per_channel=True, reduce_range=True)
os.remove(dst + "/fp32.onnx"); os.remove(dst + "/pre.onnx")
s = ort.InferenceSession(dst + "/onnx/model_int8.onnx", providers=["CPUExecutionProvider"])
rng = np.random.default_rng(0); ref = []
for n in (1, 2, 3, 5, 8, 13, 21, 40, 62):
    seq = [5] + [int(i) for i in rng.integers(7, 40, n)] + [6]
    z = s.run(None, {"input_ids": np.array([seq]), "attention_mask": np.ones((1, len(seq)), np.int64)})[0][0]
    ref.append({"ids": seq, "logits": [float(v) for v in z]})
json.dump(ref, open(dst + "/reference.json", "w"))
print(os.path.getsize(dst + "/onnx/model_int8.onnx"), "octets")
