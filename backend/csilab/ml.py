"""Optional classifiers trained on complete, disjoint real recording sessions."""

import json
from collections import deque
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from .recording import read_recording

LABELS = ["Empty Room", "Walking", "Other Movement"]


def features(a, temporal=False):
    a = np.asarray(a)
    scale = np.maximum(a.mean(axis=0), 1)
    norm = a / scale
    f = [
        np.mean(a),
        np.std(a),
        np.mean(np.std(norm, axis=0)),
        np.percentile(np.std(norm, axis=0), 90),
        np.mean(np.abs(np.diff(norm, axis=0))),
    ]
    if temporal:
        # Small temporal classifier: ordered quarter-window statistics preserve evolution.
        for chunk in np.array_split(norm, 4):
            f.extend(
                [
                    float(chunk.mean()),
                    float(chunk.std()),
                    float(np.mean(np.abs(np.diff(chunk, axis=0)))),
                ]
            )
    return f


def session_windows(path, temporal):
    window = deque(maxlen=40)
    previous = None
    for p, label in read_recording(path):
        if p.source != "hardware":
            raise ValueError("Training accepts real hardware recordings only")
        if previous and (
            p.timestamp - previous.timestamp > 0.2
            or p.subcarriers != previous.subcarriers
            or p.channel != previous.channel
            or p.layout != previous.layout
        ):
            window.clear()
        previous = p
        if p.rssi <= -90 or np.mean(p.amplitude) <= 1:
            window.clear()
            continue
        window.append((p, label))
        if len(window) == 40:
            labels = {x[1] for x in window}
            missing = sum(
                max(0, b[0].seq - a[0].seq - 1)
                for a, b in zip(list(window), list(window)[1:])
            )
            if (
                len(labels) == 1
                and label in LABELS
                and 0.1 <= p.timestamp - window[0][0].timestamp <= 3.9
                and missing / (40 + missing) <= 0.2
            ):
                yield features([x[0].amplitude for x in window], temporal), label
            window.clear()  # Non-overlapping windows; no random frame splits.


def train(root, train_ids, test_ids, kind, recorder):
    if not train_ids or not test_ids or set(train_ids) & set(test_ids):
        raise ValueError("Select nonempty, disjoint training and test sessions")
    if len(set(train_ids)) != len(train_ids) or len(set(test_ids)) != len(test_ids):
        raise ValueError("Duplicate session identifiers")
    temporal = kind == "temporal"

    def data(ids):
        rows = [
            row
            for name in ids
            for row in session_windows(recorder.path(name), temporal)
        ]
        if not rows:
            raise ValueError("No eligible labeled 40-packet hardware windows")
        x, y = zip(*rows)
        if set(y) != set(LABELS):
            raise ValueError("Each split must contain all three classes")
        return np.array(x), np.array(y)

    x, y = data(train_ids)
    xt, yt = data(test_ids)
    model = (
        make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced")
        )
        if temporal
        else RandomForestClassifier(
            n_estimators=100,
            max_depth=8,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
        )
    )
    model.fit(x, y)
    pred = model.predict(xt)
    empty = yt == "Empty Room"
    report = {
        "kind": kind,
        "source": "hardware",
        "train_sessions": train_ids,
        "test_sessions": test_ids,
        "train_windows": len(y),
        "test_windows": len(yt),
        "labels": LABELS,
        "classification_report": classification_report(
            yt, pred, labels=LABELS, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(yt, pred, labels=LABELS).tolist(),
        "false_positive_rate": float(np.mean(pred[empty] != "Empty Room")),
        "warning": "Held-out sessions in this environment only; not generalization or stationary-presence evidence.",
    }
    joblib.dump({"model": model, "kind": kind}, root / "model.joblib")
    (root / "metrics.json").write_text(json.dumps(report, indent=2))
    return report, model
