# -*- coding: utf-8 -*-
"""Inferenza del modello Rizzo PII con ONNX Runtime (solo CPU, senza PyTorch)."""
from __future__ import annotations

import json
import os

import numpy as np

ONNX_CANDIDATES = ("onnx/model.onnx", "model.onnx")


def find_onnx(model_dir: str | os.PathLike) -> str | None:
    for rel in ONNX_CANDIDATES:
        p = os.path.join(str(model_dir), rel)
        if os.path.isfile(p):
            return p
    return None


def _get_tag(name: str) -> tuple[str, str]:
    if name.startswith("B-"):
        return "B", name[2:]
    if name.startswith("I-"):
        return "I", name[2:]
    return "I", name


class OnnxTokenClassifier:
    def __init__(self, model_dir: str | os.PathLike, onnx_path: str | None = None, intra_op_threads: int | None = None):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_dir = str(model_dir)
        onnx_path = onnx_path or find_onnx(model_dir)
        if not onnx_path:
            raise FileNotFoundError(f"model.onnx non trovato in {model_dir}")

        with open(os.path.join(model_dir, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.id2label = {int(k): v for k, v in cfg["id2label"].items()}

        max_len = 0
        tc_path = os.path.join(model_dir, "tokenizer_config.json")
        if os.path.isfile(tc_path):
            with open(tc_path, encoding="utf-8") as f:
                max_len = int(json.load(f).get("model_max_length") or 0)

        self.tokenizer = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
        self.tokenizer.no_padding()
        if 0 < max_len < 10**9:
            self.tokenizer.enable_truncation(max_len)
        else:
            self.tokenizer.no_truncation()

        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if intra_op_threads:
            so.intra_op_num_threads = int(intra_op_threads)
        self.session = ort.InferenceSession(
            onnx_path, sess_options=so, providers=["CPUExecutionProvider"]
        )
        self.input_names = {i.name for i in self.session.get_inputs()}

    def logits(self, text: str):
        enc = self.tokenizer.encode(text)
        ids = np.asarray([enc.ids], dtype=np.int64)
        feeds = {"input_ids": ids}
        if "attention_mask" in self.input_names:
            feeds["attention_mask"] = np.asarray([enc.attention_mask], dtype=np.int64)
        out = self.session.run(["logits"], feeds)[0][0]
        return out.astype(np.float32, copy=False), enc

    def _predict_one(self, text: str) -> list[dict]:
        logits, enc = self.logits(text)
        maxes = np.max(logits, axis=-1, keepdims=True)
        shifted = np.exp(logits - maxes)
        scores = shifted / shifted.sum(axis=-1, keepdims=True)

        tokens = []
        for idx, (special, (s, e)) in enumerate(zip(enc.special_tokens_mask, enc.offsets)):
            if special:
                continue
            k = int(scores[idx].argmax())
            tokens.append((self.id2label[k], float(scores[idx][k]), s, e))

        groups, cur = [], []
        for tok in tokens:
            if cur:
                bi, tag = _get_tag(tok[0])
                _, last_tag = _get_tag(cur[-1][0])
                if tag == last_tag and bi != "B":
                    cur.append(tok)
                    continue
                groups.append(cur)
            cur = [tok]
        if cur:
            groups.append(cur)

        ents = []
        for g in groups:
            label = g[0][0].split("-", 1)[-1]
            if label == "O":
                continue
            start, end = g[0][2], g[-1][3]
            ents.append({
                "entity_group": label,
                "score": float(np.nanmean([t[1] for t in g])),
                "word": text[start:end],
                "start": start,
                "end": end,
            })
        return ents

    def __call__(self, inputs):
        if isinstance(inputs, str):
            return self._predict_one(inputs)
        return [self._predict_one(t) for t in inputs]
