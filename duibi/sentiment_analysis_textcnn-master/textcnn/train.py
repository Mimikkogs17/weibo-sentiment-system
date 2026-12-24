#! /usr/bin/env python
# coding=utf-8

import os
import time
import datetime
import numpy as np
import tensorflow.compat.v1 as tf

import data_input_helper as data_helpers
from text_cnn import TextCNN

tf.compat.v1.disable_v2_behavior()

# Compatibility for legacy word2vec package with newer numpy
if not hasattr(np, "float"):
    np.float = float

# Data loading params
tf.flags.DEFINE_float("dev_sample_percentage", .1, "Percentage of training data to use for validation")
tf.flags.DEFINE_string("train_data_file", "D:\\CODE\\duibi\\sentiment_analysis_textcnn-master\\data\\test.txt", "Data file")
tf.flags.DEFINE_string("w2v_file", "D:\\CODE\\duibi\\sentiment_analysis_textcnn-master\\data\\vectors.bin", "w2v file")

# Model Hyperparameters
tf.flags.DEFINE_integer("embedding_dim", 128, "Embedding dimension")
tf.flags.DEFINE_string("filter_sizes", "1,2", "Comma-separated filter sizes")
tf.flags.DEFINE_integer("num_filters", 128, "Number of filters per filter size")
tf.flags.DEFINE_float("dropout_keep_prob", 0.5, "Dropout keep probability")
tf.flags.DEFINE_float("l2_reg_lambda", 0.0, "L2 regularization lambda")

# Training parameters
tf.flags.DEFINE_integer("batch_size", 64, "Batch size")
tf.flags.DEFINE_integer("num_epochs", 10, "Number of epochs")
tf.flags.DEFINE_integer("evaluate_every", 50, "Evaluate every N steps")
tf.flags.DEFINE_integer("checkpoint_every", 100, "Checkpoint every N steps")
tf.flags.DEFINE_integer("num_checkpoints", 5, "Max checkpoints")

# Misc
tf.flags.DEFINE_boolean("allow_soft_placement", True, "Allow soft placement")
tf.flags.DEFINE_boolean("log_device_placement", False, "Log device placement")

FLAGS = tf.flags.FLAGS


def load_data(w2v_model):
    print("Loading data...")
    x_text, y = data_helpers.load_data_and_labels(FLAGS.train_data_file, num_classes=3)

    max_document_length = max([len(x.split(" ")) for x in x_text])
    print("len(x) = {} {}".format(len(x_text), len(y)))
    print("max_document_length = {}".format(max_document_length))

    x = data_helpers.get_text_idx(x_text, w2v_model.vocab_hash, max_document_length)
    vocab_size = len(w2v_model.vocab_hash)
    print("use w2v .bin")

    np.random.seed(10)
    shuffle_indices = np.random.permutation(np.arange(len(y)))
    x_shuffled = x[shuffle_indices]
    y_shuffled = y[shuffle_indices]

    dev_sample_index = -1 * int(FLAGS.dev_sample_percentage * float(len(y)))
    x_train, x_dev = x_shuffled[:dev_sample_index], x_shuffled[dev_sample_index:]
    y_train, y_dev = y_shuffled[:dev_sample_index], y_shuffled[dev_sample_index:]

    return x_train, x_dev, y_train, y_dev, vocab_size


def train(w2v_model):
    x_train, x_dev, y_train, y_dev, vocab_size = load_data(w2v_model)

    with tf.Graph().as_default():
        session_conf = tf.ConfigProto(
            allow_soft_placement=FLAGS.allow_soft_placement,
            log_device_placement=FLAGS.log_device_placement
        )
        sess = tf.Session(config=session_conf)

        with sess.as_default():
            cnn = TextCNN(
                w2v_model=w2v_model,
                sequence_length=x_train.shape[1],
                num_classes=y_train.shape[1],
                vocab_size=vocab_size,
                embedding_size=FLAGS.embedding_dim,
                filter_sizes=list(map(int, FLAGS.filter_sizes.split(","))),
                num_filters=FLAGS.num_filters,
                l2_reg_lambda=FLAGS.l2_reg_lambda
            )

            global_step = tf.Variable(0, name="global_step", trainable=False)
            optimizer = tf.train.AdamOptimizer(1e-3)
            grads_and_vars = optimizer.compute_gradients(cnn.loss)
            train_op = optimizer.apply_gradients(grads_and_vars, global_step=global_step)

            timestamp = str(int(time.time()))
            out_dir = os.path.abspath(os.path.join(os.path.curdir, "runs", timestamp))
            print("Writing to {}\n".format(out_dir))

            loss_summary = tf.summary.scalar("loss", cnn.loss)
            acc_summary = tf.summary.scalar("accuracy", cnn.accuracy)
            train_summary_op = tf.summary.merge([loss_summary, acc_summary])

            train_summary_dir = os.path.join(out_dir, "summaries", "train")
            dev_summary_dir = os.path.join(out_dir, "summaries", "dev")
            train_summary_writer = tf.summary.FileWriter(train_summary_dir, sess.graph)
            dev_summary_writer = tf.summary.FileWriter(dev_summary_dir, sess.graph)

            checkpoint_dir = os.path.abspath(os.path.join(out_dir, "checkpoints"))
            checkpoint_prefix = os.path.join(checkpoint_dir, "model")
            if not os.path.exists(checkpoint_dir):
                os.makedirs(checkpoint_dir)
            saver = tf.train.Saver(tf.global_variables(), max_to_keep=FLAGS.num_checkpoints)

            sess.run(tf.global_variables_initializer())

            def train_step(x_batch, y_batch):
                feed_dict = {
                    cnn.input_x: np.array(x_batch, dtype=np.int32),
                    cnn.input_y: np.array(y_batch, dtype=np.float32),
                    cnn.dropout_keep_prob: FLAGS.dropout_keep_prob
                }
                _, step, summaries, loss, accuracy = sess.run(
                    [train_op, global_step, train_summary_op, cnn.loss, cnn.accuracy],
                    feed_dict
                )
                print("{}: step {}, loss {:g}, acc {:g}".format(
                    datetime.datetime.now().isoformat(), step, loss, accuracy
                ))
                train_summary_writer.add_summary(summaries, step)

            def dev_step(x_batch, y_batch):
                feed_dict = {
                    cnn.input_x: np.array(x_batch, dtype=np.int32),
                    cnn.input_y: np.array(y_batch, dtype=np.float32),
                    cnn.dropout_keep_prob: 1.0
                }
                step, summaries, loss, accuracy = sess.run(
                    [global_step, train_summary_op, cnn.loss, cnn.accuracy],
                    feed_dict
                )
                print("{}: step {}, loss {:g}, acc {:g}".format(
                    datetime.datetime.now().isoformat(), step, loss, accuracy
                ))
                dev_summary_writer.add_summary(summaries, step)

            batches = data_helpers.batch_iter(list(zip(x_train, y_train)), FLAGS.batch_size, FLAGS.num_epochs)

            for batch in batches:
                x_batch, y_batch = zip(*batch)
                train_step(x_batch, y_batch)
                current_step = tf.train.global_step(sess, global_step)

                if current_step % FLAGS.evaluate_every == 0:
                    print("\nEvaluation:")
                    dev_batches = data_helpers.batch_iter(list(zip(x_dev, y_dev)), FLAGS.batch_size, 1, shuffle=False)
                    for dev_batch in dev_batches:
                        x_dev_batch, y_dev_batch = zip(*dev_batch)
                        dev_step(x_dev_batch, y_dev_batch)

                if current_step % FLAGS.checkpoint_every == 0:
                    path = saver.save(sess, checkpoint_prefix, global_step=current_step)
                    print("Saved model checkpoint to {}\n".format(path))


if __name__ == "__main__":
    print("\nParameters:")
    for attr, value in sorted(FLAGS.flag_values_dict().items()):
        print("{}={}".format(attr.upper(), value))
    print("")

    w2v_wr = data_helpers.w2v_wrapper(FLAGS.w2v_file)
    train(w2v_wr.model)