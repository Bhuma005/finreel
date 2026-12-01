import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface BigNumberProps {
  value: number;
  prefix?: string;
  suffix?: string;
  label: string;
  sublabel?: string;
}

export const BigNumber: React.FC<BigNumberProps> = ({
  value,
  prefix = "",
  suffix = "",
  label,
  sublabel,
}) => {
  const frame = useCurrentFrame();
  // Entrance/count-up completes within <= 0.4 s (12 frames @ 30fps)
  const progress = interpolate(frame, [0, 12], [0, 1], {
    extrapolateRight: "clamp",
  });
  const current = Math.round(value * progress);
  const formatted = current.toLocaleString("en-IN");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16, alignItems: "center", textAlign: "center" }}>
      <div
        style={{
          fontFamily: FONTS.sans,
          fontSize: 144,
          fontWeight: 900,
          lineHeight: 1.0,
          letterSpacing: "-0.03em",
          color: PALETTE.coral,
        }}
      >
        {prefix}
        {formatted}
        {suffix}
      </div>
      <div
        style={{
          fontFamily: FONTS.sans,
          fontSize: 48,
          fontWeight: 800,
          color: PALETTE.nearBlack,
        }}
      >
        {label}
      </div>
      {sublabel ? (
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 44,
            lineHeight: 1.3,
            color: PALETTE.mutedText,
          }}
        >
          {sublabel}
        </div>
      ) : null}
    </div>
  );
};
