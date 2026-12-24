# bert_sentiment_eval.py
# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

import argparse
import os
import pandas as pd
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

# 你的标签映射（与 app.py 保持一致）
ID2LABEL = {1: "negative", 2: "neutral", 0: "positive"}
LABEL2ID = {"negative": 1, "neutral": 2, "positive": 0, "neg": 1, "neu": 2, "pos": 0}


def load_model(model_path, device):
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForSequenceClassification.from_pretrained(model_path)
    model.to(device)
    model.eval()
    return tokenizer, model


def predict_one(text, tokenizer, model, device, max_length=512):
    inputs = tokenizer(
        str(text),
        return_tensors="pt",
        truncation=True,
        padding=True,
        max_length=max_length
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.no_grad():
        outputs = model(**inputs)
        probs = torch.nn.functional.softmax(outputs.logits, dim=-1)
        pred_id = torch.argmax(probs, dim=-1).item()
        conf = probs[0, pred_id].item()
    return pred_id, ID2LABEL.get(pred_id, "unknown"), conf


def normalize_label(x):
    if isinstance(x, (int, float)):
        x = int(x)
        if x in (0, 1, 2):
            return x
    s = str(x).strip().lower()
    if s in LABEL2ID:
        return LABEL2ID[s]
    if s.isdigit() and int(s) in (0, 1, 2):
        return int(s)
    return None


def calc_metrics(y_true, y_pred, labels=(0, 1, 2)):
    n = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    accuracy = correct / n if n else 0.0

    per_class = {}
    macro_p = macro_r = macro_f1 = 0.0

    for c in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == c and p == c)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != c and p == c)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == c and p != c)

        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0

        per_class[c] = {"precision": p, "recall": r, "f1": f1, "support": sum(1 for t in y_true if t == c)}
        macro_p += p
        macro_r += r
        macro_f1 += f1

    k = float(len(labels))
    macro_p /= k
    macro_r /= k
    macro_f1 /= k

    return {
        "accuracy": accuracy,
        "macro_precision": macro_p,
        "macro_recall": macro_r,
        "macro_f1": macro_f1,
        "per_class": per_class,
    }


def read_csv_auto(path):
    encodings = ["utf-8-sig", "utf-8", "gbk", "gb2312"]
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc), enc
        except UnicodeDecodeError:
            continue
    raise RuntimeError("无法解码 CSV，请检查编码。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_path", type=str, default="training_dir/checkpoint-669")
    parser.add_argument("--text", type=str, default=None, help="单句预测文本")
    parser.add_argument("--test_file", type=str, default=None, help="评估CSV路径")
    parser.add_argument("--text_col", type=str, default="展示内容", help="文本列名")
    parser.add_argument("--label_col", type=str, default="label", help="真实标签列名")
    parser.add_argument("--save_pred", type=str, default=None, help="保存预测结果CSV路径(可选)")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer, model = load_model(args.model_path, device)

    # 1) 单句模式
    if args.text:
        pred_id, pred_label, conf = predict_one(args.text, tokenizer, model, device)
        print("Text      :", args.text)
        print("Pred ID   :", pred_id)
        print("Pred Label:", pred_label)
        print("Confidence: {:.6f}".format(conf))

    # 2) 数据集评估模式
    if args.test_file:
        df, enc = read_csv_auto(args.test_file)
        print("读取文件编码:", enc)

        if args.text_col not in df.columns:
            raise ValueError("找不到文本列: {}".format(args.text_col))
        if args.label_col not in df.columns:
            raise ValueError("找不到标签列: {}".format(args.label_col))

        y_true, y_pred = [], []
        pred_labels, pred_ids, confs = [], [], []

        for _, row in df.iterrows():
            text = str(row[args.text_col])
            true_id = normalize_label(row[args.label_col])
            if true_id is None:
                continue

            pid, plabel, conf = predict_one(text, tokenizer, model, device)
            y_true.append(true_id)
            y_pred.append(pid)
            pred_ids.append(pid)
            pred_labels.append(plabel)
            confs.append(conf)

        if not y_true:
            raise RuntimeError("没有有效样本可评估，请检查 label 列（应为 0/1/2 或 pos/neg/neu）。")

        m = calc_metrics(y_true, y_pred, labels=(0, 1, 2))
        print("样本数:", len(y_true))
        print("Accuracy        : {:.4f}".format(m["accuracy"]))
        print("Macro Precision : {:.4f}".format(m["macro_precision"]))
        print("Macro Recall    : {:.4f}".format(m["macro_recall"]))
        print("Macro F1-score  : {:.4f}".format(m["macro_f1"]))

        name = {0: "positive", 1: "negative", 2: "neutral"}
        for c in (0, 1, 2):
            pc = m["per_class"][c]
            print("[{}] P={:.4f} R={:.4f} F1={:.4f} Support={}".format(
                name[c], pc["precision"], pc["recall"], pc["f1"], pc["support"]
            ))

        if args.save_pred:
            out_df = df.copy()
            # 只对有效评估行保存预测（简单处理：先全空再按顺序填）
            out_df["pred_id"] = None
            out_df["pred_label"] = None
            out_df["confidence"] = None

            valid_idx = []
            for i, row in df.iterrows():
                if normalize_label(row[args.label_col]) is not None:
                    valid_idx.append(i)

            for j, i in enumerate(valid_idx):
                out_df.at[i, "pred_id"] = pred_ids[j]
                out_df.at[i, "pred_label"] = pred_labels[j]
                out_df.at[i, "confidence"] = confs[j]

            os.makedirs(os.path.dirname(args.save_pred), exist_ok=True) if os.path.dirname(args.save_pred) else None
            out_df.to_csv(args.save_pred, index=False, encoding="utf-8")
            print("预测结果已保存:", args.save_pred)


if __name__ == "__main__":
    main()