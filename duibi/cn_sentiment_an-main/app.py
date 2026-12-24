# app.py
import os
import logging
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import Flask, request, jsonify, render_template_string

import pandas as pd
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

# --- 配置 ---
UPLOAD_FOLDER = './uploads'
ALLOWED_EXTENSIONS = {'csv'}
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 限制上传文件大小为 16MB

MODEL_PATH = r"training_dir/checkpoint-669"

# --- 日志配置 ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Flask App 初始化 ---
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# --- 全局模型和分词器加载 (启动时加载一次) ---
tokenizer = None
model = None
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_model_and_tokenizer():
    global tokenizer, model
    logger.info(f"正在从 {MODEL_PATH} 加载模型和分词器...")
    try:
        tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
        model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)
        model.to(device)
        model.eval()
        logger.info(f"模型和分词器已成功加载到 {device} 并设置为评估模式。")
    except Exception as e:
        logger.error(f"加载模型或分词器失败: {e}")
        raise RuntimeError(f"模型加载失败: {e}")


# --- 工具函数 ---
def allowed_file(filename):
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def predict_sentiment(text, model, tokenizer):
    """
    预测单个文本的情感。
    """
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True, max_length=512)
    inputs = {k: v.to(device) for k, v in inputs.items()}  # 确保输入也在正确设备上

    with torch.no_grad():
        outputs = model(**inputs)
        predictions = torch.nn.functional.softmax(outputs.logits, dim=-1)
        predicted_class_id = torch.argmax(predictions, dim=-1).item()

    label_map = {1: 'negative', 2: 'neutral', 0: 'positive'}
    return label_map.get(predicted_class_id, 'unknown')  # 添加未知标签处理


# --- API 路由 ---

@app.route('/')
def upload_form():
    """渲染上传表单页面"""
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>CSV 情感分析</title>
    </head>
    <body>
        <h2>上传 CSV 文件进行情感分析</h2>
        <p><strong>注意:</strong> CSV 文件必须包含名为 <code>'展示内容'</code> 的列。</p>
        <form method="post" action="/analyze_sentiment" enctype="multipart/form-data">
            <input type="file" name="file" accept=".csv" required>
            <input type="submit" value="提交分析">
        </form>
    </body>
    </html>
    """
    return render_template_string(html_content)


@app.route('/analyze_sentiment', methods=['POST'])
def analyze_sentiment_api():
    """
    接收上传的 CSV 文件，进行情感分析，并返回结果。
    """
    if 'file' not in request.files:
        return jsonify({"error": "没有文件被上传"}), 400

    file = request.files['file']

    if file.filename == '':
        return jsonify({"error": "没有选择文件"}), 400

    if not file or not allowed_file(file.filename):
        return jsonify({"error": f"无效的文件类型。仅支持: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    try:
        # 1. 保存上传的文件
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        original_name, ext = os.path.splitext(filename)
        temp_filename = f"{original_name}_{timestamp}{ext}"

        filepath = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        file.save(filepath)
        logger.info(f"文件已保存至: {filepath}")

        # 2. 读取 CSV 文件 - 尝试多种编码
        encodings_to_try = ['utf-8-sig', 'utf-8', 'gbk', 'gb2312']
        df = None
        encoding_used = None
        for encoding in encodings_to_try:
            try:
                df = pd.read_csv(filepath, encoding=encoding)
                encoding_used = encoding
                logger.info(f"成功使用 {encoding} 编码读取文件。")
                break
            except UnicodeDecodeError:
                logger.debug(f"尝试编码 {encoding} 失败，继续下一个。")
                continue

        if df is None:
            os.remove(filepath)  # 清理失败的文件
            return jsonify({"error": f"尝试了所有编码 ({encodings_to_try}) 均无法解码该文件。请检查文件编码。"}), 500

        # 3. 检查列名
        if '展示内容' not in df.columns:
            os.remove(filepath)  # 清理失败的文件
            return jsonify({"error": "CSV 文件中未找到 '展示内容' 列。"}), 400

        # 4. 加载模型 (如果尚未加载)
        if tokenizer is None or model is None:
            try:
                load_model_and_tokenizer()
            except RuntimeError as e:
                os.remove(filepath)  # 清理失败的文件
                return jsonify({"error": str(e)}), 500

        # 5. 进行情感分析
        logger.info("开始进行情感分析...")
        df['Sentiment'] = df['展示内容'].apply(
            lambda x: predict_sentiment(str(x), model, tokenizer)
        )
        logger.info("情感分析完成!")

        # 6. 生成输出文件名
        output_filename = f"analyzed_{temp_filename}"
        output_filepath = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)

        # 7. 保存带标签的 CSV，统一使用 UTF-8 编码
        df.to_csv(output_filepath, index=False, encoding='utf-8')
        logger.info(f"结果已使用 UTF-8 编码保存至: {output_filepath}")

        # 8. 可选：清理原始上传文件
        # os.remove(filepath)

        # 9. 返回成功信息
        return jsonify({
            "status": "success",
            "message": "情感分析完成！",
            "output_file": output_filename,
            "encoding_used_for_reading": encoding_used,  # 返回用于读取的编码，便于调试
            "encoding_used_for_writing": "utf-8"  # 明确告知保存的编码
        }), 200

    except Exception as e:
        logger.error(f"分析过程中发生错误: {e}")
        return jsonify({"error": f"分析过程出错: {str(e)}"}), 500


if __name__ == '__main__':
    # 在应用启动时加载模型和分词器
    try:
        load_model_and_tokenizer()
    except RuntimeError as e:
        logger.critical(f"应用启动失败，因为模型加载失败: {e}")
        exit(1)  # 如果模型加载失败，直接退出应用

    # 启动 Flask 应用
    # host='0.0.0.0' 使服务可以从外部访问
    # debug=True 在开发时很有用，但生产环境应设为 False
    app.run(host='0.0.0.0', port=5000, debug=True)