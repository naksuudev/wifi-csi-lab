from collections import deque
import numpy as np
from .schema import Packet


class Processor:
    """Time-aware low-pass EWMA, rolling relative amplitude variation, robust baseline."""

    def __init__(self, seconds=5, threshold=4):
        self.seconds, self.threshold = seconds, threshold
        self.reset()

    def reset(self):
        self.window = deque()
        self.calibration = []
        self.prev = None
        self.smooth = None
        self.start = None
        self.baseline = None
        self.state = "Unknown"
        self.pending = None
        self.pending_since = 0
        self.received = self.lost = 0
        self.layout = None

    def update(self, p: Packet):
        identity = (p.source, p.layout, p.channel, tuple(p.subcarriers))
        if self.layout is not None and identity != self.layout:
            self.reset()
        if self.prev and (p.timestamp <= self.prev.timestamp or p.seq <= self.prev.seq):
            raise ValueError("Non-monotonic packet")
        dt = p.timestamp - self.prev.timestamp if self.prev else 0.05
        gap = max(0, p.seq - self.prev.seq - 1) if self.prev else 0
        if dt > 0.5:
            self.reset()
        self.layout = identity
        self.received += 1
        self.lost += gap
        self.prev = p
        if self.start is None:
            self.start = p.timestamp
        a = np.array(p.amplitude)
        alpha = 1 - np.exp(-min(dt, 0.5) / 0.1)
        self.smooth = (
            a if self.smooth is None else self.smooth + alpha * (a - self.smooth)
        )
        self.window.append((p.timestamp, self.smooth.copy(), gap))
        while self.window and p.timestamp - self.window[0][0] > 2:
            self.window.popleft()
        arr = np.array([x[1] for x in self.window])
        span = p.timestamp - self.window[0][0]
        rate = (len(self.window) - 1) / span if span else 0
        loss = sum(x[2] for x in self.window) / (
            len(self.window) + sum(x[2] for x in self.window)
        )
        quality = (
            rate >= 10
            and loss <= 0.2
            and p.rssi > -90
            and np.mean(a) > 1
            and len(arr) >= 15
        )
        variation = float(
            np.median(np.std(arr, axis=0) / np.maximum(np.mean(arr, axis=0), 1))
        )
        elapsed = p.timestamp - self.start
        if self.baseline is None and quality and elapsed >= 2:
            self.calibration.append(variation)
            if elapsed >= self.seconds and len(self.calibration) >= 20:
                med = float(np.median(self.calibration))
                mad = float(np.median(np.abs(np.array(self.calibration) - med)))
                self.baseline = (med, max(1.4826 * mad, 0.002))
        score = (
            max(0, (variation - self.baseline[0]) / self.baseline[1])
            if self.baseline
            else 0
        )
        if not quality or self.baseline is None:
            self.state = "Unknown"
            self.pending = None
        else:
            high = self.threshold
            target = (
                "Motion Detected"
                if score >= high
                else ("No Motion" if score < high * 0.55 else self.state)
            )
            if target != self.state:
                if self.pending != target:
                    self.pending, self.pending_since = target, p.timestamp
                if p.timestamp - self.pending_since >= 0.35:
                    self.state, self.pending = target, None
            else:
                self.pending = None
        return {
            "status": self.state,
            "score": round(score, 3),
            "intensity": round(min(100, score * 5), 1),
            "variation": variation,
            "rate": round(rate, 1),
            "loss": round(loss, 4),
            "received": self.received,
            "lost": self.lost,
            "quality": bool(quality),
            "calibrated": self.baseline is not None,
            "calibration_progress": min(1, elapsed / self.seconds) if quality else 0,
            "baseline": self.baseline,
            "filtered": self.smooth.tolist(),
            "confidence": "supported"
            if quality and self.baseline and abs(score - self.threshold) > 1
            else "low",
        }
