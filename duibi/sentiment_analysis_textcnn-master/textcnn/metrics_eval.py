#! /usr/bin/env python
# coding=utf-8

import argparse
import numpy as np
import tensorflow.compat.v1 as tf
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, classification_report, confusion_matrix

import data_input_helper as data_helpers

tf.compat.v1.disable_v2_behavior()

# Compatibility for legacy word2vec package
if not hasattr(np, "float"):
    np.float = float


def infer_num_classes(data_file):
    labels = set()
    with open(data_file, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.strip().split("\t", 1)
            if len(parts) < 2:
                continue
            try:
                labels.add(int(parts[0].strip()))
            except ValueError:
                continue
    if not labels:
        raise ValueError("No valid labels found in {}".format(data_file))
    return max(labels) + 1


def load_data(data_file, w2v_model, seq_len, num_classes):
    x_text, y = data_helpers.load_data_and_labels(data_file, num_classes=num_classes)
    y_true = np.argmax(y, axis=1).astype(np.int32)
    x = data_helpers.get_text_idx(x_text, w2v_model.vocab_hash, seq_len)
    return x, y_true


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint_dir", required=True, help="e.g. ./runs/1772528798/checkpoints/")
    parser.add_argument("--w2v_file", required=True, help="e.g. ../data/vectors.bin")
    parser.add_argument("--data_file", required=True, help="e.g. ../data/test.txt")
    parser.add_argument("--batch_size", type=int, default=64)
    parser.add_argument("--average", type=str, default="macro", choices=["macro", "micro", "weighted"])
    parser.add_argument("--num_classes", type=int, default=0, help="0 means infer from data_file")
    args = parser.parse_args()

    num_classes = args.num_classes if args.num_classes > 0 else infer_num_classes(args.data_file)
    print("num_classes =", num_classes)

    w2v_wr = data_helpers.w2v_wrapper(args.w2v_file)
    w2v_model = w2v_wr.model

    checkpoint_file = tf.train.latest_checkpoint(args.checkpoint_dir)
    if checkpoint_file is None:
        raise ValueError("No checkpoint found in {}".format(args.checkpoint_dir))

    graph = tf.Graph()
    with graph.as_default():
        sess_conf = tf.ConfigProto(allow_soft_placement=True, log_device_placement=False)
        with tf.Session(config=sess_conf) as sess:
            saver = tf.train.import_meta_graph("{}.meta".format(checkpoint_file))
            saver.restore(sess, checkpoint_file)

            input_x = graph.get_operation_by_name("input_x").outputs[0]
            dropout_keep_prob = graph.get_operation_by_name("dropout_keep_prob").outputs[0]
            predictions = graph.get_operation_by_name("output/predictions").outputs[0]

            seq_len = int(input_x.shape.as_list()[1])
            x, y_true = load_data(args.data_file, w2v_model, seq_len, num_classes)

            all_preds = np.array([], dtype=np.int32)
            batches = data_helpers.batch_iter(x, args.batch_size, 1, shuffle=False)

            for batch in batches:
                x_batch = np.array(batch, dtype=np.int32)
                pred_batch = sess.run(
                    predictions,
                    feed_dict={input_x: x_batch, dropout_keep_prob: 1.0}
                ).astype(np.int32)
                all_preds = np.concatenate([all_preds, pred_batch])

    acc = accuracy_score(y_true, all_preds)
    prec = precision_score(y_true, all_preds, average=args.average, zero_division=0)
    rec = recall_score(y_true, all_preds, average=args.average, zero_division=0)
    f1 = f1_score(y_true, all_preds, average=args.average, zero_division=0)

    print("\n===== Metrics ({}) =====".format(args.average))
    print("Accuracy : {:.6f}".format(acc))
    print("Precision: {:.6f}".format(prec))
    print("Recall   : {:.6f}".format(rec))
    print("F1-score : {:.6f}".format(f1))

    print("\n===== Classification Report =====")
    print(classification_report(y_true, all_preds, digits=6, zero_division=0))

    print("\n===== Confusion Matrix =====")
    print(confusion_matrix(y_true, all_preds))


if __name__ == "__main__":
    main()