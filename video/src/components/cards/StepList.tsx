import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface StepListProps {
  steps: { num: string; title: string; detail?: string }[];
}

export const StepList: React.FC<StepListProps> = ({ steps }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {steps.map((s, idx) => {
        const pop = spring({
          frame: Math.max(0, frame - idx * 5),
          fps,
          config: { damping: 16, stiffness: 150 },
        });
        return (
          <div
            key={s.num + s.title}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 18,
              opacity: pop,
              transform: `translateX(${(1 - pop) * 24}px)`,
            }}
          >
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: 14,
                backgroundColor: idx === steps.length - 1 ? PALETTE.coral : PALETTE.nearBlack,
                color: PALETTE.white,
                fontFamily: FONTS.mono,
                fontSize: 28,
                fontWeight: 700,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
              }}
            >
              {s.num}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span style={{ fontFamily: FONTS.sans, fontSize: 32, fontWeight: 700, color: PALETTE.nearBlack }}>
                {s.title}
              </span>
              {s.detail ? (
                <span style={{ fontFamily: FONTS.mono, fontSize: 24, color: PALETTE.mutedText }}>
                  {s.detail}
                </span>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
};
