import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface CalculatorPanelProps {
  inputs: { label: string; value: string }[];
  resultLabel: string;
  resultValue: number;
  resultPrefix?: string;
  assumption?: string;
}

export const CalculatorPanel: React.FC<CalculatorPanelProps> = ({
  inputs,
  resultLabel,
  resultValue,
  resultPrefix = "₹",
  assumption,
}) => {
  const frame = useCurrentFrame();
  const prog = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  const shown = Math.round(resultValue * prog).toLocaleString("en-IN");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <div style={{ display: "flex", gap: 16 }}>
        {inputs.map((inp) => (
          <div
            key={inp.label}
            style={{
              flex: 1,
              backgroundColor: PALETTE.creamMuted,
              borderRadius: 20,
              padding: "18px 20px",
            }}
          >
            <div style={{ fontFamily: FONTS.mono, fontSize: 30, fontWeight: 700, color: PALETTE.mutedText }}>{inp.label}</div>
            <div style={{ fontFamily: FONTS.sans, fontSize: 44, fontWeight: 800, color: PALETTE.nearBlack, marginTop: 6 }}>
              {inp.value}
            </div>
          </div>
        ))}
      </div>
      <div
        style={{
          backgroundColor: PALETTE.coralSoft,
          border: `3px solid ${PALETTE.coral}`,
          borderRadius: 24,
          padding: "24px 28px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 10,
        }}
      >
        <span style={{ fontFamily: FONTS.sans, fontSize: 44, fontWeight: 800, color: PALETTE.nearBlack }}>
          {resultLabel}
        </span>
        <span style={{ fontFamily: FONTS.mono, fontSize: 82, fontWeight: 900, color: PALETTE.coral }}>
          {resultPrefix}
          {shown}
        </span>
      </div>
      {assumption ? (
        <div style={{ fontFamily: FONTS.mono, fontSize: 34, color: PALETTE.mutedText, textAlign: "center" }}>{assumption}</div>
      ) : null}
    </div>
  );
};
