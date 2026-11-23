import csv
import json
import os
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from .schema import Packet


class Recorder:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.id = None
        self.count = 0

    def start(self, metadata):
        if self.id:
            raise ValueError("Already recording")
        self.id = (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
        )
        self.count = 0
        self.json = (self.root / f"{self.id}.jsonl").open("w")
        self.csv = (self.root / f"{self.id}.csv").open("w", newline="")
        self.writer = csv.writer(self.csv)
        self.writer.writerow(
            [
                "session",
                "source",
                "seq",
                "timestamp",
                "label",
                "status",
                "score",
                "rssi",
                "amplitude_json",
                "phase_json",
                "subcarriers_json",
                "context_json",
            ]
        )
        self.json.write(json.dumps({"metadata": metadata, "session": self.id}) + "\n")
        return self.id

    def write(self, packet, label, result, context=None):
        if not self.id:
            return
        row = {
            "packet": packet.model_dump(),
            "label": label,
            "result": result,
            "context": context,
        }
        self.json.write(json.dumps(row, allow_nan=False) + "\n")
        self.writer.writerow(
            [
                self.id,
                packet.source,
                packet.seq,
                packet.timestamp,
                label,
                result["status"],
                result["score"],
                packet.rssi,
                json.dumps(packet.amplitude),
                json.dumps(packet.phase),
                json.dumps(packet.subcarriers),
                json.dumps(context),
            ]
        )
        self.count += 1
        if self.count % 20 == 0:
            self.json.flush()
            self.csv.flush()

    def stop(self):
        if self.id:
            for f in [self.json, self.csv]:
                f.flush()
                os.fsync(f.fileno())
                f.close()
        self.id = None

    def path(self, name, suffix="jsonl"):
        if not name or any(c not in "0123456789Tabcdef-" for c in name):
            raise ValueError("Invalid recording identifier")
        path = self.root / f"{name}.{suffix}"
        if not path.is_file():
            raise ValueError("Recording not found")
        return path


def read_recording(path, with_context=False):
    with path.open() as f:
        first = json.loads(next(f))
        if "metadata" not in first:
            raise ValueError("Missing session metadata")
        previous = None
        for line in f:
            row = json.loads(line)
            p = Packet.model_validate(row["packet"])
            if previous and (
                p.timestamp <= previous.timestamp
                or p.seq <= previous.seq
                or p.source != previous.source
            ):
                raise ValueError("Discontinuous recording")
            previous = p
            if row["label"] not in [
                "Unlabeled",
                "Empty Room",
                "Walking",
                "Other Movement",
            ]:
                raise ValueError("Invalid ground truth label")
            yield (
                (p, row["label"], row.get("context"))
                if with_context
                else (p, row["label"])
            )
