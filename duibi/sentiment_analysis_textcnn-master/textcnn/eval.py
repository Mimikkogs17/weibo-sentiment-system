#! /usr/bin/env python
# coding=utf-8

import os
import csv
import numpy as np
import tensorflow.compat.v1 as tf

import data_input_helper as data_helpers

# Compatibility for old word2vec package with newer numpy
if not hasattr(np, "float"):
    np.float = float

tf.compat.v1.disable_v2_behavior()

tf.flags.DEFINE_string("valid_data_file", "D:\\CODE\\duibi\\sentiment_analysis_textcnn-master\\data\\test.txt", "Validation data file")
tf.flags.DEFINE_string("w2v_file", "D:\\CODE\\duibi\\sentiment_analysis_textcnn-master\\data\\vectors.bin", "w2v file path")
tf.flags.DEFINE_integer("batch_size", 64, "Batch size")
tf.flags.DEFINE_string("checkpoint_dir", "./runs/1772523016/checkpoints/", "Checkpoint directory")
tf.flags.DEFINE_boolean("allow_soft_placement", True, "Allow soft placement")
tf.flags.DEFINE_boolean("log_device_placement", False, "Log device placement")

FLAGS = tf.flags.FLAGS


def load_data(w2v_model, max_document_length=1290):
    print("Loading data...")
    x_text, y_test = data_helpers.load_data_and_labels(FLAGS.valid_data_file)
    y_test = np.argmax(y_test, axis=1)

    if max_document_length == 0:
        max_document_length = max([len(x.split(" ")) for x in x_text])

    print("max_document_length =", max_document_length)
    x = data_helpers.get_text_idx(x_text, w2v_model.vocab_hash, max_document_length)
    return x, y_test


def run_eval(w2v_model):
    checkpoint_file = tf.train.latest_checkpoint(FLAGS.checkpoint_dir)
    if checkpoint_file is None:
        raise ValueError("No checkpoint found in {}".format(FLAGS.checkpoint_dir))

    graph = tf.Graph()
    with graph.as_default():
        session_conf = tf.ConfigProto(
            allow_soft_placement=FLAGS.allow_soft_placement,
            log_device_placement=FLAGS.log_device_placement
        )
        sess = tf.Session(config=session_conf)

        with sess.as_default():
            saver = tf.train.import_meta_graph("{}.meta".format(checkpoint_file))
            saver.restore(sess, checkpoint_file)

            input_x = graph.get_operation_by_name("input_x").outputs[0]
            dropout_keep_prob = graph.get_operation_by_name("dropout_keep_prob").outputs[0]
            predictions = graph.get_operation_by_name("output/predictions").outputs[0]

            seq_len = int(input_x.shape.as_list()[1])
            x_test, y_test = load_data(w2v_model, seq_len)
            batches = data_helpers.batch_iter(x_test, FLAGS.batch_size, 1, shuffle=False)

            all_predictions = np.array([], dtype=np.int64)
            for x_test_batch in batches:
                batch_predictions = sess.run(predictions, {input_x: np.array(x_test_batch, dtype=np.int32), dropout_keep_prob: 1.0})
                all_predictions = np.concatenate([all_predictions, batch_predictions])

    correct_predictions = float(np.sum(all_predictions == y_test))
    print("Total number of test examples: {}".format(len(y_test)))
    print("Accuracy: {:g}".format(correct_predictions / float(len(y_test))))

    out_path = os.path.join(FLAGS.checkpoint_dir, "..", "prediction.csv")
    print("Saving evaluation to {}".format(out_path))
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(np.column_stack((all_predictions,)))


if __name__ == "__main__":
    print("\nParameters:")
    for attr, value in sorted(FLAGS.flag_values_dict().items()):
        print("{}={}".format(attr.upper(), value))
    print("")

    w2v_wr = data_helpers.w2v_wrapper(FLAGS.w2v_file)
    run_eval(w2v_wr.model)