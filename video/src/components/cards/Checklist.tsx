import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface ChecklistProps {
  items: string[];
}

export const Checklist: React.FC<ChecklistProps> = ({ items }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {items.map((item, idx) => {
        const enter = spring({
          frame: Math.max(0, frame - idx * 6),
          fps,
          config: { damping: 18, stiffness: 160 },
        });
        return (
          <div
            key={item}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 16,
              opacity: enter,
              transform: `translateX(${(1 - enter) * 20}px)`,
            }}
          >
            <svg width="32" height="32" viewBox="0 0 32 32" fill="none">
              <circle cx="16" cy="16" r="15" fill={PALETTE.coral} />
              <path
                d="M10 16.5L14 20.5L22.5 11.5"
                stroke={PALETTE.white}
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span
              style={{
                fontFamily: FONTS.sans,
                fontSize: 32,
                fontWeight: 600,
                color: PALETTE.nearBlack,
              }}
            >
              {item}
            </span>
          </div>
        );
      })}
    </div>
  );
};
