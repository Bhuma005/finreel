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
          frame: Math.max(0, frame - idx * 5),
          fps,
          config: { damping: 16, stiffness: 150 },
        });
        return (
          <div
            key={side.title}
            style={{
              flex: 1,
              borderRadius: 22,
              padding: "20px 22px",
              backgroundColor: side.winner ? PALETTE.coralSoft : PALETTE.creamMuted,
              border: side.winner
                ? `2px solid ${PALETTE.coral}`
                : "2px solid transparent",
              transform: `scale(${0.92 + 0.08 * pop})`,
              opacity: pop,
            }}
          >
            <div
              style={{
                fontFamily: FONTS.mono,
                fontSize: 30,
                fontWeight: 700,
                color: side.winner ? PALETTE.coral : PALETTE.mutedText,
                marginBottom: 8,
              }}
            >
              {side.title}
            </div>
            <div
              style={{
                fontFamily: FONTS.sans,
                fontSize: 46,
                fontWeight: 800,
                color: PALETTE.nearBlack,
                marginBottom: 6,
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
