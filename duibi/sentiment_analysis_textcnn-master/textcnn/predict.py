#! /usr/bin/env python
# coding=utf-8

import os
import csv
import argparse
import numpy as np
import tensorflow.compat.v1 as tf

import data_input_helper as data_helpers

tf.compat.v1.disable_v2_behavior()

# Compatibility for old word2vec package with newer numpy
if not hasattr(np, "float"):
    np.float = float


class TextCNNPredictor:
    def __init__(self, checkpoint_dir, w2v_file, allow_soft_placement=True, log_device_placement=False):
        self.w2v_wr = data_helpers.w2v_wrapper(w2v_file)
        self.w2v_model = self.w2v_wr.model

        checkpoint_file = tf.train.latest_checkpoint(checkpoint_dir)
        if checkpoint_file is None:
            raise ValueError("No checkpoint found in {}".format(checkpoint_dir))

        self.graph = tf.Graph()
        with self.graph.as_default():
            session_conf = tf.ConfigProto(
                allow_soft_placement=allow_soft_placement,
                log_device_placement=log_device_placement
            )
            self.sess = tf.Session(config=session_conf)
            with self.sess.as_default():
                saver = tf.train.import_meta_graph("{}.meta".format(checkpoint_file))
                saver.restore(self.sess, checkpoint_file)

                self.input_x = self.graph.get_operation_by_name("input_x").outputs[0]
                self.dropout_keep_prob = self.graph.get_operation_by_name("dropout_keep_prob").outputs[0]
                self.predictions = self.graph.get_operation_by_name("output/predictions").outputs[0]

                # Read sequence length directly from graph
                self.sequence_length = int(self.input_x.shape.as_list()[1])

    def _texts_to_ids(self, texts):
        return data_helpers.get_text_idx(texts, self.w2v_model.vocab_hash, self.sequence_length)

    def predict_texts(self, texts, batch_size=64):
        x = self._texts_to_ids(texts)
        all_preds = np.array([], dtype=np.int64)

        batches = data_helpers.batch_iter(x, batch_size, 1, shuffle=False)
        for batch in batches:
            x_batch = np.array(batch, dtype=np.int32)
            preds = self.sess.run(
                self.predictions,
                feed_dict={
                    self.input_x: x_batch,
                    self.dropout_keep_prob: 1.0
                }
            )
            all_preds = np.concatenate([all_preds, preds])

        return all_preds

    @staticmethod
    def pred_to_label(pred):
        # 与训练标签一致：0 -> [1,0](正), 1 -> [0,1](负)
        return "positive" if int(pred) == 0 else "negative"

    def close(self):
        if self.sess is not None:
            self.sess.close()


def predict_single(predictor, text):
    preds = predictor.predict_texts([text], batch_size=1)
    pred = int(preds[0])
    print("text:", text)
    print("pred_id:", pred)
    print("label:", predictor.pred_to_label(pred))


def predict_csv(predictor, input_csv, output_csv, text_col="text", batch_size=64, has_header=True, delimiter=","):
    rows = []
    texts = []

    with open(input_csv, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter=delimiter)
        if has_header:
            header = next(reader, None)
            if header is None:
                raise ValueError("CSV is empty: {}".format(input_csv))
            if text_col not in header:
                raise ValueError("text_col '{}' not found in header {}".format(text_col, header))
            text_idx = header.index(text_col)

            for r in reader:
                rows.append(r)
                texts.append(r[text_idx] if text_idx < len(r) else "")
        else:
            header = None
            text_idx = int(text_col)
            for r in reader:
                rows.append(r)
                texts.append(r[text_idx] if text_idx < len(r) else "")

    preds = predictor.predict_texts(texts, batch_size=batch_size)

    # 写出结果
    with open(output_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=delimiter)
        if has_header:
            out_header = list(header) + ["pred_id", "pred_label"]
            writer.writerow(out_header)

        for r, p in zip(rows, preds):
            writer.writerow(list(r) + [int(p), predictor.pred_to_label(p)])

    print("Saved predictions to:", output_csv)
    print("Total rows:", len(rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint_dir", required=True, help="e.g. ./runs/1772523016/checkpoints/")
    parser.add_argument("--w2v_file", required=True, help="e.g. ../data/vectors.bin")

    subparsers = parser.add_subparsers(dest="mode", required=True)

    p_single = subparsers.add_parser("single", help="Predict one sentence")
    p_single.add_argument("--text", required=True, help="Input text (space-separated tokens recommended)")

    p_csv = subparsers.add_parser("csv", help="Predict a csv file")
    p_csv.add_argument("--input_csv", required=True)
    p_csv.add_argument("--output_csv", required=True)
    p_csv.add_argument("--text_col", default="text", help="Column name if has_header=True, else column index")
    p_csv.add_argument("--batch_size", type=int, default=64)
    p_csv.add_argument("--has_header", type=int, default=1, help="1 or 0")
    p_csv.add_argument("--delimiter", default=",", help="CSV delimiter, default ','")

    args = parser.parse_args()

    predictor = TextCNNPredictor(
        checkpoint_dir=args.checkpoint_dir,
        w2v_file=args.w2v_file
    )
    try:
        if args.mode == "single":
            predict_single(predictor, args.text)
        elif args.mode == "csv":
            predict_csv(
                predictor=predictor,
                input_csv=args.input_csv,
                output_csv=args.output_csv,
                text_col=args.text_col,
                batch_size=args.batch_size,
                has_header=bool(args.has_header),
                delimiter=args.delimiter
            )
    finally:
        predictor.close()


if __name__ == "__main__":
    main()