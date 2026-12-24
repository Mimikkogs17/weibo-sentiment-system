import pandas as pd
from transformers import AutoTokenizer, AutoModelForSequenceClassification, pipeline
from sklearn.metrics import accuracy_score, precision_score, f1_score, classification_report

# =====================================
# 1) 路径配置（改成你自己的）
# =====================================
model_path = r"D:\\CODE\\duibi\\sentiment_analysis_textcnn-master\\textcnn\\runs\\1772460750\\checkpoints"   # 你的模型路径
test_file = r"test.csv"                       # 测试集CSV路径

# =====================================
# 2) 列名配置（按你的CSV修改）
# text_col: 文本列
# label_col: 标签列（0/1）
# =====================================
text_col = "text"
label_col = "label"

try:
    # 加载 tokenizer + model
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForSequenceClassification.from_pretrained(model_path)

    # 建 pipeline
    clf = pipeline(
        "text-classification",
        model=model,
        tokenizer=tokenizer,
        return_all_scores=True,
        device=-1
    )

    print("模型加载成功！")

    # 读取测试数据
    df = pd.read_csv(test_file)
    texts = df[text_col].astype(str).tolist()
    y_true = df[label_col].tolist()

    # 批量预测
    outputs = clf(texts, batch_size=32, truncation=True)

    # outputs 每条类似:
    # [{'label': 'LABEL_0', 'score': 0.97}, {'label': 'LABEL_1', 'score': 0.03}]
    y_pred = []
    for item in outputs:
        best = max(item, key=lambda x: x["score"])
        label_str = best["label"]   # e.g. LABEL_0
        pred_id = int(label_str.split("_")[-1])
        y_pred.append(pred_id)

    # 计算指标（二分类）
    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, average="binary", zero_division=0)
    f1 = f1_score(y_true, y_pred, average="binary", zero_division=0)

    print("\n===== Evaluation Metrics =====")
    print(f"Accuracy : {acc:.4f}")
    print(f"Precision: {prec:.4f}")
    print(f"F1-score : {f1:.4f}")

    print("\n===== Classification Report =====")
    print(classification_report(y_true, y_pred, digits=4, zero_division=0))

except Exception as e:
    print("加载或评估失败：", str(e))