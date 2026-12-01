import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface ProgressRingProps {
  percent: number;
  label: string;
  sublabel?: string;
}

export const ProgressRing: React.FC<ProgressRingProps> = ({ percent, label, sublabel }) => {
  const frame = useCurrentFrame();
  const prog = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  const radius = 92;
  const circ = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, percent));
  const dashOffset = circ * (1 - (clamped / 100) * prog);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 36 }}>
      <svg width="240" height="240" viewBox="0 0 240 240" style={{ flexShrink: 0 }}>
        <circle cx="120" cy="120" r={radius} stroke={PALETTE.creamMuted} strokeWidth="22" fill="none" />
        <circle
          cx="120"
          cy="120"
          r={radius}
          stroke={PALETTE.coral}
          strokeWidth="22"
          fill="none"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={dashOffset}
          transform="rotate(-90 120 120)"
        />
        <text
          x="120"
          y="138"
          textAnchor="middle"
          fill={PALETTE.nearBlack}
          fontFamily={FONTS.mono}
          fontSize="54"
          fontWeight="900"
        >
          {Math.round(clamped * prog)}%
        </text>
      </svg>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontFamily: FONTS.sans, fontSize: 52, fontWeight: 800, color: PALETTE.nearBlack, lineHeight: 1.15 }}>
          {label}
        </div>
        {sublabel ? (
          <div style={{ fontFamily: FONTS.mono, fontSize: 44, color: PALETTE.mutedText, lineHeight: 1.25 }}>{sublabel}</div>
        ) : null}
      </div>
    </div>
  );
};
