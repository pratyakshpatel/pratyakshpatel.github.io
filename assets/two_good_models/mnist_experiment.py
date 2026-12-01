"""Train two MNIST classifiers and save test-loss curves. Requires NumPy and SciPy."""

import argparse
import csv
import gzip
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.special import logsumexp

from verify_math import mix_models, reorder


MNIST_URL = "https://storage.googleapis.com/cvdf-datasets/mnist/"
WIDTH = 64
EPOCHS = 12
BATCH_SIZE = 128
LEARNING_RATE = 0.08


def load_mnist(cache, split):
    arrays = {}
    for name, kind, offset in (("images", "idx3", 16), ("labels", "idx1", 8)):
        filename = f"{split}-{name}-{kind}-ubyte.gz"
        path = cache / filename
        if not path.exists():
            partial = path.with_suffix(".part")
            urlretrieve(MNIST_URL + filename, partial)
            partial.replace(path)
        with gzip.open(path, "rb") as data:
            arrays[name] = np.frombuffer(data.read(), dtype=np.uint8, offset=offset)
    inputs = arrays["images"].reshape(-1, 784).astype(np.float32) / 255
    return inputs, arrays["labels"]


def train(inputs, labels, seed):
    rng = np.random.default_rng(seed)
    w1 = rng.standard_normal((WIDTH, 784), dtype=np.float32) * np.sqrt(np.float32(2 / 784))
    w2 = rng.standard_normal((10, WIDTH), dtype=np.float32) * np.sqrt(np.float32(2 / WIDTH))
    b1 = np.zeros(WIDTH, dtype=np.float32)
    b2 = np.zeros(10, dtype=np.float32)
    for _ in range(EPOCHS):
        order = rng.permutation(len(inputs))
        for start in range(0, len(order), BATCH_SIZE):
            batch = order[start:start + BATCH_SIZE]
            x, y = inputs[batch], labels[batch]
            hidden = np.maximum(x @ w1.T + b1, 0)
            logits = hidden @ w2.T + b2
            logits -= logits.max(axis=1, keepdims=True)
            grad = np.exp(logits)
            grad /= grad.sum(axis=1, keepdims=True)
            grad[np.arange(len(y)), y] -= 1
            grad /= len(y)
            hidden_grad = (grad @ w2) * (hidden > 0)
            w2 -= LEARNING_RATE * (grad.T @ hidden)
            b2 -= LEARNING_RATE * grad.sum(axis=0)
            w1 -= LEARNING_RATE * (hidden_grad.T @ x)
            b1 -= LEARNING_RATE * hidden_grad.sum(axis=0)
    return tuple(param.astype(np.float64) for param in (w1, b1, w2, b2))


def logits(model, inputs):
    w1, b1, w2, b2 = model
    return np.maximum(inputs @ w1.T + b1, 0) @ w2.T + b2


def log_probabilities(scores):
    return scores - logsumexp(scores, axis=1, keepdims=True)


def metrics(log_probs, labels):
    loss = -log_probs[np.arange(len(labels)), labels].mean()
    accuracy = (log_probs.argmax(axis=1) == labels).mean()
    return float(loss), float(accuracy)


def pair_by_weights(a, b):
    w1a, b1a, w2a, _ = a
    w1b, b1b, w2b, _ = b
    score = w1a @ w1b.T + np.outer(b1a, b1b) + w2a.T @ w2b
    rows, columns = linear_sum_assignment(score, maximize=True)
    order = np.empty(len(rows), dtype=int)
    order[rows] = columns
    return reorder(b, order)


def parameter_distance(a, b):
    return float(np.sqrt(sum(np.sum((left - right)**2) for left, right in zip(a, b))))


def write_plot(path, direct, aligned, aligned_label):
    def points(rows):
        return " ".join(f"{58 + 362*t:.2f},{195 - 195*loss:.2f}" for t, loss, _ in rows)

    ticks = []
    for loss in (0, 0.2, 0.4, 0.6, 0.8):
        y = 195 - 195 * loss
        ticks.append(f'<path d="M58 {y:.0f} H420" stroke="#a49c8b"/>')
        ticks.append(f'<text x="48" y="{y + 5:.0f}" text-anchor="end">{loss:g}</text>')
    grid = "\n    ".join(ticks)
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 250">
  <g font-family="Verdana, sans-serif" font-size="18" fill="#222">
    <text x="14" y="20" font-weight="bold">Test cross-entropy</text>
    {grid}
    <path d="M58 39 V195 H420 M239 39 V195" fill="none" stroke="#867d6c"/>
    <g text-anchor="middle">
      <text x="58" y="215">0</text><text x="239" y="215">½</text><text x="420" y="215">1</text>
    </g>
    <text x="438" y="215" font-style="italic">t</text>
    <polyline points="{points(direct)}" fill="none" stroke="#9b461b" stroke-width="3"/>
    <polyline points="{points(aligned)}" fill="none" stroke="#18569b" stroke-width="3" stroke-dasharray="7 4"/>
    <path d="M58 236 H84" stroke="#9b461b" stroke-width="3"/>
    <text x="91" y="241">Direct average</text>
    <path d="M241 236 H267" stroke="#18569b" stroke-width="3" stroke-dasharray="7 4"/>
    <text x="274" y="241">{aligned_label}</text>
  </g>
</svg>
''', encoding="utf-8")


def run(cache, output):
    cache.mkdir(parents=True, exist_ok=True)
    train_inputs, train_labels = load_mnist(cache, "train")
    test_inputs, test_labels = load_mnist(cache, "t10k")
    test_inputs = test_inputs.astype(np.float64)

    a = train(train_inputs, train_labels, seed=27)
    b = train(train_inputs, train_labels, seed=28)
    order = np.random.default_rng(29).permutation(WIDTH)
    shuffled = reorder(a, order)
    restored = reorder(shuffled, np.argsort(order))
    matched = pair_by_weights(a, b)

    a_scores = logits(a, test_inputs)
    b_scores = logits(b, test_inputs)
    shuffled_scores = logits(shuffled, test_inputs)
    matched_scores = logits(matched, test_inputs)
    np.testing.assert_allclose(a_scores, shuffled_scores, atol=1e-10, rtol=1e-10)
    np.testing.assert_allclose(b_scores, matched_scores, atol=1e-10, rtol=1e-10)
    np.testing.assert_array_equal(a_scores.argmax(axis=1), shuffled_scores.argmax(axis=1))
    np.testing.assert_array_equal(b_scores.argmax(axis=1), matched_scores.argmax(axis=1))
    for original, recovered in zip(a, restored):
        np.testing.assert_array_equal(original, recovered)

    endpoints = {"shuffled": shuffled, "restored": restored, "independent": b, "matched": matched}
    curves = {}
    with output.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["path", "t", "test_loss", "test_accuracy"])
        for name, endpoint in endpoints.items():
            rows = []
            for t in np.linspace(0, 1, 41):
                merged = mix_models(a, endpoint, t)
                loss, accuracy = metrics(log_probabilities(logits(merged, test_inputs)), test_labels)
                rows.append((t, loss, accuracy))
                writer.writerow((name, f"{t:.3f}", f"{loss:.8f}", f"{accuracy:.8f}"))
            curves[name] = rows
    write_plot(output.with_name("mnist_shuffle.svg"), curves["shuffled"], curves["restored"], "Undo the shuffle")
    write_plot(output.with_name("mnist_independent.svg"), curves["independent"], curves["matched"], "Match neurons")
    for name, endpoint in endpoints.items():
        print(f"A to {name} parameter distance: {parameter_distance(a, endpoint):.6f}")
    a_log = log_probabilities(a_scores)
    b_log = log_probabilities(b_scores)
    ensemble = np.logaddexp(a_log, b_log) - np.log(2)
    print("Independent probability-ensemble loss and accuracy:", metrics(ensemble, test_labels))
    print("Independent prediction disagreement:", (a_scores.argmax(axis=1) != b_scores.argmax(axis=1)).mean())
    print("Largest score change after shuffling A:", np.max(np.abs(a_scores - shuffled_scores)))
    print("Largest score change after matching B:", np.max(np.abs(b_scores - matched_scores)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/mnist")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("mnist_curves.csv"))
    args = parser.parse_args()
    run(args.cache, args.output)
