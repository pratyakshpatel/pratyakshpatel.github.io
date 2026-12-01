"""Check the article's formulas in float64. Requires NumPy and SciPy."""

import numpy as np
from scipy.optimize import linear_sum_assignment


def relu(x):
    return np.maximum(x, 0.0)


def predict(model, inputs):
    w1, b1, w2, b2 = model
    return relu(inputs @ w1.T + b1) @ w2.T + b2


def reorder(model, order):
    w1, b1, w2, b2 = model
    return w1[order], b1[order], w2[:, order], b2.copy()


def mix(a, b, t):
    return (1 - t) * a + t * b


def mix_models(a, b, t):
    return tuple(mix(left, right, t) for left, right in zip(a, b))


def check(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=1e-10, rtol=1e-10)


def check_same_arrays(original, reordered):
    for expected, actual in zip(original, reordered):
        np.testing.assert_array_equal(actual, expected)


def check_two_neurons():
    inputs = np.linspace(-1, 1, 101, dtype=np.float64)[:, None]
    a = (np.array([[1.0], [-1.0]]), np.zeros(2), np.array([[1.0, -1.0]]), np.zeros(1))
    b = reorder(a, [1, 0])
    check(relu(inputs) - relu(-inputs), inputs)
    check(predict(a, inputs), inputs)
    check(predict(b, inputs), inputs)

    midpoint = mix_models(a, b, 0.5)
    check_same_arrays(tuple(np.zeros_like(weights) for weights in a), midpoint)
    check(predict(midpoint, inputs), np.zeros_like(inputs))

    # Two-point Gauss-Legendre quadrature integrates this degree-two
    # polynomial exactly. Uniform averaging gives both points weight 1/2.
    uniform_points = np.array([[-1.0], [1.0]]) / np.sqrt(3)
    for t in np.linspace(0, 1, 21):
        model = mix_models(a, b, t)
        prediction = predict(model, inputs)
        check(prediction, (1 - 2*t)**2 * inputs)
        factor = 16 * t**2 * (1 - t)**2
        check(np.mean((prediction - inputs)**2), factor * np.mean(inputs**2))
        uniform_error = predict(model, uniform_points) - uniform_points
        check(np.mean(uniform_error**2), factor / 3)
        check(predict(mix_models(a, reorder(b, [1, 0]), t), inputs), inputs)


def check_matching(rng):
    a = (
        rng.normal(size=(7, 4)),
        rng.normal(size=7),
        rng.normal(size=(3, 7)),
        rng.normal(size=3),
    )
    order = rng.permutation(7)
    b = reorder(a, order)
    inputs = rng.normal(size=(100, 4))
    check(predict(a, inputs), predict(b, inputs))
    check_same_arrays(a, reorder(b, np.argsort(order)))

    w1a, b1a, w2a, _ = a
    w1b, b1b, w2b, _ = b
    score = w1a @ w1b.T + np.outer(b1a, b1b) + w2a.T @ w2b
    rows, columns = linear_sum_assignment(score, maximize=True)
    partners = np.empty(len(rows), dtype=int)
    partners[rows] = columns
    check_same_arrays(a, reorder(b, partners))


def check_readouts(rng):
    features = relu(rng.normal(size=(100, 4)))
    va, vb = rng.normal(size=(2, 4))
    ca, cb = rng.normal(size=2)
    a, b = features @ va + ca, features @ vb + cb
    y = rng.normal(size=100)
    for t in np.linspace(0, 1, 21):
        merged = features @ mix(va, vb, t) + mix(ca, cb, t)
        check(merged, mix(a, b, t))
        endpoint_loss = mix((a - y)**2, (b - y)**2, t)
        merged_loss = (merged - y)**2
        check(merged_loss, endpoint_loss - t * (1 - t) * (a - b)**2)
        assert np.mean(merged_loss) <= np.mean(endpoint_loss) + 1e-10


def check_rescaling():
    a = (np.array([[1.0]]), np.zeros(1), np.array([[1.0]]), np.zeros(1))
    b = (np.array([[4.0]]), np.zeros(1), np.array([[0.25]]), np.zeros(1))
    inputs = np.array([[-1.0], [0.0], [1.0]])
    midpoint = predict(mix_models(a, b, 0.5), inputs)
    check(predict(a, inputs), relu(inputs))
    check(predict(b, inputs), relu(inputs))
    check(midpoint, (25 / 16) * relu(inputs))
    check((midpoint[-1, 0] - 1)**2, 81 / 256)


if __name__ == "__main__":
    rng = np.random.default_rng(27)
    check_two_neurons()
    check_matching(rng)
    check_readouts(rng)
    check_rescaling()
    print("Arithmetic checks passed (float64, atol=rtol=1e-10).")
