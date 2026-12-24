# emotion_dict_loader.py
import re

def load_boson_nlp_dict(path='data/BosonNLP_sentiment_score.txt'):
    sentiment_dict = {}
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) == 2:
                word = parts[0]
                try:
                    score = float(parts[1])
                    sentiment_dict[word] = score
                except ValueError:
                    continue
    return sentiment_dict

def load_degree_words(path='data/程度副词.txt'):
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    words = [w.strip() for w in content.split() if w.strip()]
    return set(words)

def load_negation_words(path='data/否定词.txt'):
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    words = [w.strip() for w in content.split() if w.strip()]
    return set(words)

def calculate_text_sentiment(text, sentiment_dict, degree_words, negation_words):
    """
    返回单条文本的词典情感分数（标量）
    """
    if not isinstance(text, str):
        text = str(text)

    # 简单分词：中文单字 + 英文数字串
    tokens = re.findall(r'[\u4e00-\u9fff]|[a-zA-Z0-9]+', text)

    total_score = 0.0
    word_count = 0

    for i, token in enumerate(tokens):
        if token not in sentiment_dict:
            continue

        base_score = sentiment_dict[token]
        multiplier = 1.0

        # 向前最多看3个 token
        for j in range(max(0, i - 3), i):
            prev_token = tokens[j]
            if prev_token in negation_words:
                multiplier *= -1.0
            if prev_token in degree_words:
                if prev_token in {"非常", "极其", "特别", "十分", "超级"}:
                    multiplier *= 2.0
                else:
                    multiplier *= 1.2

        total_score += base_score * multiplier
        word_count += 1

    return 0.0 if word_count == 0 else total_score / word_count