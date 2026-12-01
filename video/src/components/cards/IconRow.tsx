import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export type IconKind = "shield" | "trend" | "clock" | "rupee";

export interface IconRowProps {
  items: { icon: IconKind; title: string; subtitle?: string }[];
}

const SvgIcon: React.FC<{ kind: IconKind }> = ({ kind }) => {
  if (kind === "shield") {
    return (
      <svg width="40" height="40" viewBox="0 0 40 40" fill="none">
        <path
          d="M20 4L33 9V19C33 27.5 27.4 34 20 36C12.6 34 7 27.5 7 19V9L20 4Z"
          stroke={PALETTE.coral}
          strokeWidth="3"
          fill={PALETTE.coralSoft}
        />
        <path d="M14 20L18 24L26 16" stroke={PALETTE.coral} strokeWidth="3" strokeLinecap="round" />
      </svg>
    );
  }
  if (kind === "trend") {
    return (
      <svg width="40" height="40" viewBox="0 0 40 40" fill="none">
        <path
          d="M6 28L15 19L22 24L34 11M34 11H25M34 11V20"
          stroke={PALETTE.coral}
          strokeWidth="3.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (kind === "clock") {
    return (
      <svg width="40" height="40" viewBox="0 0 40 40" fill="none">
        <circle cx="20" cy="20" r="14" stroke={PALETTE.coral} strokeWidth="3" fill={PALETTE.coralSoft} />
        <path d="M20 12V20L26 23" stroke={PALETTE.coral} strokeWidth="3" strokeLinecap="round" />
      </svg>
    );
  }
  return (
    <svg width="40" height="40" viewBox="0 0 40 40" fill="none">
      <circle cx="20" cy="20" r="14" stroke={PALETTE.coral} strokeWidth="3" fill={PALETTE.coralSoft} />
      <path d="M14 14H26M14 19H25M17 14C22 14 22 21 17 21L24 28" stroke={PALETTE.coral} strokeWidth="2.8" strokeLinecap="round" />
    </svg>
  );
};

export const IconRow: React.FC<IconRowProps> = ({ items }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", gap: 16 }}>
      {items.map((item, idx) => {
        const pop = spring({
          frame: Math.max(0, frame - idx * 5),
          fps,
          config: { damping: 16, stiffness: 150 },
        });
        return (
          <div
            key={item.title}
            style={{
              flex: 1,
              backgroundColor: PALETTE.creamMuted,
              borderRadius: 20,
              padding: "18px 16px",
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
              gap: 10,
              opacity: pop,
              transform: `translateY(${(1 - pop) * 14}px)`,
            }}
          >
            <SvgIcon kind={item.icon} />
            <div style={{ fontFamily: FONTS.sans, fontSize: 28, fontWeight: 800, color: PALETTE.nearBlack }}>
              {item.title}
            </div>
            {item.subtitle ? (
              <div style={{ fontFamily: FONTS.mono, fontSize: 23, color: PALETTE.mutedText }}>
                {item.subtitle}
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
};
