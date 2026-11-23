import React, { useRef, useEffect } from "react";
export function Heatmap({
  history,
  bounds,
}: {
  history: number[][];
  bounds: number[];
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#0c1420";
    ctx.fillRect(0, 0, c.width, c.height);
    history.forEach((row, x) =>
      row.forEach((v, y) => {
        const z = Math.max(
          0,
          Math.min(1, (v - bounds[0]) / (bounds[1] - bounds[0])),
        );
        ctx.fillStyle = `hsl(${230 - z * 75} ${40 + z * 35}% ${9 + z * 49}%)`;
        ctx.fillRect(
          x * 6,
          (y * c.height) / row.length,
          5,
          c.height / row.length + 0.5,
        );
      }),
    );
  }, [history, bounds]);
  return (
    <canvas
      ref={ref}
      width={720}
      height={204}
      role="img"
      aria-label={`Amplitude heatmap, ${bounds[0]} to ${bounds[1]} arbitrary units, one row per active subcarrier`}
    />
  );
}
export const PanelTitle = ({
  title,
  sub,
  extra,
}: {
  title: string;
  sub: string;
  extra?: React.ReactNode;
}) => (
  <div className="panel-title">
    <div>
      <h2>{title}</h2>
      <p>{sub}</p>
    </div>
    {extra}
  </div>
);
