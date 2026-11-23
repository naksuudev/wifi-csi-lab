export type Settings = {
  seed: number;
  scenario: string;
  person: number[];
  router: number[];
  receiver: number[];
  threshold: number;
  calibration_seconds: number;
};
export type Packet = {
  source: string;
  seq: number;
  timestamp: number;
  rssi: number;
  amplitude: number[];
  subcarriers: number[];
};
export type Metrics = {
  kind: string;
  labels: string[];
  classification_report: Record<
    string,
    { precision: number; recall: number; "f1-score": number; support: number }
  >;
  confusion_matrix: number[][];
  false_positive_rate: number;
  train_windows: number;
  test_windows: number;
};
export type State = {
  mode: string;
  replay_paused: boolean;
  replay_active: boolean;
  settings: Settings;
  packet?: Packet;
  status?: string;
  score?: number;
  intensity?: number;
  rate?: number;
  loss?: number;
  quality?: boolean;
  calibrated?: boolean;
  calibration_progress?: number;
  filtered?: number[];
  stale: boolean;
  error?: string;
  invalid: number;
  recording?: string;
  recorded_packets: number;
  label: string;
  person?: number[];
  events: { time: number; text: string; mode: string }[];
  metrics?: Metrics;
  training: boolean;
  prediction?: { label: string; probability: number };
};
export type Sample = {
  t: number;
  a: number;
  b: number;
  c: number;
  score: number;
};
