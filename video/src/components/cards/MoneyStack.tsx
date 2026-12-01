import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface MoneyStackProps {
  stacks: { label: string; amount: string; notes: number; highlight?: boolean }[];
  note?: string;
}

export const MoneyStack: React.FC<MoneyStackProps> = ({ stacks, note }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      <div style={{ display: "flex", justifyContent: "space-around", alignItems: "flex-end", gap: 28, height: 300 }}>
        {stacks.map((st, sIdx) => {
          const count = Math.max(1, Math.min(7, st.notes));
          return (
            <div
              key={st.label}
              style={{
                flex: 1,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "flex-end",
                gap: 12,
              }}
            >
              <span
                style={{
                  fontFamily: FONTS.mono,
                  fontSize: 52,
                  fontWeight: 900,
                  color: st.highlight ? PALETTE.coral : PALETTE.nearBlack,
                }}
              >
                {st.amount}
              </span>
              <div style={{ display: "flex", flexDirection: "column-reverse", gap: 7, alignItems: "center" }}>
                {Array.from({ length: count }).map((_, nIdx) => {
                  const pop = spring({
                    frame: Math.max(0, frame - (sIdx * 2 + nIdx)),
                    fps,
                    config: { damping: 22, stiffness: 280 },
                  });
                  return (
                    <svg
                      key={nIdx}
                      width="200"
                      height="28"
                      viewBox="0 0 136 20"
                      style={{ transform: `scaleY(${pop})`, opacity: pop }}
                    >
                      <rect
                        x="1"
                        y="1"
                        width="134"
                        height="18"
                        rx="6"
                        fill={st.highlight ? PALETTE.coral : PALETTE.mutedBar}
                      />
                      <circle cx="68" cy="10" r="4" fill={PALETTE.cream} opacity="0.7" />
                    </svg>
                  );
                })}
              </div>
              <span style={{ fontFamily: FONTS.sans, fontSize: 28, fontWeight: 700, color: PALETTE.mutedText }}>
                {st.label}
              </span>
            </div>
          );
        })}
      </div>
      {note ? (
        <div style={{ fontFamily: FONTS.mono, fontSize: 25, color: PALETTE.mutedText }}>{note}</div>
      ) : null}
    </div>
  );
};
