import asyncio
import contextlib
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
import serial
from serial.tools import list_ports
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .schema import Settings, Label
from .sources import Simulator
from .recording import read_recording
from .ml import train

from .engine import Engine

ROOT = Path(os.getenv("CSI_DATA_DIR", "data")).resolve()

engine = Engine(ROOT)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(engine.run())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    engine.recorder.stop()
    if engine.serial:
        engine.serial.close()


app = FastAPI(title="FIELD / CSI Research API", lifespan=lifespan)


# Same-origin browser control. Run on loopback; remote deployments require authentication/TLS.
@app.middleware("http")
async def origin_guard(request, call_next):
    origin = request.headers.get("origin")
    if origin and origin.split("://")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "Cross-origin request denied"}, status_code=403)
    return await call_next(request)


@app.get("/api/state")
async def state():
    return engine.snapshot()


@app.get("/api/ports")
async def ports():
    return [
        {"device": p.device, "description": p.description}
        for p in list_ports.comports()
    ]


@app.post("/api/settings")
async def settings(s: Settings):
    async with engine.lock:
        changed_geometry = (
            s.router != engine.settings.router
            or s.receiver != engine.settings.receiver
            or s.seed != engine.settings.seed
        )
        engine.settings = s
        engine.processor.threshold = s.threshold
        engine.processor.seconds = s.calibration_seconds
        if changed_geometry:
            if engine.recorder.id:
                engine.recorder.stop()
            engine.sim = Simulator(s.seed)
            engine.reset()
            engine.event("Geometry or seed changed; recalibrating")
    return s


@app.post("/api/calibrate")
async def calibrate():
    async with engine.lock:
        engine.reset()
        engine.event("Baseline calibration started; keep room still")
    return {"ok": True}


class ModeRequest(BaseModel):
    mode: Literal["simulation", "hardware", "replay"]
    port: str | None = None
    recording: str | None = None


@app.post("/api/mode")
async def mode(req: ModeRequest):
    async with engine.lock:
        new_serial = None
        replay = None
        try:
            if req.mode == "hardware":
                if req.port not in [p.device for p in list_ports.comports()]:
                    raise ValueError("Select an enumerated serial device")
                new_serial = serial.Serial(req.port, 921600, timeout=0)
            if req.mode == "replay":
                replay = iter(
                    read_recording(
                        engine.recorder.path(req.recording), with_context=True
                    )
                )
                if req.recording == engine.recorder.id:
                    raise ValueError("Stop recording before replay")
                first = next(replay, None)
                if first is None:
                    raise ValueError("Recording has no packets")
        except (ValueError, OSError, KeyError, TypeError, StopIteration) as e:
            raise HTTPException(400, str(e))
        engine.recorder.stop()
        if engine.serial:
            engine.serial.close()
        if engine.replay:
            engine.replay.close()
        engine.serial = new_serial
        engine.serial_buffer = b""
        engine.mode = req.mode
        engine.replay = replay
        engine.replay_paused = False
        engine.replay_pause_started = None
        engine.replay_prev = None
        engine.replay_next = first if req.mode == "replay" else None
        engine.replay_due = time.monotonic()
        engine.sim = Simulator(engine.settings.seed)
        engine.reset()
        engine.event("Source changed to " + req.mode)
    return {"ok": True}


class ReplayRequest(BaseModel):
    action: Literal["pause", "resume"]


@app.post("/api/replay")
async def replay_control(req: ReplayRequest):
    async with engine.lock:
        if engine.mode != "replay" or engine.replay is None:
            raise HTTPException(400, "No active replay")
        if req.action == "pause" and not engine.replay_paused:
            engine.replay_paused = True
            engine.replay_pause_started = time.monotonic()
        elif req.action == "resume" and engine.replay_paused:
            engine.replay_due += time.monotonic() - engine.replay_pause_started
            engine.replay_paused = False
            engine.replay_pause_started = None
        engine.event("Replay " + req.action)
    return {"ok": True}


class LabelRequest(BaseModel):
    label: Label


@app.post("/api/label")
async def label(req: LabelRequest):
    engine.label = req.label
    engine.event("Ground truth: " + req.label)
    return {"ok": True}


class RecordRequest(BaseModel):
    action: Literal["start", "stop"]
    consent: bool = False


@app.post("/api/record")
async def record(req: RecordRequest):
    async with engine.lock:
        if req.action == "stop":
            engine.recorder.stop()
        else:
            if engine.mode == "replay":
                raise HTTPException(400, "Cannot re-record replay")
            if not req.consent:
                raise HTTPException(
                    400, "Participant consent and network authorization required"
                )
            try:
                engine.recorder.start(
                    {
                        "mode": engine.mode,
                        "settings": engine.settings.model_dump(),
                        "consent_confirmed": True,
                    }
                )
            except ValueError as e:
                raise HTTPException(409, str(e))
        engine.event("Recording " + req.action)
    return {"id": engine.recorder.id}


@app.get("/api/recordings")
async def recordings():
    return [
        {"id": p.stem, "bytes": p.stat().st_size}
        for p in sorted(ROOT.glob("*.jsonl"), reverse=True)
        if p.stem != engine.recorder.id
    ]


@app.get("/api/recordings/{name}/{fmt}")
async def download(name: str, fmt: Literal["jsonl", "csv"]):
    if name == engine.recorder.id:
        raise HTTPException(409, "Stop recording first")
    try:
        path = engine.recorder.path(name, fmt)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return FileResponse(path, filename=path.name)


class TrainRequest(BaseModel):
    kind: Literal["rf", "temporal"] = "rf"
    train_sessions: list[str] = Field(min_length=1)
    test_sessions: list[str] = Field(min_length=1)


@app.post("/api/train")
async def training(req: TrainRequest):
    if engine.training:
        raise HTTPException(409, "Training already running")
    if engine.recorder.id in req.train_sessions + req.test_sessions:
        raise HTTPException(400, "Stop recording first")
    engine.training = True
    try:
        report, model = await asyncio.to_thread(
            train,
            ROOT,
            req.train_sessions,
            req.test_sessions,
            req.kind,
            engine.recorder,
        )
        engine.metrics, engine.model, engine.model_kind = report, model, req.kind
        engine.model_window.clear()
        engine.event("Model evaluated on held-out real sessions")
        return report
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        engine.training = False


@app.websocket("/ws")
async def stream(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin.split("://")[-1] != ws.headers.get("host"):
        await ws.close(code=1008)
        return
    await ws.accept()
    queue = asyncio.Queue(maxsize=1)
    engine.clients.add(queue)
    try:
        while True:
            await ws.send_json(await queue.get())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        engine.clients.discard(queue)


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="dashboard")
