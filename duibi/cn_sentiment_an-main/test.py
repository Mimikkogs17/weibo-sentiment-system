from transformers import AutoTokenizer, AutoModelForSequenceClassification, pipeline

# =====================================
# 替换成你实际的 checkpoint 路径
# 通常是 training_dir/checkpoint-最后那个数字 或者 training_dir （如果没多个checkpoint）
# =====================================
model_path = r"training_dir/checkpoint-669"  # ← 这里改成你的真实路径，例如 checkpoint-最后那个数字

try:
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForSequenceClassification.from_pretrained(model_path)

    # 创建 pipeline（最方便做单条/批量预测）
    sentiment_pipeline = pipeline(
        "text-classification",
        model=model,
        tokenizer=tokenizer,
        return_all_scores=True,  # 返回所有类别的概率，而不是只返回最高的一个
        device=-1  # 用 GPU 如果有
    )

    print("模型加载成功！")

    # 测试几条文本
    test_texts = [
        "这部电影太好看了，特效炸裂！",
        "我在网上被骗了，损失了一大笔钱，真是倒了大霉",
        "剧情太烂了，浪费时间",
        "剧情感觉一般，没什么好看的",
    ]

    for text in test_texts:
        result = sentiment_pipeline(text)
        print(f"文本: {text}")
        print(result)
        print("-" * 50)

except Exception as e:
    print("加载失败：", str(e))