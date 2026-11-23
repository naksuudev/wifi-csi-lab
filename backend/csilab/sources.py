"""CSI sources. Simulator is illustrative, never a physical validation dataset."""

import json
import numpy as np
from .schema import Packet, Settings

CARRIERS = list(range(2, 27)) + list(range(-26, 0))


class Simulator:
    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.seq = 0
        self.t = 0.0

    def sample(self, settings: Settings, dt=0.05):
        self.t += dt
        self.seq += 1
        p = np.array(settings.person)
        if settings.scenario == "walking":
            p = np.array(
                [0.5 + 0.28 * np.sin(self.t * 0.8), 0.5 + 0.25 * np.cos(self.t * 0.61)]
            )
        distance = np.linalg.norm(p - np.array(settings.router)) + np.linalg.norm(
            p - np.array(settings.receiver)
        )
        k = np.array(CARRIERS)
        base = 24 + 3 * np.cos(k * 0.18)
        # Geometric phase in a scaled illustrative room; no claim of a calibrated RF model.
        reflection = (
            0 if settings.scenario == "empty" else 6 * np.cos(distance * 38 + k * 0.11)
        )
        amp = np.maximum(0.1, base + reflection + self.rng.normal(0, 0.16, len(k)))
        packet = Packet(
            source="simulation",
            seq=self.seq,
            timestamp=self.t,
            rssi=-47,
            amplitude=amp.tolist(),
            subcarriers=CARRIERS,
        )
        return packet, p.tolist()


def parse_serial(line: bytes) -> Packet:
    if len(line) > 8192:
        raise ValueError("Oversized frame")
    d = json.loads(line)
    if d.get("type") != "csi" or d.get("version") != 1:
        raise ValueError("Unsupported frame")
    # Firmware deliberately emits non-HT, 20 MHz, LLTF-only frames.
    if (
        d.get("sig_mode") != 0
        or d.get("cwb") != 0
        or d.get("secondary_channel") != 0
        or d.get("layout") != "lltf-64"
    ):
        raise ValueError("Unsupported PHY layout")
    raw = d.get("iq", [])
    if len(raw) != 128 or any(type(v) is not int or not -128 <= v <= 127 for v in raw):
        raise ValueError("Invalid IQ bytes")
    z = np.array(raw[1::2], dtype=float) + 1j * np.array(raw[0::2], dtype=float)
    ix = np.array([k if k >= 0 else k + 64 for k in CARRIERS])
    # Always omit DC, guard carriers and first two complex bins (first_word_invalid).
    return Packet(
        source="hardware",
        seq=d["seq"],
        timestamp=d["timestamp_us"] / 1e6,
        rssi=d["rssi"],
        amplitude=np.abs(z[ix]).tolist(),
        phase=np.angle(z[ix]).tolist() if np.all(np.abs(z[ix]) > 0) else None,
        subcarriers=CARRIERS,
        channel=d["channel"],
        layout="nonht20-lltf-51",
    )
