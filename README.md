# FIELD / Wi-Fi CSI Lab

A camera-free **channel-motion research system**, with an ESP32 receiver, Python processing, and a live scientific dashboard. It reports **No Motion**, **Motion Detected**, or **Unknown**. It does **not** establish whether a room is occupied.

**Simulation is explicit everywhere. No measured accuracy is shipped.** RF performance, stationary presence, breathing, identification, location and occupant counting are not validated.

## Run without hardware

Requirements: Python 3.11–3.13, Node.js 22+, npm. Run commands from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e './backend[test]'
npm --prefix frontend ci
npm --prefix frontend run build
python scripts/serve.py --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The Python server serves both the compiled React app and the WebSocket API. On Windows, activate with `.venv\Scripts\Activate.ps1`; the other Python/npm commands are the same. The root `npm run dev` convenience script uses POSIX `.venv/bin/python`.

1. Start in **Simulator → Empty room**. Leave the scene still for five seconds while it calibrates.
2. Select **Walking**. Channel amplitude and heatmap change; motion follows the processed signals.
3. Return to **Empty room**. Allow the two-second window and hysteresis to settle.
4. Select **Manual** and drag in the room, or use the keyboard-accessible X/Y sliders. Select Router or Receiver to change placement; geometry changes stop any recording and restart calibration.
5. Choose an operator ground-truth label, confirm consent/network authorization, and record. Stop recording before export or replay.
6. In **Recordings**, download CSV/JSONL or replay the original observations. Pause/resume in the source toolbar; reconnect the session to restart it. Replay displays both replay mode and original hardware/simulation provenance.

The simulator runs at a nominal 20 Hz with a seeded noise generator. Its geometric reflection is an **illustrative approximation**, not an electromagnetic solver. An operator changing scenes is not automatically supplying ground truth: labels remain explicit.

### Frontend development

Run the backend on port 8000 as above; in a second terminal:

```bash
cd frontend
npm run dev
```

Vite proxies `/api` and `/ws` to the backend. No synthetic browser fallback is used: disconnecting the backend makes the UI show unavailable measurements and **Unknown**. The dashboard includes Recharts waveforms, a packet-derived canvas heatmap, health, events, calibration, capture/replay, and model evaluation.

## Hardware path

The included firmware targets **ESP32** (for example ESP32-DevKitC/WROOM-32) and **ESP32-S3** (for example ESP32-S3-DevKitC-1), using **ESP-IDF v5.4.4**. Support means code targets these documented APIs; see [validation status](docs/VALIDATION.md) for actual compile and bench-test evidence. Other CSI-capable Espressif chips may exist but are deliberately not enabled by this firmware.

You need:

- One authorized standard **2.4 GHz Wi-Fi router/AP** supporting 802.11b/g and legacy OFDM. Set a fixed channel and **20 MHz** width. Disable roaming/band steering for the test SSID where practical.
- One supported ESP32 development board and a USB data cable.
- A host running this backend, physically connected to the board's USB-to-UART port.
- A consented test room. Keep board/router orientation, furniture and antenna placement fixed during each trial.

There is no CSI router API requirement. The router sends ordinary Wi-Fi frames; the ESP32 radio exposes their CSI. A regular laptop Wi-Fi adapter is **not** treated as a CSI source.

### Wiring

Preferred: connect the development board's **USB-to-UART** connector to the host. On ESP32-S3 boards with two USB ports, use the UART bridge port for this configuration, not USB OTG. USB powers the board; no router wiring or GPIO wiring is needed.

If using an external **3.3 V logic** UART adapter: adapter RX → board UART0 TX, adapter TX → UART0 RX, and common GND. Consult your board schematic for pins (classic ESP32 commonly TX GPIO1/RX GPIO3; ESP32-S3 commonly TX GPIO43/RX GPIO44). Never apply 5 V to ESP32 GPIO. Power through the board's documented power input. Do not connect conflicting power sources.

### Install and flash ESP-IDF

Follow Espressif's OS-specific [ESP32 getting-started guide](https://docs.espressif.com/projects/esp-idf/en/v5.4.4/esp32/get-started/index.html) or [ESP32-S3 guide](https://docs.espressif.com/projects/esp-idf/en/v5.4.4/esp32s3/get-started/index.html). Linux/macOS example after installing vendor prerequisites:

```bash
git clone --branch v5.4.4 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf
./install.sh esp32,esp32s3
. ./export.sh
cd /path/to/wifi-csi-lab/firmware
idf.py set-target esp32s3  # use esp32 for a classic board
idf.py menuconfig
idf.py build
idf.py -p /dev/ttyUSB0 flash
idf.py -p /dev/ttyUSB0 -b 921600 monitor
```

In `menuconfig`, set **FIELD authorized Wi-Fi network → SSID/password**. Defaults enable **Component config → Wi-Fi → Wi-Fi CSI** and UART console at **921600 baud**. Network credentials are held in local, ignored `firmware/sdkconfig` and in the flashed firmware. Never commit sdkconfig, build artifacts, flash images, or credentials. Exit the monitor before opening the serial port in FIELD; only one process may own it.

On Linux, serial access may require membership in the device's serial group (usually `dialout`) and a fresh login. On Windows select the correct `COM` port. Confirm the USB bridge can sustain 921600 baud; a different baud requires changing **both** firmware configuration and the Python adapter.

### Capture

1. Start the backend and dashboard on the host connected to the board.
2. Select **ESP32 · Serial**, scan ports, select the board, then **Connect source**.
3. Firmware associates to the configured AP and sends ICMP echo requests to its gateway every 50 ms to encourage downlink packets. The gateway must respond; no deauthentication or packet injection is used.
4. The CSI callback accepts only the associated AP's source MAC and the supported PHY layout. A bounded queue hands samples to a lower-priority serial writer.
5. Wait for **at least 10 valid packets/s**, RSSI above −90 dBm and loss below 20%, then calibrate with a stable scene. The thresholds are engineering defaults requiring local validation.

Some routers reply at legacy DSSS rates, disable ICMP, or provide fewer usable CSI packets. Configure a lab SSID supporting legacy **OFDM**, verify channel width, and inspect actual rate. If the 20 Hz ping path cannot provide sufficient samples, the detector stays **Unknown**. Do not substitute RSSI or fabricate CSI. Lower thresholds only as part of a documented experiment.

### CSI contract and validity

Firmware calls `esp_wifi_set_csi_config`, `esp_wifi_set_csi_rx_cb` and `esp_wifi_set_csi(true)` after Wi-Fi initialization. It uses the documented legacy LLTF layout: non-HT, 20 MHz, **no secondary channel**, LLTF only, exactly **128 signed IQ bytes**. Other layouts are rejected at both firmware and backend boundaries.

Espressif stores **imaginary then real** for each complex value, ordered `0…31, −32…−1`. The parser always excludes the first two complex bins (covering `first_word_invalid`), DC and guard bins. It retains 51 bins in order `+2…+26, −26…−1`, including pilots. Amplitude is `sqrt(I²+Q²)` in arbitrary units. If any retained bin has zero amplitude, phase is omitted because its angle is undefined. Otherwise raw `atan2(imag,real)` phase is preserved in hardware JSONL/CSV for diagnostics, **not** used for detection: carrier/sampling offsets, packet timing and RF calibration make cross-packet phase unreliable without sanitization.

UART frames are newline-delimited JSON with `version`, `seq`, monotonic boot `timestamp_us`, `rssi`, PHY layout, channel and IQ. See [protocol details](docs/PROTOCOL.md). The backend validates shape, signed-byte bounds, finite numbers, layout, carrier identities and monotonicity. Boot logs are ignored. Sequence gaps measure losses **after the firmware's layout filter**, not all over-the-air packet loss. Board reboot stops recording and resets calibration.

Official sources checked for this implementation:

- [ESP32 CSI description, layout, configuration and callback guidance](https://docs.espressif.com/projects/esp-idf/en/v5.4.4/esp32/api-guides/wifi.html#wi-fi-channel-state-information)
- [ESP32-S3 CSI description and layout](https://docs.espressif.com/projects/esp-idf/en/v5.4.4/esp32s3/api-guides/wifi.html#wi-fi-channel-state-information)
- [ESP32 Wi-Fi API reference](https://docs.espressif.com/projects/esp-idf/en/v5.4.4/esp32/api-reference/network/esp_wifi.html)
- [Espressif CSI examples and research utilities](https://github.com/espressif/esp-csi)

## Signal processing

`processing.py` applies a time-aware first-order low-pass EWMA with a 0.1 s time constant. A two-second rolling window estimates each subcarrier's standard deviation divided by its mean; their median is the relative variation feature. The baseline is the median and scaled MAD of eligible calibration features, with a 0.002 noise floor. Default calibration lasts five seconds and needs at least 20 eligible features after warm-up.

Motion score is positive excess variation in robust baseline-scale units. It is **not a probability**. Activity intensity is a clipped relative display score (`min(100, 5 × score)`), not speed or energy in physical units. Default onset is 4 scale units; release is 55% of onset. A transition must persist for 350 ms. The confidence indicator is a heuristic quality/margin gate, not calibrated statistical confidence.

Low rate, weak RSSI, heavy loss or insufficient warm-up return **Unknown**. A gap longer than 0.5 s resets baseline. No packets for one second invalidate backend state; the browser also has a two-second connection watchdog. Changing carrier layout resets the processor. Missing values are not silently interpolated. Frames are sampled as received; the filter uses timestamps, but irregular sampling still limits interpretation.

Calibration assumes a stable environment. Moving during calibration can suppress later detection; the system cannot independently prove that a scene is empty. AGC changes, interference, fans, pets, doors and equipment can produce false alarms. No hardware-specific operating point has been established.

## Recording, labels and replay

Data stays under `data/` (override with `CSI_DATA_DIR`). One recording produces:

- **JSONL:** metadata header, then full validated packets, phase where available, operator labels, detector output, and per-frame experiment settings/person coordinates.
- **CSV:** session/source, sequence/time, label, state/score, RSSI, amplitude/phase/carrier/context arrays encoded as JSON cells. Use a CSV parser; do not split on commas manually.

Files flush every 20 packets and fsync on clean stop. A crash can lose the final buffered samples; incomplete or malformed recordings fail replay rather than being repaired silently. A source/geometry/seed change stops the active trial. Replays retain the original source, labels, observed timestamps and recorded context and recompute processing; starting a recording after the original baseline means a replay's warm-up can differ from saved original decisions. Exported `result` contains the original decisions.

Replaying is read-only and cannot itself be recorded as a new training trial. Reconnect simulation with the same seed for repeatable scripted observations. For exact interactive-trial reproduction use the recorded packets and per-frame context.

## Optional machine learning

The UI offers a Random Forest and a lightweight temporal-feature logistic classifier. The latter is not a deep neural network: it uses ordered quarter-window summaries to capture temporal changes.

Record real sessions with **Empty Room**, **Walking**, and **Other Movement** labels. Empty Room is **operator ground truth**, not a claim made by the motion detector. Label transitions and unlabeled windows are excluded. Each training/test split must include all three classes; assign whole independent recordings to disjoint splits. The tool rejects simulation, overlapping session IDs, missing classes and insufficient eligible 40-packet windows.

Features summarize amplitude, normalized temporal variation and differences; temporal features add four ordered window summaries. Windows are non-overlapping during training. Class weighting and fixed seeds support reproducibility. Models are fitted only on training data, then evaluated on untouched test sessions.

The dashboard displays per-class precision, recall, F1, support, confusion matrix and Empty Room false-positive rate **only after an actual evaluation**. FPR is the fraction of true-empty test windows predicted as either movement class. Evaluation artifacts are saved to `data/metrics.json` and `data/model.joblib`; models are used in the current backend process and not automatically unpickled at startup. Never load untrusted joblib files. Retrain after restart. Session separation alone does not prevent leakage between copied files or repeated dependent trials; the operator must collect independent sessions.

A trained classifier can emit experimental class probabilities on hardware observations. These are not calibrated occupancy probabilities. Cross-room, cross-day and cross-device generalization require independent experiments. See [experimental protocol](docs/EXPERIMENTS.md).

## Architecture and verification

```text
Router → ESP32 CSI callback → bounded queue → USB serial JSON
                                                   ↓
Seeded simulator ──────────────→ validated Packet → Processor → WebSocket
JSONL replay ──────────────────→                  ↘ Recorder     ↓
                                               ML windows   React dashboard
```

- `backend/csilab/schema.py`: validated contracts and settings.
- `sources.py`: seeded multipath approximation and strict hardware IQ adapter.
- `processing.py`: filtering, calibration, health and hysteresis.
- `recording.py`: CSV/JSONL, provenance and replay.
- `ml.py`: optional session-separated training/evaluation.
- `engine.py`: source lifecycle, processing and bounded streaming queues.
- `app.py`: FastAPI control routes, exports and WebSockets.
- `frontend/`: React, TypeScript, Tailwind CSS, Recharts, responsive dark console.
- `firmware/`: ESP-IDF project and menuconfig options.
- `.github/workflows/ci.yml`: Python tests, TypeScript/production build, ESP32/ESP32-S3 compile matrix.

```bash
pytest backend/tests -q
npm --prefix frontend run build
```

The tests validate software behavior with explicitly synthetic fixtures. Passing tests is **not** evidence of RF detection accuracy. See [validation status](docs/VALIDATION.md) for what was actually run.

## Privacy and operating scope

Use only on authorized networks with informed participant consent. CSI sensing can reveal activity patterns even without cameras; keep recordings private, limit access/retention and delete trials when no longer needed. No cloud analytics, camera, microphone, remote tracking or automated uploads are included.

Run on loopback by default. This is a single-operator research service with global acquisition/label controls, not a multi-tenant production service. Browser requests are same-origin guarded, but direct API clients are not authenticated. To expose it beyond a trusted local host, add authentication, TLS, authorization, CSRF protections appropriate to your deployment and retention controls. Do not expose the serial-control API directly to the public internet.
