import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface TimelineStep {
  marker: string;
  text: string;
}

export interface TimelineProps {
  steps: TimelineStep[];
}

export const Timeline: React.FC<TimelineProps> = ({ steps }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {steps.map((step, idx) => {
        const enter = spring({
          frame: Math.max(0, frame - idx * 6),
          fps,
          config: { damping: 18, stiffness: 150 },
        });
        return (
          <div
            key={step.marker}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 16,
              opacity: enter,
              transform: `translateY(${(1 - enter) * 14}px)`,
            }}
          >
            <span
              style={{
                fontFamily: FONTS.mono,
                fontSize: 25,
                fontWeight: 700,
                color: PALETTE.white,
                backgroundColor: PALETTE.nearBlack,
                padding: "7px 16px",
                borderRadius: 10,
                minWidth: 112,
                textAlign: "center",
              }}
            >
              {step.marker}
            </span>
            <span
              style={{
                fontFamily: FONTS.sans,
                fontSize: 30,
                fontWeight: 600,
                color: PALETTE.nearBlack,
              }}
            >
              {step.text}
            </span>
          </div>
        );
      })}
    </div>
  );
};
