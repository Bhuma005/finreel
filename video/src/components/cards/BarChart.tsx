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

const MAX_BAR_HEIGHT_PX = 280;

function formatAnimatedDisplay(displayValue: string, progress: number): string {
  const m = displayValue.match(/^([^0-9.-]*)(\d+(?:\.\d+)?)(.*)$/);
  if (!m) return displayValue;
  const target = parseFloat(m[2]);
  const hasDecimal = m[2].includes(".");
  const val = target * Math.min(1, Math.max(0, progress));
  const numStr = hasDecimal ? val.toFixed(1) : String(Math.round(val));
  return `${m[1]}${numStr}${m[3]}`;
}

export const BarChart: React.FC<BarChartProps> = ({ items, caption }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const maxVal = Math.max(1, ...items.map((i) => i.value));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "space-around",
          gap: 32,
          paddingTop: 16,
          borderBottom: `3px solid ${PALETTE.creamMuted}`,
          paddingBottom: 20,
        }}
      >
        {items.map((item, idx) => {
          const growth = spring({
            frame: Math.max(0, frame - idx * 2),
            fps,
            config: { damping: 22, stiffness: 260 },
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
                gap: 14,
              }}
            >
              <div
                style={{
                  height: MAX_BAR_HEIGHT_PX + 70,
                  width: "100%",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "flex-end",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <span
                  style={{
                    fontFamily: FONTS.mono,
                    fontSize: 52,
                    fontWeight: 900,
                    color: item.highlight ? PALETTE.coral : PALETTE.nearBlack,
                  }}
                >
                  {formatAnimatedDisplay(item.displayValue, growth)}
                </span>
                <div
                  style={{
                    width: "70%",
                    height: barPx,
                    borderRadius: "20px 20px 8px 8px",
                    backgroundColor: item.highlight ? PALETTE.coral : PALETTE.mutedBar,
                  }}
                />
              </div>
              <span
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 44,
                  fontWeight: 800,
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
