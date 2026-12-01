import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface ComparisonTableProps {
  headers: [string, string, string];
  rows: [string, string, string][];
}

export const ComparisonTable: React.FC<ComparisonTableProps> = ({ headers, rows }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1.1fr 1.2fr",
          gap: 14,
          paddingBottom: 14,
          borderBottom: `3px solid ${PALETTE.creamMuted}`,
        }}
      >
        {headers.map((h, i) => (
          <div
            key={h}
            style={{
              fontFamily: FONTS.mono,
              fontSize: 36,
              fontWeight: 800,
              color: i === 2 ? PALETTE.coral : PALETTE.mutedText,
            }}
          >
            {h}
          </div>
        ))}
      </div>
      {rows.slice(0, 3).map((row, rIdx) => {
        const pop = spring({
          frame: Math.max(0, frame - rIdx * 2),
          fps,
          config: { damping: 22, stiffness: 280 },
        });
        return (
          <div
            key={row[0]}
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1.1fr 1.2fr",
              gap: 14,
              padding: "18px 0",
              borderBottom: rIdx < 2 ? `2px solid ${PALETTE.creamMuted}` : "none",
              opacity: pop,
              transform: `translateY(${(1 - pop) * 8}px)`,
            }}
          >
            <span style={{ fontFamily: FONTS.sans, fontSize: 42, fontWeight: 800, color: PALETTE.nearBlack }}>
              {row[0]}
            </span>
            <span style={{ fontFamily: FONTS.mono, fontSize: 40, fontWeight: 600, color: PALETTE.mutedText }}>{row[1]}</span>
            <span style={{ fontFamily: FONTS.mono, fontSize: 40, fontWeight: 800, color: PALETTE.coral }}>
              {row[2]}
            </span>
          </div>
        );
      })}
    </div>
  );
};
