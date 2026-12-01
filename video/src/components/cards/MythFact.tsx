import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface MythFactProps {
  myth: string;
  fact: string;
}

export const MythFact: React.FC<MythFactProps> = ({ myth, fact }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Both boxes settle within <= 0.4 s (12 frames @ 30fps)
  const mPop = spring({ frame, fps, config: { damping: 22, stiffness: 280 } });
  const fPop = spring({ frame: Math.max(0, frame - 3), fps, config: { damping: 22, stiffness: 280 } });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <div
        style={{
          backgroundColor: PALETTE.creamMuted,
          borderRadius: 24,
          padding: "26px 30px",
          opacity: mPop,
          transform: `translateY(${(1 - mPop) * 10}px)`,
        }}
      >
        <span
          style={{
            fontFamily: FONTS.mono,
            fontSize: 32,
            fontWeight: 800,
            color: PALETTE.mutedText,
            display: "block",
            marginBottom: 8,
          }}
        >
          MYTH
        </span>
        <span style={{ fontFamily: FONTS.sans, fontSize: 46, fontWeight: 700, color: PALETTE.nearBlack, lineHeight: 1.2 }}>
          {myth}
        </span>
      </div>

      <div
        style={{
          backgroundColor: PALETTE.coralSoft,
          border: `3px solid ${PALETTE.coral}`,
          borderRadius: 24,
          padding: "26px 30px",
          opacity: fPop,
          transform: `translateY(${(1 - fPop) * 10}px)`,
        }}
      >
        <span
          style={{
            fontFamily: FONTS.mono,
            fontSize: 32,
            fontWeight: 800,
            color: PALETTE.coral,
            display: "block",
            marginBottom: 8,
          }}
        >
          FACT
        </span>
        <span style={{ fontFamily: FONTS.sans, fontSize: 46, fontWeight: 800, color: PALETTE.nearBlack, lineHeight: 1.2 }}>
          {fact}
        </span>
      </div>
    </div>
  );
};
