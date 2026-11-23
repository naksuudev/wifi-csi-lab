import asyncio
import contextlib
import time
from collections import deque
from .schema import Settings
from .sources import Simulator, parse_serial
from .processing import Processor
from .recording import Recorder
from .ml import features


class Engine:
    def __init__(self, root):
        self.settings = Settings()
        self.sim = Simulator()
        self.processor = Processor()
        self.recorder = Recorder(root)
        self.mode = "simulation"
        self.label = "Unlabeled"
        self.serial = None
        self.replay = None
        self.replay_prev = None
        self.replay_paused = False
        self.replay_pause_started = None
        self.latest = None
        self.clients = set()
        self.events = deque(maxlen=40)
        self.invalid = 0
        self.last_received = None
        self.error = None
        self.model = None
        self.model_kind = None
        self.model_window = deque(maxlen=40)
        self.training = False
        self.metrics = None
        self.lock = asyncio.Lock()

    def event(self, text):
        self.events.appendleft({"time": time.time(), "text": text, "mode": self.mode})

    def reset(self):
        self.processor = Processor(
            self.settings.calibration_seconds, self.settings.threshold
        )
        self.model_window.clear()
        self.latest = None
        self.last_received = None
        self.invalid = 0
        self.error = None

    def snapshot(self):
        stale = (
            self.error is not None
            or self.replay_paused
            or self.last_received is None
            or time.monotonic() - self.last_received > 1
        )
        result = dict(self.latest or {})
        if stale:
            result.update(
                status="Unknown", quality=False, intensity=0, confidence="low", rate=0
            )
            result.pop("prediction", None)
        return {
            "mode": self.mode,
            "replay_paused": self.replay_paused,
            "replay_active": self.replay is not None,
            "settings": self.settings.model_dump(),
            "label": self.label,
            "recording": self.recorder.id,
            "recorded_packets": self.recorder.count,
            "events": list(self.events),
            "invalid": self.invalid,
            "stale": stale,
            "error": self.error,
            "training": self.training,
            "metrics": self.metrics,
            **result,
        }

    async def run(self):
        while True:
            started = time.monotonic()
            async with self.lock:
                try:
                    p = None
                    person = list(self.settings.person)
                    if self.mode == "simulation":
                        p, person = self.sim.sample(self.settings)
                    elif self.mode == "hardware" and self.serial:
                        # Serial timeout is zero. Parse a bounded batch; never block the event loop.
                        self.serial_buffer += self.serial.read(
                            min(32768, self.serial.in_waiting)
                        )
                        if len(self.serial_buffer) > 65536:
                            self.serial_buffer = b""
                            self.invalid += 1
                        for _ in range(100):
                            if b"\n" not in self.serial_buffer:
                                break
                            line, self.serial_buffer = self.serial_buffer.split(
                                b"\n", 1
                            )
                            if not line.startswith(b"{"):
                                continue  # ESP-IDF boot logs
                            try:
                                candidate = parse_serial(line)
                                if (
                                    self.processor.prev
                                    and candidate.timestamp
                                    < self.processor.prev.timestamp
                                    and candidate.seq < self.processor.prev.seq
                                ):
                                    self.recorder.stop()
                                    self.reset()
                                    self.event(
                                        "Receiver restarted; recording stopped and baseline reset"
                                    )
                                self.accept(candidate, person)
                            except (ValueError, KeyError, TypeError):
                                self.invalid += 1
                    elif (
                        self.mode == "replay"
                        and self.replay is not None
                        and not self.replay_paused
                    ):
                        if self.replay_next is None:
                            try:
                                self.replay_next = next(self.replay)
                                delay = (
                                    0
                                    if self.replay_prev is None
                                    else max(
                                        0,
                                        self.replay_next[0].timestamp
                                        - self.replay_prev,
                                    )
                                )
                                self.replay_due = time.monotonic() + delay
                            except StopIteration:
                                self.replay = None
                                self.event("Replay complete")
                        if self.replay_next and time.monotonic() >= self.replay_due:
                            p, self.label, context = self.replay_next
                            if context:
                                self.settings = Settings.model_validate(
                                    context["settings"]
                                )
                                person = context.get("person", person)
                                self.processor.threshold = self.settings.threshold
                                self.processor.seconds = (
                                    self.settings.calibration_seconds
                                )
                            self.replay_prev = p.timestamp
                            self.replay_next = None
                    if p:
                        self.accept(p, person)
                except (ValueError, OSError, KeyError, TypeError) as e:
                    self.error = str(e)
                    if self.mode == "replay":
                        self.replay = None
                    self.event("Acquisition error: " + str(e))
                snap = self.snapshot()
            for queue in list(self.clients):
                if queue.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        queue.get_nowait()
                queue.put_nowait(snap)
            await asyncio.sleep(max(0.005, 0.05 - (time.monotonic() - started)))

    def accept(self, p, person):
        old = self.processor.state
        result = self.processor.update(p)
        if old != result["status"]:
            self.event(result["status"])
        self.last_received = time.monotonic()
        self.error = None
        self.recorder.write(
            p,
            self.label,
            result,
            {"settings": self.settings.model_dump(), "person": person},
        )
        prediction = None
        if self.model and p.source == "hardware" and result["quality"]:
            self.model_window.append(p.amplitude)
            if len(self.model_window) == 40:
                x = [features(self.model_window, self.model_kind == "temporal")]
                prediction = {
                    "label": str(self.model.predict(x)[0]),
                    "probability": float(self.model.predict_proba(x).max()),
                    "experimental": True,
                }
        else:
            self.model_window.clear()
        self.latest = {
            **result,
            "packet": p.model_dump(),
            "person": person,
            "prediction": prediction,
        }
