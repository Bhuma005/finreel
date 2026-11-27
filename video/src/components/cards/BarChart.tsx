import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface BarItem {
  label: string;
  value: number;
  displayValue: string;
  highlight?: boolean;
}

export interface BarChartProps {
  items: BarItem[];
  caption?: string;
}

const MAX_BAR_HEIGHT_PX = 160;

export const BarChart: React.FC<BarChartProps> = ({ items, caption }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const maxVal = Math.max(1, ...items.map((i) => i.value));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "space-around",
          gap: 28,
          paddingTop: 12,
          borderBottom: `2px solid ${PALETTE.creamMuted}`,
          paddingBottom: 14,
        }}
      >
        {items.map((item, idx) => {
          const growth = spring({
            frame: Math.max(0, frame - idx * 4),
            fps,
            config: { damping: 16, stiffness: 120 },
          });
          const barPx = Math.round((item.value / maxVal) * MAX_BAR_HEIGHT_PX * growth);

          return (
            <div
              key={item.label}
              style={{
                flex: 1,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 10,
              }}
            >
              <div
                style={{
                  height: MAX_BAR_HEIGHT_PX + 40,
                  width: "100%",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "flex-end",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <span
                  style={{
                    fontFamily: FONTS.mono,
                    fontSize: 33,
                    fontWeight: 700,
                    color: item.highlight ? PALETTE.coral : PALETTE.nearBlack,
                  }}
                >
                  {item.displayValue}
                </span>
                <div
                  style={{
                    width: "68%",
                    height: barPx,
                    borderRadius: "16px 16px 6px 6px",
                    backgroundColor: item.highlight ? PALETTE.coral : PALETTE.mutedBar,
                  }}
                />
              </div>
              <span
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 32,
                  fontWeight: 700,
                  color: PALETTE.mutedText,
                }}
              >
                {item.label}
              </span>
            </div>
          );
        })}
      </div>
      {caption ? (
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 30,
            lineHeight: 1.32,
            color: PALETTE.mutedText,
          }}
        >
          {caption}
        </div>
      ) : null}
    </div>
  );
};
