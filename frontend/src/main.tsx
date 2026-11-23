import React, { useState, useEffect, useRef, useMemo } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Radio,
  Waves,
  Settings2,
  CircleHelp,
  FlaskConical,
  Database,
  Play,
  Square,
  Download,
  RotateCcw,
  Wifi,
  ArrowUpRight,
  Circle,
  Check,
  AlertTriangle,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import "./style.css";
import type { Settings, State, Sample } from "./types";
import { api, fmt } from "./api";
import { Heatmap, PanelTitle } from "./components";
function App() {
  const [s, setS] = useState<State | null>(null),
    [connected, setConnected] = useState(false),
    [tab, setTab] = useState("Live workspace"),
    [history, setHistory] = useState<Sample[]>([]),
    [heat, setHeat] = useState<number[][]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [consent, setConsent] = useState(false),
    [sessions, setSessions] = useState<{ id: string; bytes: number }[]>([]),
    [selected, setSelected] = useState(""),
    [ports, setPorts] = useState<{ device: string; description: string }[]>([]),
    [port, setPort] = useState(""),
    [source, setSource] = useState("simulation"),
    [trainIds, setTrainIds] = useState<string[]>([]),
    [testIds, setTestIds] = useState<string[]>([]),
    [kind, setKind] = useState("rf"),
    [moving, setMoving] = useState<"person" | "router" | "receiver">("person");
  const heatBounds = useMemo(() => {
    const a = heat.flat();
    const low = a.length ? Math.floor(Math.min(...a)) : 0;
    return [low, a.length ? Math.max(low + 1, Math.ceil(Math.max(...a))) : 40];
  }, [heat]);
  const last = useRef(""),
    latest = useRef<State | null>(null),
    lastMessage = useRef(0),
    lastDrag = useRef(0);
  useEffect(() => {
    let ws: WebSocket;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    function connect() {
      ws = new WebSocket(
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`,
      );
      ws.onopen = () => {
        lastMessage.current = Date.now();
        setConnected(true);
      };
      ws.onmessage = (e) => {
        lastMessage.current = Date.now();
        setConnected(true);
        const data: State = JSON.parse(e.data);
        latest.current = data;
        setS(data);
        const key = `${data.mode}-${data.packet?.source}-${data.packet?.seq}`;
        if (data.packet && key !== last.current && !data.stale) {
          last.current = key;
          const a = data.filtered || data.packet.amplitude;
          setHistory((h) =>
            [
              ...h,
              {
                t: data.packet!.timestamp,
                a: a[5],
                b: a[23],
                c: a[40],
                score: data.score || 0,
              },
            ].slice(-120),
          );
          setHeat((h) => [...h, a].slice(-120));
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (!stopped) timer = setTimeout(connect, 1500);
      };
      ws.onerror = () => ws.close();
    }
    connect();
    const watchdog = setInterval(() => {
      if (Date.now() - lastMessage.current > 2000) setConnected(false);
    }, 1000);
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearInterval(watchdog);
      ws.close();
    };
  }, []);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const refresh = async () => {
    const [r, p] = await Promise.all([api("recordings"), api("ports")]);
    setSessions(r);
    setPorts(p);
  };
  useEffect(() => {
    run(refresh);
  }, []);
  const update = (patch: Partial<Settings>) => {
    if (latest.current)
      run(() => api("settings", { ...latest.current!.settings, ...patch }));
  };
  const changeSource = () =>
    run(async () => {
      await api("mode", { mode: source, port, recording: selected });
      setHistory([]);
      setHeat([]);
      last.current = "";
      await refresh();
    });
  const active = connected && !s?.stale,
    status = active ? s?.status || "Unknown" : "Unknown",
    sim = s?.mode === "simulation";
  const roomPoint = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!sim || !s) return;
    if (e.type === "pointermove" && Date.now() - lastDrag.current < 100) return;
    lastDrag.current = Date.now();
    const r = e.currentTarget.getBoundingClientRect();
    const point = [
      Math.max(0.04, Math.min(0.96, (e.clientX - r.left) / r.width)),
      Math.max(0.04, Math.min(0.96, (e.clientY - r.top) / r.height)),
    ];
    update(
      moving === "person"
        ? { person: point, scenario: "manual" }
        : { [moving]: point },
    );
  };
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <Waves size={30} />
          <span>
            FIELD<span className="brand-dot">.</span>
          </span>
        </div>
        <div className="brand-caption">WIRELESS SENSING LAB</div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {[
            ["Live workspace", Activity],
            ["Recordings", Database],
            ["Model evaluation", FlaskConical],
            ["Research notes", CircleHelp],
          ].map(([name, Icon]) => (
            <button
              key={String(name)}
              title={String(name)}
              className={tab === name ? "nav active" : "nav"}
              onClick={() => {
                setTab(String(name));
                if (name === "Recordings" || name === "Model evaluation")
                  run(refresh);
              }}
            >
              {React.createElement(Icon as typeof Activity, { size: 18 })}
              <span>{String(name)}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="mini-wave">▁ ▂ ▅ ▃ ▇ ▂ ▄ ▆ ▁ ▃</div>
          <h3>Sense the unseen.</h3>
          <p>
            Channel dynamics.
            <br />
            Measured, not assumed.
          </p>
          <div className="version">
            RESEARCH BUILD <span>v0.1.0</span>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <div className="breadcrumb">
            Laboratory <span>/</span> {tab}
          </div>
          <div className="connection">
            <i className={connected ? "dot green" : "dot"} />
            {connected ? "Backend connected" : "Backend disconnected"}
            <span className="divider" />
            <span className="mono">LOCAL SESSION</span>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                RF SENSING / CHANNEL STATE INFORMATION
              </div>
              <h1>
                {tab === "Live workspace" ? "Observe the invisible." : tab}
              </h1>
              <p>
                {tab === "Live workspace"
                  ? "A live view of movement through the wireless channel."
                  : "Controlled experiments. Traceable evidence."}
              </p>
            </div>
            <div className="source-badge">
              <FlaskConical size={17} />
              {s?.mode === "hardware"
                ? "HARDWARE · ESP32"
                : s?.mode === "replay"
                  ? `REPLAY · ${s.packet?.source?.toUpperCase() || "WAITING"}`
                  : "SIMULATION MODE"}
            </div>
          </div>
          <div className="notice">
            <CircleHelp size={17} />
            <span>
              {sim
                ? "Illustrative multipath simulation. Signals and detections are synthetic; they are not evidence of real-world accuracy."
                : "Motion sensing is experimental. No motion does not mean an empty room. Use only with consent on authorized networks."}
            </span>
            <button onClick={() => setTab("Research notes")}>
              Read limitations <ArrowUpRight size={14} />
            </button>
          </div>
          {error && (
            <div role="alert" className="error">
              <AlertTriangle size={18} />
              {error}
              <button onClick={() => setError("")}>Dismiss</button>
            </div>
          )}
          {!connected && (
            <div role="status" className="error">
              Waiting for the Python backend. Measurements are unavailable until
              connected.
            </div>
          )}
          {s?.error && <div className="error">Acquisition: {s.error}</div>}
          {tab === "Live workspace" && (
            <>
              <div className="toolbar">
                <div className="toolbar-title">
                  <Radio size={18} />
                  <strong>Signal source</strong>
                </div>
                <select
                  aria-label="Data source"
                  value={source}
                  onChange={(e) => setSource(e.target.value)}
                >
                  <option value="simulation">Simulator</option>
                  <option value="hardware">ESP32 · Serial</option>
                  <option value="replay">Session replay</option>
                </select>
                {source === "hardware" && (
                  <>
                    <select
                      aria-label="Serial port"
                      value={port}
                      onChange={(e) => setPort(e.target.value)}
                    >
                      <option value="">Select device</option>
                      {ports.map((p) => (
                        <option key={p.device} value={p.device}>
                          {p.device}
                        </option>
                      ))}
                    </select>
                    <button onClick={() => run(refresh)}>Scan ports</button>
                  </>
                )}
                {source === "replay" && (
                  <select
                    aria-label="Replay session"
                    value={selected}
                    onChange={(e) => setSelected(e.target.value)}
                  >
                    <option value="">Choose recording</option>
                    {sessions.map((x) => (
                      <option key={x.id}>{x.id}</option>
                    ))}
                  </select>
                )}
                <button disabled={busy || !connected} onClick={changeSource}>
                  Connect source
                </button>
                {s?.mode === "replay" && (
                  <button
                    disabled={busy || !s.replay_active}
                    onClick={() =>
                      run(() =>
                        api("replay", {
                          action: s.replay_paused ? "resume" : "pause",
                        }),
                      )
                    }
                  >
                    {!s.replay_active
                      ? "Replay complete"
                      : s.replay_paused
                        ? "Resume replay"
                        : "Pause replay"}
                  </button>
                )}
                <span className="toolbar-spacer" />
                <span className="mono subtle">
                  {s?.mode === "replay" ? "REPLAY CLOCK" : "LIVE ACQUISITION"}
                </span>
                <i className={active ? "dot green" : "dot"} />
              </div>
              <div className="stat-grid">
                <div className="stat">
                  <div className="stat-label">
                    MOTION STATE <Activity size={16} />
                  </div>
                  <div
                    className={
                      "status " +
                      (status === "Motion Detected"
                        ? "motion"
                        : status === "Unknown"
                          ? "unknown"
                          : "")
                    }
                  >
                    <i className="status-dot" />
                    {status}
                  </div>
                  <p>
                    {s?.calibrated
                      ? "Channel disturbance · no occupancy inference"
                      : "Calibrating baseline · keep scene still"}
                  </p>
                </div>
                <div className="stat">
                  <div className="stat-label">
                    RELATIVE ACTIVITY <Waves size={16} />
                  </div>
                  <div className="stat-number">
                    {active ? fmt(s?.intensity, 0) : "—"}
                    <small>/ 100</small>
                  </div>
                  <div className="meter">
                    <span
                      style={{ width: `${active ? s?.intensity || 0 : 0}%` }}
                    />
                  </div>
                </div>
                <div className="stat">
                  <div className="stat-label">
                    OBSERVED SAMPLE RATE <Radio size={16} />
                  </div>
                  <div className="stat-number">
                    {active ? fmt(s?.rate) : "—"}
                    <small>Hz</small>
                  </div>
                  <p>
                    {active && s?.quality
                      ? "Within processing quality gates"
                      : "Waiting for sufficient valid samples"}
                  </p>
                </div>
                <div className="stat">
                  <div className="stat-label">
                    PACKET QUALITY <Wifi size={16} />
                  </div>
                  <div className="stat-number">
                    {active ? fmt((1 - (s?.loss || 0)) * 100, 1) : "—"}
                    <small>% retained</small>
                  </div>
                  <p>
                    {active
                      ? `${s?.packet?.rssi} dBm RSSI · ${s?.invalid} rejected`
                      : "No current observations"}
                  </p>
                </div>
              </div>
              <div className="main-grid">
                <section className="panel">
                  <PanelTitle
                    title="Channel amplitude"
                    sub="Filtered CSI · representative active subcarriers"
                    extra={
                      <span className="live-label">
                        {active ? "● STREAMING" : "○ WAITING"}
                      </span>
                    }
                  />
                  <div className="chart-legend">
                    <span>
                      <i style={{ background: "#6ee7ba" }} />
                      bin 7
                    </span>
                    <span>
                      <i style={{ background: "#59a8ed" }} />
                      bin 25
                    </span>
                    <span>
                      <i style={{ background: "#a78bfa" }} />
                      bin −11
                    </span>
                    <span className="mono">ARBITRARY UNITS</span>
                  </div>
                  <div className="chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={history}
                        margin={{ top: 8, right: 20, bottom: 6, left: -12 }}
                      >
                        <CartesianGrid
                          stroke="#202a38"
                          strokeDasharray="3 5"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="t"
                          tickFormatter={(v) => `${Number(v).toFixed(0)}s`}
                          minTickGap={50}
                          tick={{ fill: "#7c8ca1", fontSize: 12 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          domain={["auto", "auto"]}
                          tick={{ fill: "#7c8ca1", fontSize: 12 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          contentStyle={{
                            background: "#111c29",
                            border: "1px solid #314155",
                            borderRadius: 8,
                          }}
                          labelFormatter={(v) => `${Number(v).toFixed(2)} s`}
                        />
                        {[
                          ["a", "#6ee7ba"],
                          ["b", "#59a8ed"],
                          ["c", "#a78bfa"],
                        ].map(([key, color]) => (
                          <Line
                            key={key}
                            type="linear"
                            dataKey={key}
                            stroke={color}
                            dot={false}
                            strokeWidth={1.5}
                            isAnimationActive={false}
                          />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="panel-foot">
                    <span>Time since source start</span>
                    <span>
                      {s?.packet?.subcarriers.length || "—"} active bins ·
                      amplitude detection
                    </span>
                  </div>
                </section>
                <section className="panel room-panel">
                  <PanelTitle
                    title="Room experiment"
                    sub="Illustrative geometry · normalized coordinates"
                    extra={<span className="tag">2D SANDBOX</span>}
                  />
                  <div className="room-wrap">
                    <svg
                      className="room"
                      viewBox="0 0 400 250"
                      preserveAspectRatio="none"
                      role="img"
                      aria-label="Room simulator: click to position selected object; sliders also available"
                      onPointerDown={(e) => {
                        e.currentTarget.setPointerCapture(e.pointerId);
                        roomPoint(e);
                      }}
                      onPointerMove={(e) => {
                        if (e.buttons === 1) roomPoint(e);
                      }}
                    >
                      <defs>
                        <pattern
                          id="grid"
                          width="25"
                          height="25"
                          patternUnits="userSpaceOnUse"
                        >
                          <path
                            d="M25 0 L0 0 0 25"
                            fill="none"
                            stroke="#1c2d36"
                            strokeWidth=".7"
                          />
                        </pattern>
                        <radialGradient id="rf">
                          <stop
                            offset="0"
                            stopColor="#61d5b1"
                            stopOpacity=".12"
                          />
                          <stop
                            offset="1"
                            stopColor="#61d5b1"
                            stopOpacity="0"
                          />
                        </radialGradient>
                      </defs>
                      <rect width="400" height="250" fill="url(#grid)" />
                      <rect
                        x="10"
                        y="10"
                        width="380"
                        height="230"
                        rx="4"
                        fill="none"
                        stroke="#344650"
                      />
                      {s && (
                        <>
                          <circle
                            cx={s.settings.router[0] * 400}
                            cy={s.settings.router[1] * 250}
                            r="160"
                            fill="url(#rf)"
                          />
                          {[35, 65, 95, 125].map((r) => (
                            <circle
                              key={r}
                              cx={s.settings.router[0] * 400}
                              cy={s.settings.router[1] * 250}
                              r={r}
                              fill="none"
                              stroke="#63c9ac"
                              strokeOpacity=".12"
                            />
                          ))}
                          <path
                            d={`M${s.settings.router[0] * 400},${s.settings.router[1] * 250} L${s.settings.receiver[0] * 400},${s.settings.receiver[1] * 250}`}
                            stroke="#526a72"
                            strokeDasharray="5 5"
                          />
                          {s.settings.scenario !== "empty" && (
                            <path
                              d={`M${s.settings.router[0] * 400},${s.settings.router[1] * 250} L${(s.person || s.settings.person)[0] * 400},${(s.person || s.settings.person)[1] * 250} L${s.settings.receiver[0] * 400},${s.settings.receiver[1] * 250}`}
                              fill="none"
                              stroke="#e5bb73"
                              strokeOpacity=".6"
                              strokeDasharray="4 5"
                            />
                          )}
                          {(["router", "receiver"] as const).map((key, i) => (
                            <g
                              key={key}
                              transform={`translate(${s.settings[key][0] * 400},${s.settings[key][1] * 250})`}
                            >
                              <rect
                                x="-15"
                                y="-13"
                                width="30"
                                height="26"
                                rx="6"
                                fill="#182f32"
                                stroke="#6ee7ba"
                              />
                              <path
                                d="M-8 -3 Q0 -10 8 -3 M-4 1 Q0 -3 4 1"
                                fill="none"
                                stroke="#6ee7ba"
                              />
                              <circle cy="5" r="1.5" fill="#6ee7ba" />
                              <text
                                y="30"
                                textAnchor="middle"
                                fill="#a7b8bd"
                                fontSize="12"
                              >
                                {i ? "RX" : "TX"}
                              </text>
                            </g>
                          ))}
                          {s.settings.scenario !== "empty" && (
                            <g
                              transform={`translate(${(s.person || s.settings.person)[0] * 400},${(s.person || s.settings.person)[1] * 250})`}
                            >
                              <circle
                                r="18"
                                fill="#e5bb73"
                                fillOpacity=".1"
                                stroke="#e5bb73"
                                strokeOpacity=".4"
                              />
                              <circle cy="-5" r="4" fill="#e5bb73" />
                              <path
                                d="M-7 9 Q-7 -1 0 -1 Q7 -1 7 9"
                                fill="#e5bb73"
                              />
                            </g>
                          )}
                        </>
                      )}
                    </svg>
                    <div className="room-caption">
                      {sim
                        ? "Click or drag to position · illustrative paths"
                        : "Geometry preview · not inferred from CSI"}
                    </div>
                  </div>
                  <div className="room-controls">
                    <div className="segmented">
                      {[
                        ["empty", "Empty room"],
                        ["walking", "Walking"],
                        ["manual", "Manual"],
                      ].map(([v, t]) => (
                        <button
                          key={v}
                          disabled={!sim || !connected}
                          className={
                            s?.settings.scenario === v ? "selected" : ""
                          }
                          onClick={() => update({ scenario: v })}
                        >
                          {t}
                        </button>
                      ))}
                    </div>
                    <div className="position-controls">
                      <label>
                        Move
                        <select
                          value={moving}
                          onChange={(e) =>
                            setMoving(e.target.value as typeof moving)
                          }
                        >
                          <option value="person">Person</option>
                          <option value="router">Router</option>
                          <option value="receiver">Receiver</option>
                        </select>
                      </label>
                      {["x", "y"].map((axis, i) => (
                        <label key={axis}>
                          {axis.toUpperCase()}
                          <input
                            aria-label={`${moving} ${axis}`}
                            type="range"
                            min=".04"
                            max=".96"
                            step=".01"
                            disabled={!sim || !s}
                            value={s ? s.settings[moving][i] : 0.5}
                            onChange={(e) => {
                              const p = [...s!.settings[moving]];
                              p[i] = +e.target.value;
                              update(
                                moving === "person"
                                  ? { person: p, scenario: "manual" }
                                  : { [moving]: p },
                              );
                            }}
                          />
                        </label>
                      ))}
                    </div>
                  </div>
                </section>
                <section className="panel">
                  <PanelTitle
                    title="Subcarrier spectrum"
                    sub="51 active bins · color scale adapts to visible window"
                    extra={
                      <div className="heat-legend">
                        <span>{heatBounds[0]}</span>
                        <i />
                        <span>{heatBounds[1]} AU</span>
                      </div>
                    }
                  />
                  <div className="heat-area">
                    <div className="heat-y">
                      <span>bin +2</span>
                      <span>
                        Active
                        <br />
                        bins
                      </span>
                      <span>bin −1</span>
                    </div>
                    <Heatmap history={heat} bounds={heatBounds} />
                  </div>
                  <div className="panel-foot">
                    <span>Older observations</span>
                    <span>Most recent · {active ? "live" : "paused"}</span>
                  </div>
                </section>
                <section className="panel events">
                  <PanelTitle
                    title="Event timeline"
                    sub="State transitions & experiment actions"
                    extra={
                      <span className="tag">
                        {s?.events.length || 0} EVENTS
                      </span>
                    }
                  />
                  <div className="event-list">
                    {!s?.events.length ? (
                      <p className="empty">
                        Events appear as the detector calibrates.
                      </p>
                    ) : (
                      s.events.slice(0, 10).map((e, i) => (
                        <div className="event" key={e.time + "-" + i}>
                          <div className="event-mark">
                            <Circle size={9} />
                          </div>
                          <div>
                            <strong>{e.text}</strong>
                            <span>{e.mode.toUpperCase()}</span>
                          </div>
                          <time>
                            {new Date(e.time * 1000).toLocaleTimeString([], {
                              hour12: false,
                            })}
                          </time>
                        </div>
                      ))
                    )}
                  </div>
                </section>
              </div>
              <div className="bottom-grid">
                <section className="panel">
                  <PanelTitle
                    title="Baseline & detection"
                    sub="Calibrate with a stable scene before every trial."
                    extra={<Settings2 size={18} />}
                  />
                  <div className="setting-row">
                    <label>
                      Threshold
                      <strong>{s?.settings.threshold.toFixed(1)} σ</strong>
                      <input
                        aria-label="Detection threshold"
                        type="range"
                        min="2"
                        max="15"
                        step=".5"
                        value={s?.settings.threshold || 4}
                        onChange={(e) => update({ threshold: +e.target.value })}
                      />
                    </label>
                    <label>
                      Calibration duration
                      <select
                        aria-label="Calibration duration"
                        value={s?.settings.calibration_seconds || 5}
                        onChange={(e) =>
                          update({ calibration_seconds: +e.target.value })
                        }
                      >
                        {[3, 5, 10, 20, 30].map((x) => (
                          <option key={x} value={x}>
                            {x} seconds
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Simulation seed
                      <input
                        aria-label="Simulation seed"
                        type="number"
                        min="0"
                        max="4294967295"
                        value={s?.settings.seed ?? 42}
                        onChange={(e) => update({ seed: +e.target.value })}
                      />
                    </label>
                  </div>
                  <div className="calibrate-foot">
                    <span>
                      {s?.calibrated ? (
                        <>
                          <Check size={14} /> Baseline ready
                        </>
                      ) : (
                        <>
                          Baseline acquisition{" "}
                          {fmt((s?.calibration_progress || 0) * 100, 0)}%
                        </>
                      )}
                    </span>
                    <button
                      disabled={busy || !connected}
                      onClick={() => run(() => api("calibrate", {}))}
                    >
                      <RotateCcw size={15} /> Recalibrate
                    </button>
                  </div>
                </section>
                <section className="panel capture">
                  <PanelTitle
                    title="Capture a trial"
                    sub="Timestamped CSI with operator-provided ground truth."
                    extra={<Database size={18} />}
                  />
                  <div className="record-row">
                    <label>
                      Ground truth
                      <select
                        value={s?.label || "Unlabeled"}
                        onChange={(e) =>
                          run(() => api("label", { label: e.target.value }))
                        }
                      >
                        {[
                          "Unlabeled",
                          "Empty Room",
                          "Walking",
                          "Other Movement",
                        ].map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                    </label>
                    <button
                      className={s?.recording ? "danger" : "primary"}
                      disabled={
                        busy ||
                        !connected ||
                        (!s?.recording && !consent) ||
                        s?.mode === "replay"
                      }
                      onClick={() =>
                        run(async () => {
                          await api("record", {
                            action: s?.recording ? "stop" : "start",
                            consent,
                          });
                          await refresh();
                        })
                      }
                    >
                      {s?.recording ? (
                        <Square size={15} />
                      ) : (
                        <Circle size={15} />
                      )}{" "}
                      {s?.recording ? "Stop recording" : "Record trial"}
                    </button>
                  </div>
                  <label className="consent">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                    />{" "}
                    I have participant consent and network authorization.
                  </label>
                  <p className="subtle">
                    {s?.recording
                      ? `${s.recorded_packets} packets captured · ${s.mode}`
                      : "Files stay on the backend host. Export JSONL or CSV in Recordings."}
                  </p>
                </section>
              </div>
              {s?.prediction && (
                <div className="notice">
                  Experimental classifier: {s.prediction.label} · probability{" "}
                  {fmt(s.prediction.probability * 100, 1)}%. Empty Room
                  predictions are not proof of vacancy.
                </div>
              )}
            </>
          )}
          {tab === "Recordings" && (
            <section className="panel full-panel">
              <PanelTitle
                title="Recorded sessions"
                sub="JSONL preserves CSI, labels, source provenance and trial settings."
                extra={
                  <button onClick={() => run(refresh)}>
                    <RotateCcw size={15} />
                    Refresh
                  </button>
                }
              />
              {!sessions.length ? (
                <div className="empty large">
                  <Database size={36} />
                  <h3>No completed recordings</h3>
                  <p>
                    Capture a trial in the live workspace, then stop to export
                    or replay it.
                  </p>
                </div>
              ) : (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Session</th>
                        <th>File size</th>
                        <th>Export</th>
                        <th>Replay</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sessions.map((x) => (
                        <tr key={x.id}>
                          <td className="mono">{x.id}</td>
                          <td>{(x.bytes / 1024).toFixed(1)} KB</td>
                          <td>
                            <a href={`/api/recordings/${x.id}/jsonl`}>
                              <Download size={14} />
                              JSONL
                            </a>{" "}
                            <a href={`/api/recordings/${x.id}/csv`}>CSV</a>
                          </td>
                          <td>
                            <button
                              onClick={() =>
                                run(async () => {
                                  await api("mode", {
                                    mode: "replay",
                                    recording: x.id,
                                  });
                                  setSource("replay");
                                  setSelected(x.id);
                                  setHistory([]);
                                  setHeat([]);
                                  setTab("Live workspace");
                                })
                              }
                            >
                              <Play size={14} />
                              Replay
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
          {tab === "Model evaluation" && (
            <>
              <section className="panel full-panel">
                <PanelTitle
                  title="Train against real evidence"
                  sub="Hardware recordings only. Entire sessions are held out for evaluation."
                  extra={<FlaskConical size={20} />}
                />
                <div className="model-controls">
                  <label>
                    Classifier
                    <select
                      value={kind}
                      onChange={(e) => setKind(e.target.value)}
                    >
                      <option value="rf">Random Forest</option>
                      <option value="temporal">
                        Temporal feature logistic classifier
                      </option>
                    </select>
                  </label>
                  <button
                    className="primary"
                    disabled={
                      busy || s?.training || !trainIds.length || !testIds.length
                    }
                    onClick={() =>
                      run(() =>
                        api("train", {
                          kind,
                          train_sessions: trainIds,
                          test_sessions: testIds,
                        }),
                      )
                    }
                  >
                    {s?.training ? "Training…" : "Train & evaluate"}
                  </button>
                </div>
                <p className="subtle">
                  Each split needs Empty Room, Walking, and Other Movement
                  labels. Use independent trials; never split adjacent packets
                  between train and test.
                </p>
                <table>
                  <thead>
                    <tr>
                      <th>Session</th>
                      <th>Train</th>
                      <th>Held-out test</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sessions.map((x) => (
                      <tr key={x.id}>
                        <td className="mono">{x.id}</td>
                        <td>
                          <input
                            aria-label={`Train ${x.id}`}
                            type="checkbox"
                            disabled={testIds.includes(x.id)}
                            checked={trainIds.includes(x.id)}
                            onChange={(e) =>
                              setTrainIds(
                                e.target.checked
                                  ? [...trainIds, x.id]
                                  : trainIds.filter((i) => i !== x.id),
                              )
                            }
                          />
                        </td>
                        <td>
                          <input
                            aria-label={`Test ${x.id}`}
                            type="checkbox"
                            disabled={trainIds.includes(x.id)}
                            checked={testIds.includes(x.id)}
                            onChange={(e) =>
                              setTestIds(
                                e.target.checked
                                  ? [...testIds, x.id]
                                  : testIds.filter((i) => i !== x.id),
                              )
                            }
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
              {s?.metrics ? (
                <section className="panel full-panel">
                  <PanelTitle
                    title="Held-out session results"
                    sub={`${s.metrics.train_windows} training windows · ${s.metrics.test_windows} test windows · ${s.metrics.kind}`}
                  />
                  <table>
                    <thead>
                      <tr>
                        <th>Class</th>
                        <th>Precision</th>
                        <th>Recall</th>
                        <th>F1</th>
                        <th>Support</th>
                      </tr>
                    </thead>
                    <tbody>
                      {s.metrics.labels.map((l) => {
                        const r = s.metrics!.classification_report[l];
                        return (
                          <tr key={l}>
                            <td>{l}</td>
                            <td>{fmt(r.precision, 3)}</td>
                            <td>{fmt(r.recall, 3)}</td>
                            <td>{fmt(r["f1-score"], 3)}</td>
                            <td>{r.support}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <h3>Confusion matrix</h3>
                  <p className="subtle">
                    Rows: true labels. Columns: predicted labels.
                  </p>
                  <table>
                    <thead>
                      <tr>
                        <th>True / predicted</th>
                        {s.metrics.labels.map((l) => (
                          <th key={l}>{l}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {s.metrics.confusion_matrix.map((r, i) => (
                        <tr key={i}>
                          <td>{s.metrics!.labels[i]}</td>
                          {r.map((n, j) => (
                            <td key={j}>{n}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p>
                    Empty-room false positive rate:{" "}
                    <strong>
                      {fmt(s.metrics.false_positive_rate * 100, 2)}%
                    </strong>
                  </p>
                  <p className="subtle">
                    Results do not establish stationary presence sensing or
                    transfer to other rooms.
                  </p>
                </section>
              ) : (
                <section className="panel empty large">
                  <FlaskConical size={36} />
                  <h3>No evaluation yet</h3>
                  <p>
                    Metrics appear after training on real CSI and testing
                    independent sessions.
                    <br />
                    Simulation is never reported as measured detection accuracy.
                  </p>
                </section>
              )}
            </>
          )}
          {tab === "Research notes" && (
            <div className="notes-grid">
              {[
                [
                  "What the detector measures",
                  "Temporal variation in CSI amplitude indicates a changing radio channel. People, pets, fans, moving doors, interference, transmitter rate changes and environmental changes can all affect it. Motion Detected is a channel disturbance hypothesis, not human identification.",
                ],
                [
                  "No motion ≠ no person",
                  "A stationary person may be indistinguishable from static multipath after calibration. Breathing requires dedicated hardware validation and phase sanitization; this implementation does not claim it. No identity, exact location, counting, vital-sign or reliable occupancy claims are supported.",
                ],
                [
                  "Physical acquisition",
                  "Use an ESP32 or ESP32-S3 with the included ESP-IDF firmware and a 2.4 GHz router. The board associates to an authorized access point and extracts CSI with Espressif APIs. Ordinary router APIs and laptop adapters are not used as CSI sources.",
                ],
                [
                  "Quality before classification",
                  "A two-second window, time-aware smoothing and robust baseline feed a hysteretic detector. Low rate, weak signal, gaps, calibration and disconnects produce Unknown. Raw phase is diagnostic only; unsanitized phase is not used for detection.",
                ],
                [
                  "Reproducible experiments",
                  "Fix the channel, furniture and board orientation. Record independent empty, walking and other-movement trials with participant consent. Recalibrate after changing geometry. Hold out entire sessions and test on new days and rooms before deployment claims.",
                ],
                [
                  "Simulation boundaries",
                  "The seeded simulator models a static component and a position-dependent reflection with additive noise. It is a teaching approximation, not a calibrated electromagnetic model. Seed and geometry are recorded; exported packets support exact observation replay.",
                ],
              ].map(([title, body]) => (
                <section className="panel note" key={title}>
                  <h2>{title}</h2>
                  <p>{body}</p>
                </section>
              ))}
            </div>
          )}
          <footer>
            <span>
              <Waves size={16} /> FIELD / Wireless sensing research
            </span>
            <span>Camera-free · consent-based · evidence first</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
