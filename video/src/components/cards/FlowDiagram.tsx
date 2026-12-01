import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export interface FlowDiagramProps {
  nodes: { label: string; sub?: string; highlight?: boolean }[];
}

export const FlowDiagram: React.FC<FlowDiagramProps> = ({ nodes }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
      {nodes.map((node, idx) => {
        const pop = spring({
          frame: Math.max(0, frame - idx * 2),
          fps,
          config: { damping: 22, stiffness: 280 },
        });
        return (
          <React.Fragment key={node.label}>
            <div
              style={{
                flex: 1,
                backgroundColor: node.highlight ? PALETTE.coralSoft : PALETTE.creamMuted,
                border: node.highlight ? `3px solid ${PALETTE.coral}` : "3px solid transparent",
                borderRadius: 24,
                padding: "26px 16px",
                textAlign: "center",
                opacity: pop,
                transform: `scale(${0.95 + 0.05 * pop})`,
              }}
            >
              <div
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 44,
                  fontWeight: 800,
                  color: node.highlight ? PALETTE.coral : PALETTE.nearBlack,
                }}
              >
                {node.label}
              </div>
              {node.sub ? (
                <div style={{ fontFamily: FONTS.mono, fontSize: 32, color: PALETTE.mutedText, marginTop: 8 }}>
                  {node.sub}
                </div>
              ) : null}
            </div>
            {idx < nodes.length - 1 ? (
              <svg width="28" height="28" viewBox="0 0 28 28" fill="none" style={{ flexShrink: 0, opacity: pop }}>
                <path
                  d="M4 14H22M22 14L15 7M22 14L15 21"
                  stroke={PALETTE.coral}
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            ) : null}
          </React.Fragment>
        );
      })}
    </div>
  );
};
