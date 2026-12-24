# main.py
import os
import random
import warnings
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
from transformers import BertTokenizer, BertModel
from torch.optim import AdamW
from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.metrics import accuracy_score, f1_score, classification_report
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from emotion_dict_loader import (
    load_boson_nlp_dict,
    load_degree_words,
    load_negation_words,
    calculate_text_sentiment
)

warnings.filterwarnings("ignore")

# =========================
# 1. 全局配置
# =========================
BERT_PATH = "bert-base-chinese"   # 也可改为本地目录：D:/models/bert-base-chinese
DATA_PATH = "data.csv"
DATA_ENCODING = "gbk"             # 若报错可改 "gb2312" / "utf-8"
TEXT_COL = "text"
LABEL_COL = "label"

MAX_LEN = 128
BATCH_SIZE = 16
EPOCHS = 3
LR = 2e-5
SEED = 42
GAMMAS = [0.1, 0.3, 0.5]
N_SPLITS = 5                      # 5折交叉验证，结果更可靠

OUTPUT_DIR = "outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


# =========================
# 2. 工具函数
# =========================
def set_seed(seed=42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def safe_read_csv(path, encodings=("gbk", "gb2312", "utf-8")):
    last_err = None
    for enc in encodings:
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[INFO] 成功读取数据，encoding={enc}")
            return df
        except Exception as e:
            last_err = e
    raise last_err


def leakage_report(df, text_col=TEXT_COL, label_col=LABEL_COL):
    """
    全局重复与冲突标签检测：
    1) 完全重复文本比例
    2) 同一文本映射多个标签（强泄漏/脏数据）数量
    """
    print("\n========== 数据质量与泄漏预检查 ==========")
    n = len(df)
    unique_texts = df[text_col].astype(str).nunique()
    dup_count = n - unique_texts
    dup_ratio = dup_count / n if n > 0 else 0.0

    print(f"[CHECK] 总样本数: {n}")
    print(f"[CHECK] 唯一文本数: {unique_texts}")
    print(f"[CHECK] 重复文本数: {dup_count} ({dup_ratio:.2%})")

    label_per_text = df.groupby(text_col)[label_col].nunique()
    conflict_texts = label_per_text[label_per_text > 1]
    print(f"[CHECK] 同文多标签文本数: {len(conflict_texts)}")

    if len(conflict_texts) > 0:
        print("[WARN] 存在同一文本对应多个标签，建议人工核查。示例前10条：")
        print(conflict_texts.head(10))

    print("========================================\n")


def split_overlap_report(train_df, val_df, text_col=TEXT_COL):
    train_set = set(train_df[text_col].astype(str).tolist())
    val_set = set(val_df[text_col].astype(str).tolist())
    inter = train_set & val_set
    ratio = len(inter) / len(val_set) if len(val_set) > 0 else 0.0
    return len(inter), ratio


def build_paper_table(results_df):
    """
    生成论文表格：mean±std 格式
    """
    summary = (
        results_df.groupby("model")
        .agg(
            acc_mean=("accuracy", "mean"),
            acc_std=("accuracy", "std"),
            f1_mean=("f1_macro", "mean"),
            f1_std=("f1_macro", "std"),
        )
        .reset_index()
    )

    summary["Accuracy(mean±std)"] = summary.apply(
        lambda r: f"{r['acc_mean']:.4f} ± {0.0 if pd.isna(r['acc_std']) else r['acc_std']:.4f}", axis=1
    )
    summary["Macro-F1(mean±std)"] = summary.apply(
        lambda r: f"{r['f1_mean']:.4f} ± {0.0 if pd.isna(r['f1_std']) else r['f1_std']:.4f}", axis=1
    )

    paper_table = summary[["model", "Accuracy(mean±std)", "Macro-F1(mean±std)"]]
    return paper_table


# =========================
# 3. 词典资源加载
# =========================
sentiment_dict = load_boson_nlp_dict()
degree_words = load_degree_words()
negation_words = load_negation_words()


# =========================
# 4. 数据集定义
# =========================
class EmotionDataset(Dataset):
    def __init__(self, texts, labels, tokenizer, max_len=128):
        self.texts = pd.Series(texts).reset_index(drop=True)
        self.labels = pd.Series(labels).reset_index(drop=True)
        self.tokenizer = tokenizer
        self.max_len = max_len

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, idx):
        text = str(self.texts.iloc[idx])
        label = int(self.labels.iloc[idx])

        dict_score = calculate_text_sentiment(
            text, sentiment_dict, degree_words, negation_words
        )

        enc = self.tokenizer(
            text,
            truncation=True,
            padding="max_length",
            max_length=self.max_len,
            return_tensors="pt",
        )

        return {
            "input_ids": enc["input_ids"].squeeze(0),
            "attention_mask": enc["attention_mask"].squeeze(0),
            "dict_feature": torch.tensor([dict_score], dtype=torch.float),
            "labels": torch.tensor(label, dtype=torch.long),
        }


# =========================
# 5. 模型定义
# =========================
class PureBERTClassifier(nn.Module):
    """纯BERT基线"""
    def __init__(self, n_classes, bert_path=BERT_PATH):
        super().__init__()
        self.bert = BertModel.from_pretrained(bert_path)
        hidden = self.bert.config.hidden_size
        self.dropout = nn.Dropout(0.3)
        self.classifier = nn.Linear(hidden, n_classes)

    def forward(self, input_ids, attention_mask, dict_feature=None):
        out = self.bert(input_ids=input_ids, attention_mask=attention_mask)
        h = self.dropout(out.pooler_output)
        logits = self.classifier(h)
        return logits


class BertDictFusionClassifier(nn.Module):
    """BERT + 词典特征融合"""
    def __init__(self, n_classes, gamma=0.1, bert_path=BERT_PATH):
        super().__init__()
        self.bert = BertModel.from_pretrained(bert_path)
        hidden = self.bert.config.hidden_size
        self.gamma = gamma

        self.dict_proj = nn.Sequential(
            nn.Linear(1, hidden),
            nn.Tanh()
        )
        self.dropout = nn.Dropout(0.3)
        self.classifier = nn.Linear(hidden, n_classes)

    def forward(self, input_ids, attention_mask, dict_feature):
        out = self.bert(input_ids=input_ids, attention_mask=attention_mask)
        h_bert = out.pooler_output
        h_dict = self.dict_proj(dict_feature)

        h = (1.0 - self.gamma) * h_bert + self.gamma * h_dict
        h = self.dropout(h)
        logits = self.classifier(h)
        return logits


# =========================
# 6. 训练与评估（PyTorch模型）
# =========================
def train_one_epoch(model, loader, optimizer, loss_fn):
    model.train()
    total_loss = 0.0
    for batch in loader:
        input_ids = batch["input_ids"].to(DEVICE)
        attention_mask = batch["attention_mask"].to(DEVICE)
        dict_feature = batch["dict_feature"].to(DEVICE)
        labels = batch["labels"].to(DEVICE)

        optimizer.zero_grad()
        logits = model(input_ids, attention_mask, dict_feature)
        loss = loss_fn(logits, labels)
        loss.backward()
        optimizer.step()

        total_loss += loss.item()
    return total_loss / max(1, len(loader))


@torch.no_grad()
def evaluate_torch_model(model, loader):
    model.eval()
    all_preds, all_labels = [], []
    for batch in loader:
        input_ids = batch["input_ids"].to(DEVICE)
        attention_mask = batch["attention_mask"].to(DEVICE)
        dict_feature = batch["dict_feature"].to(DEVICE)
        labels = batch["labels"].to(DEVICE)

        logits = model(input_ids, attention_mask, dict_feature)
        preds = torch.argmax(logits, dim=1)

        all_preds.extend(preds.cpu().tolist())
        all_labels.extend(labels.cpu().tolist())

    acc = accuracy_score(all_labels, all_preds)
    f1m = f1_score(all_labels, all_preds, average="macro")
    report = classification_report(all_labels, all_preds, digits=4)
    return acc, f1m, report


# =========================
# 7. 仅词典基线（sklearn）
# =========================
def build_dict_feature_array(texts):
    feats = []
    for t in texts:
        s = calculate_text_sentiment(str(t), sentiment_dict, degree_words, negation_words)
        feats.append([s])
    return np.array(feats, dtype=np.float32)


def run_dict_baseline(X_train, y_train, X_val, y_val):
    Xtr = build_dict_feature_array(X_train)
    Xva = build_dict_feature_array(X_val)

    # 仅1维特征，逻辑回归即可
    clf = Pipeline([
        ("scaler", StandardScaler()),
        ("lr", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED))
    ])
    clf.fit(Xtr, y_train)
    pred = clf.predict(Xva)

    acc = accuracy_score(y_val, pred)
    f1m = f1_score(y_val, pred, average="macro")
    report = classification_report(y_val, pred, digits=4)
    return acc, f1m, report


# =========================
# 8. 主实验：5折 + 三类模型
# =========================
def run_experiments():
    set_seed(SEED)
    print(f"[INFO] Device: {DEVICE}")

    # 读数据
    df = safe_read_csv(DATA_PATH)
    assert TEXT_COL in df.columns and LABEL_COL in df.columns, f"数据需包含列: {TEXT_COL}, {LABEL_COL}"

    df = df[[LABEL_COL, TEXT_COL]].dropna().copy()
    df[TEXT_COL] = df[TEXT_COL].astype(str)
    df[LABEL_COL] = df[LABEL_COL].astype(int)

    print(f"[INFO] 数据集大小: {len(df)}")
    print(f"[INFO] 标签分布:\n{df[LABEL_COL].value_counts()}")

    leakage_report(df, text_col=TEXT_COL, label_col=LABEL_COL)

    tokenizer = BertTokenizer.from_pretrained(BERT_PATH)
    n_classes = df[LABEL_COL].nunique()

    skf = StratifiedKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED)

    all_results = []
    fold_reports = []

    for fold_id, (tr_idx, va_idx) in enumerate(skf.split(df[TEXT_COL], df[LABEL_COL]), start=1):
        print(f"\n================ Fold {fold_id}/{N_SPLITS} ================")
        train_df = df.iloc[tr_idx].reset_index(drop=True)
        val_df = df.iloc[va_idx].reset_index(drop=True)

        overlap_cnt, overlap_ratio = split_overlap_report(train_df, val_df, text_col=TEXT_COL)
        print(f"[LeakCheck] train-val 完全重复文本: {overlap_cnt} | 占val比例: {overlap_ratio:.2%}")

        X_train, y_train = train_df[TEXT_COL], train_df[LABEL_COL]
        X_val, y_val = val_df[TEXT_COL], val_df[LABEL_COL]

        # -------- A) 仅词典基线 --------
        acc, f1m, rep = run_dict_baseline(X_train, y_train, X_val, y_val)
        print(f"[DictOnly] Acc={acc:.4f}, Macro-F1={f1m:.4f}")
        all_results.append({
            "fold": fold_id, "model": "DictOnly(LogReg)", "gamma": np.nan,
            "accuracy": acc, "f1_macro": f1m, "overlap_val_ratio": overlap_ratio
        })
        fold_reports.append({"fold": fold_id, "model": "DictOnly(LogReg)", "report": rep})

        # 数据加载器（BERT类模型公用）
        train_ds = EmotionDataset(X_train, y_train, tokenizer, MAX_LEN)
        val_ds = EmotionDataset(X_val, y_val, tokenizer, MAX_LEN)
        train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
        val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False)

        # -------- B) 纯BERT基线 --------
        pure_model = PureBERTClassifier(n_classes=n_classes, bert_path=BERT_PATH).to(DEVICE)
        optimizer = AdamW(pure_model.parameters(), lr=LR)
        loss_fn = nn.CrossEntropyLoss()

        for ep in range(EPOCHS):
            loss = train_one_epoch(pure_model, train_loader, optimizer, loss_fn)
            acc_ep, f1_ep, _ = evaluate_torch_model(pure_model, val_loader)
            print(f"[PureBERT] Epoch {ep+1}/{EPOCHS} loss={loss:.4f} acc={acc_ep:.4f} f1={f1_ep:.4f}")

        acc, f1m, rep = evaluate_torch_model(pure_model, val_loader)
        print(f"[PureBERT] Final Acc={acc:.4f}, Macro-F1={f1m:.4f}")
        all_results.append({
            "fold": fold_id, "model": "PureBERT", "gamma": 0.0,
            "accuracy": acc, "f1_macro": f1m, "overlap_val_ratio": overlap_ratio
        })
        fold_reports.append({"fold": fold_id, "model": "PureBERT", "report": rep})

        # -------- C) 融合模型（gamma消融）--------
        for g in GAMMAS:
            fusion_model = BertDictFusionClassifier(
                n_classes=n_classes, gamma=g, bert_path=BERT_PATH
            ).to(DEVICE)

            optimizer = AdamW(fusion_model.parameters(), lr=LR)
            loss_fn = nn.CrossEntropyLoss()

            for ep in range(EPOCHS):
                loss = train_one_epoch(fusion_model, train_loader, optimizer, loss_fn)
                acc_ep, f1_ep, _ = evaluate_torch_model(fusion_model, val_loader)
                print(f"[Fusion γ={g}] Epoch {ep+1}/{EPOCHS} loss={loss:.4f} acc={acc_ep:.4f} f1={f1_ep:.4f}")

            acc, f1m, rep = evaluate_torch_model(fusion_model, val_loader)
            print(f"[Fusion γ={g}] Final Acc={acc:.4f}, Macro-F1={f1m:.4f}")

            all_results.append({
                "fold": fold_id, "model": f"Fusion(gamma={g})", "gamma": g,
                "accuracy": acc, "f1_macro": f1m, "overlap_val_ratio": overlap_ratio
            })
            fold_reports.append({"fold": fold_id, "model": f"Fusion(gamma={g})", "report": rep})

    # =========================
    # 9. 结果保存与论文表格输出
    # =========================
    results_df = pd.DataFrame(all_results)
    results_path = os.path.join(OUTPUT_DIR, "all_fold_results.csv")
    results_df.to_csv(results_path, index=False, encoding="utf-8-sig")

    paper_table = build_paper_table(results_df)
    paper_path = os.path.join(OUTPUT_DIR, "paper_table_mean_std.csv")
    paper_table.to_csv(paper_path, index=False, encoding="utf-8-sig")

    # 附：保存每折分类报告
    report_txt = os.path.join(OUTPUT_DIR, "classification_reports.txt")
    with open(report_txt, "w", encoding="utf-8") as f:
        for item in fold_reports:
            f.write(f"Fold={item['fold']} | Model={item['model']}\n")
            f.write(item["report"])
            f.write("\n" + "-" * 80 + "\n")

    print("\n================ 实验完成 ================")
    print(f"[输出] 全部折结果: {results_path}")
    print(f"[输出] 论文对比表: {paper_path}")
    print(f"[输出] 分类报告文本: {report_txt}")
    print("\n[论文表格预览]")
    print(paper_table.to_string(index=False))


if __name__ == "__main__":
    run_experiments()