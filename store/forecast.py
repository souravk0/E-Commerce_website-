import numpy as np


def forecast(samples):
    if len(samples) < 40:
        return None
    ordered = np.array(sorted(samples), float)
    # Keep every target at the boundary timestamp in the same partition.
    times = ordered[:, 0]
    cutoff = times[int(0.8 * len(times))]
    split = int(np.searchsorted(times, cutoff))
    if split < 30:
        return None
    a = ordered[:, 1:]
    train = a[:split]
    sd = np.maximum(train.std(0), 1e-8)
    z = (a - train.mean(0)) / sd
    x, y = z[: len(train), :-1], z[: len(train), -1:]
    rng = np.random.default_rng(7)
    w = rng.normal(0, 0.2, (x.shape[1], 6))
    v = rng.normal(0, 0.2, (6, 1))
    b = np.zeros(6)
    c = 0.0
    for _ in range(600):
        h = np.tanh(x @ w + b)
        delta = 2 * (h @ v + c - y) / len(x)
        hidden = (delta @ v.T) * (1 - h * h)
        w -= 0.02 * x.T @ hidden
        b -= 0.02 * hidden.sum(0)
        v -= 0.02 * h.T @ delta
        c -= 0.02 * delta.sum()
    test = z[len(train) :, :-1]
    actual = a[len(train) :, -1]
    mean = train[:, -1].mean()
    predicted = (np.tanh(test @ w + b) @ v + c).ravel() * sd[-1] + mean
    return dict(
        cutoff=float(cutoff),
        train=len(x),
        test=len(test),
        mae=round(float(abs(actual - predicted).mean())),
        baseline=round(float(abs(actual - mean).mean())),
    )
