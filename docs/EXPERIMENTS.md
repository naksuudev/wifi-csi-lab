# Bench protocol and scientific limits

## Minimum trial design

1. Obtain network authorization and informed consent. Do not record bystanders without consent.
2. Fix the 2.4 GHz channel and 20 MHz bandwidth. Note router/board models, firmware version, traffic settings, antenna orientation, height, room dimensions, furniture, distance and day. Store these notes alongside the exported session IDs; simulated normalized geometry is not measured room location.
3. Confirm >10 eligible packets/s, RSSI >−90 dBm, <20% post-filter loss. Keep acquisition PHY/rate behavior stable. Compare with raw logs if unexpected transitions occur.
4. With a still scene, calibrate. Record at least three separate sessions per condition, ideally on different days: verified empty, a consented person walking, and other movements. Keep 'Unlabeled' during transitions. A practical starting length is 60–120 seconds per trial, with 10 seconds settling between conditions.
5. Test confounders independently: moving chair, door, fan, pet (if applicable), cochannel traffic, person outside the room, router load, sensor orientation and geometry changes.
6. Hold out entire sessions, days and eventually rooms. Do not duplicate recordings across splits. Keep a separate final test set for any threshold/model selection decisions.
7. Report sample counts, rejected packets, acquisition rate, class balance, exact setup, confidence intervals and per-session distributions in addition to the tool's window-level metrics. The current tool does not compute confidence intervals or automate trial design.
8. Compare empty vs moving traces and false-positive behavior at matched hardware and traffic conditions. Repeat geometry trials after recalibration. Do not report illustrative simulator results as RF validation.

## What is not established

- **Stationary presence:** static multipath and an unmoving person are confounded with the baseline. No Motion is never a vacancy decision.
- **Breathing/vital signs:** low-SNR micro-motion, phase offsets and movement contamination need dedicated validated methods and hardware. Raw phase here is diagnostic only.
- **Human specificity:** channel disturbance can come from nonhuman sources. The rule detector is not a human-identity classifier.
- **Identity/count/location:** a single link does not support reliable unique attribution, exact location or occupant count. The simulator's person coordinate is operator input, never a location estimate.
- **Generalization:** router rates, gain control, device placement, hardware family, rooms and days can alter CSI statistics. Good held-out results in one setup do not establish deployment performance.

## Comparison workflow

Record a calibrated empty trial, then an independently labeled walking trial. Export their CSV/JSONL and compare `variation`, per-bin amplitude variation and rate/loss distributions. The live heatmap rescales to the displayed window, with numeric endpoints shown. Do not compare color alone between trials; inspect raw amplitude units, exports and waveform axes. Fix acquisition quality before interpreting changes as motion.
