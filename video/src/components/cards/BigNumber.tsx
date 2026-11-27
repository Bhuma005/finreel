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
  const progress = interpolate(frame, [0, 22], [0, 1], {
    extrapolateRight: "clamp",
  });
  const current = Math.round(value * progress);
  const formatted = current.toLocaleString("en-IN");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div
        style={{
          fontFamily: FONTS.sans,
          fontSize: 76,
          fontWeight: 800,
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
          fontSize: 30,
          fontWeight: 700,
          color: PALETTE.nearBlack,
        }}
      >
        {label}
      </div>
      {sublabel ? (
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 30,
            lineHeight: 1.32,
            color: PALETTE.mutedText,
          }}
        >
          {sublabel}
        </div>
      ) : null}
    </div>
  );
};
