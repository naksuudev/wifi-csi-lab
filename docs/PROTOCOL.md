# Packet and API contract

Firmware serial line (IQ shortened here only; actual frames have exactly 128 values):

```json
{"type":"csi","version":1,"layout":"lltf-64","seq":0,"timestamp_us":1500000,"rssi":-48,"sig_mode":0,"cwb":0,"secondary_channel":0,"channel":6,"first_word_invalid":true,"iq":[3,4]}
```

`seq` increments for every firmware-eligible frame before queue insertion. It is not an 802.11 sequence number. `timestamp_us` is a 64-bit receiver boot clock from `esp_timer_get_time`, not wall-clock UTC. IQ bytes are signed integers in −128…127. Only the connected AP MAC is accepted; the MAC is not recorded. UART is 921600 8N1. The first invalid complex pairs are always omitted regardless of the boolean flag.

Packet model sent to clients: version, source (`hardware` or `simulation`), sequence, timestamp seconds, RSSI, amplitude, optional raw phase, active subcarrier indices and layout identifier. An outer mode identifies `simulation`, `hardware` or `replay`; replay never changes original source. Filtered values, score, status, quality, calibration and event state accompany the packet. `stale` must be checked before interpreting measurements. Buffered chart history remains visible on disconnection but is not current evidence.

## HTTP

All control routes use JSON. Interactive schemas: `/docs` on the backend.

| Route | Method | Purpose |
|---|---|---|
| `/api/state` | GET | Latest state, provenance, quality, events and metrics |
| `/api/ports` | GET | Enumerated serial devices |
| `/api/settings` | POST | Complete Settings object (fields have defaults) |
| `/api/mode` | POST | `mode` and optional enumerated `port` or recording ID |
| `/api/replay` | POST | Pause/resume the active historical stream |
| `/api/calibrate` | POST | Reset baseline |
| `/api/label` | POST | Explicit ground-truth `label` |
| `/api/record` | POST | `action`: start/stop, `consent`: true for start |
| `/api/recordings` | GET | Completed recording IDs and JSONL file sizes |
| `/api/recordings/{id}/{jsonl or csv}` | GET | Export a stopped trial |
| `/api/train` | POST | kind: rf/temporal, train_sessions, test_sessions |
| `/ws` | WebSocket | State at approximately 20 Hz |

Slow WebSocket consumers have a one-frame queue; old display frames are dropped, while acquisition processing and recording continue. Serial ingestion is bounded and nonblocking. Training uses a worker thread. There is one shared source/controller; simultaneous operators are not isolated.

## Missing-data behavior

Unknown during initial warm-up, calibration, low rate, heavy loss, weak signal or stale acquisition. Gaps over 0.5 s restart calibration. Serial corruption increments rejected count; no fake sample is emitted. Rebooted clocks stop recordings before resetting, preventing discontinuous sessions. Replay malformed data is surfaced as an acquisition error; source stays visibly replay. Intentional upstream layout filtering is excluded from sequence-loss estimates.
