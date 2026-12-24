import numpy as np
import re
import word2vec

# Compatibility for legacy word2vec package with newer numpy
if not hasattr(np, "float"):
    np.float = float


class w2v_wrapper:
    def __init__(self, file_path):
        self.model = word2vec.load(file_path)
        if "unknown" not in self.model.vocab_hash:
            unknown_vec = np.random.uniform(-0.1, 0.1, size=128)
            self.model.vocab_hash["unknown"] = len(self.model.vocab)
            self.model.vectors = np.row_stack((self.model.vectors, unknown_vec))


def clean_str(string):
    string = re.sub(r"[^A-Za-z0-9(),!?\'\`]", " ", string)
    string = re.sub(r"\'s", " \'s", string)
    string = re.sub(r"\'ve", " \'ve", string)
    string = re.sub(r"n\'t", " n\'t", string)
    string = re.sub(r"\'re", " \'re", string)
    string = re.sub(r"\'d", " \'d", string)
    string = re.sub(r"\'ll", " \'ll", string)
    string = re.sub(r",", " , ", string)
    string = re.sub(r"!", " ! ", string)
    string = re.sub(r"$", " \( ", string)
    string = re.sub(r"$", " \) ", string)
    string = re.sub(r"\?", " \? ", string)
    string = re.sub(r"\s{2,}", " ", string)
    return string.strip().lower()


def load_data_and_labels(filepath, max_size=-1, num_classes=3):
    train_datas = []
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        train_datas = f.readlines()

    if max_size > 0:
        train_datas = train_datas[:max_size]

    x_datas = []
    labels = []

    for line in train_datas:
        parts = line.strip().split("\t", 1)
        if len(parts) < 2:
            continue

        text = parts[1].strip()
        if not text:
            continue

        try:
            label = int(parts[0].strip())
        except ValueError:
            continue

        if label < 0 or label >= num_classes:
            continue

        x_datas.append(text)
        labels.append(label)

    one_hot = np.eye(num_classes, dtype=np.int32)[labels]
    print("data size =", len(x_datas))
    return [x_datas, one_hot]


def batch_iter(data, batch_size, num_epochs, shuffle=True):
    data = np.array(data, dtype=object)
    data_size = len(data)
    num_batches_per_epoch = int((data_size - 1) / batch_size) + 1

    for _ in range(num_epochs):
        if shuffle:
            shuffle_indices = np.random.permutation(np.arange(data_size))
            shuffled_data = data[shuffle_indices]
        else:
            shuffled_data = data

        for batch_num in range(num_batches_per_epoch):
            start_index = batch_num * batch_size
            end_index = min((batch_num + 1) * batch_size, data_size)
            yield shuffled_data[start_index:end_index]


def get_text_idx(text, vocab, max_document_length):
    text_array = np.zeros([len(text), max_document_length], dtype=np.int32)
    unk = vocab.get("unknown", 0)

    for i, x in enumerate(text):
        words = x.split(" ")
        for j, w in enumerate(words[:max_document_length]):
            text_array[i, j] = vocab[w] if w in vocab else unk

    return text_array