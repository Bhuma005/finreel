import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface TermCardProps {
  term: string;
  expansion: string;
  meaning: string;
}

export const TermCard: React.FC<TermCardProps> = ({ term, expansion, meaning }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 22, stiffness: 280 } });

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 20,
        opacity: pop,
        transform: `scale(${0.96 + 0.04 * pop})`,
      }}
    >
      <div style={{ display: "flex", alignItems: "baseline", gap: 18, flexWrap: "wrap" }}>
        <span style={{ fontFamily: FONTS.mono, fontSize: 72, fontWeight: 900, color: PALETTE.coral }}>
          {term}
        </span>
        <span style={{ fontFamily: FONTS.sans, fontSize: 50, fontWeight: 800, color: PALETTE.nearBlack }}>
          = {expansion}
        </span>
      </div>
      <div style={{ fontFamily: FONTS.sans, fontSize: 44, color: PALETTE.mutedText, lineHeight: 1.3 }}>
        {meaning}
      </div>
    </div>
  );
};
