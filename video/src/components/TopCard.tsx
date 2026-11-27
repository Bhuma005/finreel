import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE, SAFE_AREA } from "../tokens";

export interface TopCardProps {
  header: string;
  tag: string;
  children: React.ReactNode;
}

export const TopCard: React.FC<TopCardProps> = ({ header, tag, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    config: { damping: 18, stiffness: 160, mass: 0.8 },
  });

  const translateY = (1 - entrance) * 28;

  return (
    <div
      style={{
        position: "absolute",
        top: SAFE_AREA.top + 32,
        left: SAFE_AREA.horizontal,
        right: SAFE_AREA.horizontal,
        backgroundColor: PALETTE.cream,
        color: PALETTE.nearBlack,
        borderRadius: 34,
        padding: "30px 34px 32px",
        boxShadow: "0 24px 60px rgba(0, 0, 0, 0.34)",
        transform: `translateY(${translateY}px)`,
        opacity: entrance,
        zIndex: 20,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 20,
          gap: 16,
        }}
      >
        <span
          style={{
            fontFamily: FONTS.sans,
            fontSize: 36,
            fontWeight: 800,
            letterSpacing: "-0.02em",
            color: PALETTE.nearBlack,
          }}
        >
          {header}
        </span>
        <span
          style={{
            fontFamily: FONTS.mono,
            fontSize: 31,
            fontWeight: 700,
            color: PALETTE.coral,
            backgroundColor: PALETTE.coralSoft,
            padding: "8px 20px",
            borderRadius: 999,
            whiteSpace: "nowrap",
          }}
        >
          {tag}
        </span>
      </div>
      <div>{children}</div>
    </div>
  );
};
