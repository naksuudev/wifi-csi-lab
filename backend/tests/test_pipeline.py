import json
import numpy as np
import pytest
from pydantic import ValidationError
from csilab.schema import Packet, Settings
from csilab.sources import Simulator, parse_serial, CARRIERS
from csilab.processing import Processor
from csilab.recording import Recorder, read_recording
from csilab.ml import train, features, session_windows


def packet(seq=1, t=0.05, **kwargs):
    return Packet(
        source="simulation",
        seq=seq,
        timestamp=t,
        rssi=-45,
        amplitude=[25.0] * 51,
        subcarriers=CARRIERS,
        **kwargs,
    )


def raw():
    return {
        "type": "csi",
        "version": 1,
        "layout": "lltf-64",
        "seq": 2,
        "timestamp_us": 1234567,
        "rssi": -45,
        "channel": 6,
        "sig_mode": 0,
        "cwb": 0,
        "secondary_channel": 0,
        "iq": [3, 4] * 64,
        "first_word_invalid": True,
    }


def test_serial_iq_layout_and_invalid_first_word():
    d = raw()
    d["iq"][:4] = [127] * 4
    p = parse_serial(json.dumps(d).encode())
    assert p.source == "hardware" and p.timestamp == 1.234567
    assert p.subcarriers == CARRIERS and len(p.amplitude) == 51
    assert np.allclose(p.amplitude, 5) and np.allclose(p.phase, np.arctan2(3, 4))


@pytest.mark.parametrize(
    "key,value",
    [
        ("version", 2),
        ("sig_mode", 1),
        ("cwb", 1),
        ("secondary_channel", 1),
        ("layout", "htltf"),
        ("iq", [1, 2]),
        ("iq", [128] * 128),
    ],
)
def test_serial_rejects_unknown_layouts_and_corruption(key, value):
    d = raw()
    d[key] = value
    with pytest.raises(ValueError):
        parse_serial(json.dumps(d).encode())


def test_packet_nonfinite_and_mapping_validation():
    d = packet().model_dump()
    d["amplitude"][0] = float("nan")
    with pytest.raises(ValidationError):
        Packet.model_validate(d)
    d = packet().model_dump()
    d["subcarriers"][1] = d["subcarriers"][0]
    with pytest.raises(ValidationError):
        Packet.model_validate(d)
    with pytest.raises(ValidationError):
        Settings(person=(float("nan"), 0.2))


def test_reproducible_simulation():
    a, b = Simulator(42), Simulator(42)
    for _ in range(50):
        assert a.sample(Settings(scenario="walking")) == b.sample(
            Settings(scenario="walking")
        )


def test_motion_and_recovery_with_hysteresis():
    sim, proc = Simulator(), Processor()
    s = Settings()
    for _ in range(180):
        r = proc.update(sim.sample(s)[0])
    assert r["status"] == "No Motion" and r["calibrated"]
    s.scenario = "walking"
    for _ in range(80):
        r = proc.update(sim.sample(s)[0])
    assert r["status"] == "Motion Detected" and r["intensity"] > 30
    s.scenario = "empty"
    for _ in range(100):
        r = proc.update(sim.sample(s)[0])
    assert r["status"] == "No Motion"


def test_dropout_resets_baseline_and_rejects_backwards_clock():
    proc = Processor()
    for i in range(1, 150):
        r = proc.update(packet(i, i * 0.05))
    assert r["calibrated"]
    r = proc.update(packet(170, 9))
    assert r["status"] == "Unknown" and not r["calibrated"]
    with pytest.raises(ValueError):
        proc.update(packet(171, 8))


def test_low_rate_low_rssi_and_loss_are_unknown():
    proc = Processor()
    for i in range(1, 80):
        r = proc.update(packet(i, i * 0.2))
    assert not r["quality"] and r["status"] == "Unknown"
    proc = Processor()
    for i in range(1, 150):
        r = proc.update(packet(i, i * 0.05))
    for i in range(150, 180):
        r = proc.update(packet(i * 2, i * 0.05))
    assert r["loss"] > 0.2 and r["status"] == "Unknown"
    p = packet(361, 9)
    p.rssi = -100
    assert proc.update(p)["status"] == "Unknown"


def test_recording_round_trip(tmp_path):
    rec = Recorder(tmp_path)
    sid = rec.start({"mode": "simulation", "settings": Settings().model_dump()})
    p = packet()
    rec.write(p, "Walking", {"status": "Unknown", "score": 0})
    rec.stop()
    rows = list(read_recording(rec.path(sid)))
    assert rows == [(p, "Walking")]
    assert "simulation" in rec.path(sid, "csv").read_text()
    with pytest.raises(ValueError):
        rec.path("../etc/passwd")


def test_ml_forbids_overlap_and_simulation(tmp_path):
    rec = Recorder(tmp_path)
    sid = rec.start({})
    for i in range(40):
        rec.write(packet(i, i * 0.05), "Walking", {"status": "Unknown", "score": 0})
    rec.stop()
    with pytest.raises(ValueError, match="disjoint"):
        train(tmp_path, [sid], [sid], "rf", rec)
    with pytest.raises(ValueError, match="real hardware"):
        list(session_windows(rec.path(sid), False))


def test_temporal_features_are_finite_and_order_sensitive():
    x = np.array([np.ones(51) * (20 + i * 0.2) for i in range(40)])
    a = features(x, True)
    b = features(x[::-1], True)
    assert len(a) == 17 and np.isfinite(a).all() and a != b


@pytest.mark.parametrize("kind", ["rf", "temporal"])
def test_model_training_contract_with_explicit_test_fixtures(tmp_path, kind):
    """Synthetic protocol fixtures ONLY, never bundled as real measurements or metrics."""
    rec = Recorder(tmp_path)
    ids = []
    rng = np.random.default_rng(10)
    for session in range(2):
        sid = rec.start({"synthetic_unit_test_fixture": True})
        ids.append(sid)
        for i in range(240):
            label = ["Empty Room", "Walking", "Other Movement"][i // 80]
            p = packet(i, i * 0.05)
            p.source = "hardware"
            p.amplitude = (25 + rng.normal(0, [0.1, 3, 1][i // 80], 51)).tolist()
            rec.write(p, label, {"status": "Unknown", "score": 0})
        rec.stop()
    report, model = train(tmp_path, [ids[0]], [ids[1]], kind, rec)
    assert report["train_windows"] == 6 and report["test_windows"] == 6
    assert sum(map(sum, report["confusion_matrix"])) == 6
    assert 0 <= report["false_positive_rate"] <= 1
    assert len(model.predict([features(np.ones((40, 51)), kind == "temporal")])) == 1


def test_channel_change_resets_calibration():
    proc = Processor()
    for i in range(1, 150):
        p = packet(i, i * 0.05)
        p.channel = 6
        result = proc.update(p)
    assert result["calibrated"]
    p = packet(151, 7.55)
    p.channel = 11
    assert proc.update(p)["status"] == "Unknown"


def test_zero_magnitude_omits_undefined_phase():
    d = raw()
    d["iq"] = [0] * 128
    assert parse_serial(json.dumps(d).encode()).phase is None
