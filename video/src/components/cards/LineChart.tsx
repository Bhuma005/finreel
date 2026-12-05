import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface LineChartPoint {
  year: string;
  value: number;
  display: string;
}

export interface LineChartProps {
  points: LineChartPoint[];
  caption?: string;
}

export const LineChart: React.FC<LineChartProps> = ({ points, caption }) => {
  const frame = useCurrentFrame();
  const prog = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });

  const w = 820;
  const h = 240;
  const padX = 115;
  const padY = 44;
  const maxVal = Math.max(1, ...points.map((p) => p.value));

  const coords = points.map((p, idx) => {
    const x = padX + (idx / Math.max(1, points.length - 1)) * (w - padX * 2);
    const y = h - padY - (p.value / maxVal) * (h - padY * 2);
    return { ...p, x, y };
  });

  const pathD = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(" ");
  const areaD =
    coords.length >= 2
      ? `${pathD} L ${coords[coords.length - 1].x.toFixed(1)} ${(h - padY).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(h - padY).toFixed(1)} Z`
      : "";
  const totalLen = 1100;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <svg width="100%" viewBox={`0 0 ${w} ${h + 44}`} style={{ overflow: "visible" }}>
        <defs>
          <linearGradient id="lineAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={PALETTE.coral} stopOpacity="0.38" />
            <stop offset="100%" stopColor={PALETTE.coral} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <line x1={padX} y1={h - padY} x2={w - padX} y2={h - padY} stroke={PALETTE.creamMuted} strokeWidth="4" />
        {areaD ? <path d={areaD} fill="url(#lineAreaGrad)" opacity={prog} /> : null}
        <path
          d={pathD}
          fill="none"
          stroke={PALETTE.coral}
          strokeWidth="8"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeDasharray={totalLen}
          strokeDashoffset={totalLen * (1 - prog)}
        />
        {coords.map((c, idx) => {
          const threshold = idx / Math.max(1, coords.length - 1);
          const visible = prog >= threshold * 0.85 ? 1 : 0;
          return (
            <g key={c.year} opacity={visible}>
              <circle cx={c.x} cy={c.y} r="12" fill={PALETTE.coral} stroke={PALETTE.cream} strokeWidth="4" />
              <text
                x={c.x}
                y={c.y - 20}
                textAnchor="middle"
                fill={PALETTE.nearBlack}
                fontFamily={FONTS.mono}
                fontSize={c.display.length > 7 ? "28" : "36"}
                fontWeight="800"
              >
                {c.display}
              </text>
              <text
                x={c.x}
                y={h + 18}
                textAnchor="middle"
                fill={PALETTE.mutedText}
                fontFamily={FONTS.sans}
                fontSize="24"
                fontWeight="700"
              >
                {c.year}
              </text>
            </g>
          );
        })}
      </svg>
      {caption ? (
        <div style={{ fontFamily: FONTS.mono, fontSize: 25, color: PALETTE.mutedText }}>{caption}</div>
      ) : null}
    </div>
  );
};
