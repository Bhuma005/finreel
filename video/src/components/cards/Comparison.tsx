import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface ComparisonSide {
  title: string;
  metric: string;
  note: string;
  winner?: boolean;
}

export interface ComparisonProps {
  left: ComparisonSide;
  right: ComparisonSide;
}

export const Comparison: React.FC<ComparisonProps> = ({ left, right }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const sides = [left, right];

  return (
    <div style={{ display: "flex", gap: 16 }}>
      {sides.map((side, idx) => {
        const pop = spring({
          frame: Math.max(0, frame - idx * 2),
          fps,
          config: { damping: 22, stiffness: 280 },
        });
        return (
          <div
            key={side.title}
            style={{
              flex: 1,
              borderRadius: 26,
              padding: "28px 28px",
              backgroundColor: side.winner ? PALETTE.coralSoft : PALETTE.creamMuted,
              border: side.winner
                ? `3px solid ${PALETTE.coral}`
                : "3px solid transparent",
              transform: `scale(${0.95 + 0.05 * pop})`,
              opacity: pop,
            }}
          >
            <div
              style={{
                fontFamily: FONTS.mono,
                fontSize: 42,
                fontWeight: 800,
                color: side.winner ? PALETTE.coral : PALETTE.mutedText,
                marginBottom: 12,
              }}
            >
              {side.title}
            </div>
            <div
              style={{
                fontFamily: FONTS.sans,
                fontSize: 72,
                fontWeight: 900,
                color: PALETTE.nearBlack,
                marginBottom: 10,
              }}
            >
              {side.metric}
            </div>
            <div
              style={{
                fontFamily: FONTS.sans,
                fontSize: 28,
                color: PALETTE.mutedText,
              }}
            >
              {side.note}
            </div>
          </div>
        );
      })}
    </div>
  );
};
