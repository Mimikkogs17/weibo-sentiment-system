import pandas as pd
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

def predict_sentiment(text, model, tokenizer):
    """
    预测单个文本的情感。

    Args:
        text (str): 输入文本。
        model: 加载的模型。
        tokenizer: 加载的分词器。

    Returns:
        str: 预测的情感标签 ('positive', 'negative', 'neutral')。
    """
    # 准备输入文本
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True, max_length=512)

    # 获取模型输出
    with torch.no_grad():
        outputs = model(**inputs)
        predictions = torch.nn.functional.softmax(outputs.logits, dim=-1)
        predicted_class_id = torch.argmax(predictions, dim=-1).item()
        # 假设模型的标签 id 映射是 1: negative, 2: neutral, 0: positive
        # 如果您的模型标签映射不同，请在此处调整
        label_map = {1: 'negative', 2: 'neutral', 0: 'positive'}

    return label_map[predicted_class_id]


def main():
    # 模型路径
    model_path = r"training_dir/checkpoint-669" # 确保此路径指向您保存的 checkpoint 文件夹

    # 加载模型和分词器
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        model = AutoModelForSequenceClassification.from_pretrained(model_path)
        print(f"成功加载模型和分词器 from {model_path}")
    except Exception as e:
        print(f"加载模型或分词器失败: {e}")
        return # 如果加载失败，则退出程序

    # 检查 CUDA 是否可用，并将模型设置为评估模式
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    model.eval()
    print(f"模型已设置为评估模式，并放置在 {device} 上")

    # 读取 CSV 文件
    csv_file_path = "PbNBfDHrvrefer_flag=1001030103_.csv"
    encodings_to_try = ['utf-8-sig', 'utf-8', 'gbk', 'gb2312']

    df = None
    for encoding in encodings_to_try:
        try:
            df = pd.read_csv(csv_file_path, encoding=encoding)
            print(f"成功使用 {encoding} 编码读取 CSV 文件: {csv_file_path}")
            break  # 如果成功读取，就跳出循环
        except UnicodeDecodeError:
            continue  # 如果失败，继续尝试下一个编码
        except FileNotFoundError:
            print(f"错误: 找不到文件 {csv_file_path}")
            exit()  # 直接退出
        except Exception as e:
            print(f"使用 {encoding} 读取 CSV 文件时发生其他错误: {e}")
            exit()  # 发生其他错误也退出

    if df is None:
        print(f"错误: 尝试了 {encodings_to_try} 编码，均无法解码 {csv_file_path}。请检查文件编码。")
        exit()  # 所有编码都失败，退出程序

    # 确保 'text' 列存在
    if '展示内容' not in df.columns:
        print("错误: CSV 文件中未找到 '展示内容' 列。")
        return

    # 对 'text' 列的每一行应用情感分析
    print("开始进行情感分析...")
    df['Sentiment'] = df['展示内容'].apply(
        lambda x: predict_sentiment(str(x), model, tokenizer) # 使用 apply 和 lambda 函数处理每一行
    )
    print("情感分析完成!")

    # 保存更新后的 DataFrame 到 CSV 文件
    output_file_path = csv_file_path # 或者您可以指定一个新的文件名，例如 "test_with_sentiment.csv"
    try:
        df.to_csv(output_file_path, index=False, encoding='utf-8') # index=False 不将行索引写入文件
        print(f"结果已保存到: {output_file_path}")
    except Exception as e:
        print(f"保存 CSV 文件时出错: {e}")


if __name__ == "__main__":
    main()