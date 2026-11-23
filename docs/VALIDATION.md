# Validation status

Checked 2026-11-23. No physical receiver or room was available.

| Layer | Evidence | Limit |
|---|---|---|
| Python | 22 pytest cases pass | Synthetic fixtures and local transport only |
| Simulator | Deterministic seed; still → walking → still yields No Motion → Motion Detected → No Motion | Illustrative signals, no RF accuracy claim |
| Serial | Real pyserial connection to POSIX pseudo-terminal, frame parsing and reboot recovery tested | No physical ESP32 connected |
| Streaming/API | FastAPI TestClient WebSocket, recording/export, replay/pause/resume, labels, origin checks tested | No remote-network load test |
| Models | RF and temporal classifier training/evaluation exercised with explicitly marked synthetic test fixtures in temporary directories | No real training dataset or measured accuracy is supplied |
| Frontend | TypeScript check and Vite production build pass | Managed browser relay failed to become ready; visual/interactive browser QA unverified |
| ESP32 | Full project compiled with official ESP-IDF v5.4.4 and Espressif toolchain | Not flashed or bench-tested |
| ESP32-S3 | Full project compiled with official ESP-IDF v5.4.4 and Espressif toolchain | Not flashed or bench-tested |
| GitHub CI | Workflow included for software and both firmware targets | Not executed remotely; repository creation/upload deferred |

Software tests cover signed IQ ordering, invalid first words, unsupported PHY layouts, malformed amplitudes, source provenance, deterministic simulation, motion transitions, hysteresis, missing/low-rate data, low RSSI, channel changes, recording round-trip, path validation, session split constraints, simulation rejection, model report structure, phase omission at zero magnitude and HTTP/WebSocket integration.

The production build reports a nonfatal bundle-size advisory (about 681 KB uncompressed JavaScript, about 202 KB gzip). Pytest reports a nonfatal Starlette/httpx TestClient deprecation warning. Neither is a detection metric.

Firmware compilation commands used separate build/config paths:

```bash
. /path/to/esp-idf-v5.4.4/export.sh
cd firmware
idf.py -B /tmp/csi-build-esp32 -D SDKCONFIG=/tmp/csi-sdkconfig-esp32 -D IDF_TARGET=esp32 build
idf.py -B /tmp/csi-build-esp32s3 -D SDKCONFIG=/tmp/csi-sdkconfig-esp32s3 -D IDF_TARGET=esp32s3 build
```

Both completed with `Project build complete`. Builds used empty credential defaults; no firmware images or local network credentials are committed. Configure and build your own board image.

Before relying on real measurements: flash the board, verify the exact IQ layout/rate on your AP, run separate consented trials, evaluate confounders and independently held-out recordings, and assess deployment-specific false alarms. Nothing here establishes reliable stationary presence, breathing, identity, counting or exact location.
