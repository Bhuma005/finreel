import React from "react";
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE, SAFE_AREA } from "../tokens";

export interface FullScreenCardProps {
  headline: string;
  highlightWord: string;
  eyebrow?: string;
  compactCard?: React.ReactNode;
}

export const FullScreenCard: React.FC<FullScreenCardProps> = ({
  headline,
  highlightWord,
  eyebrow,
  compactCard,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    config: { damping: 20, stiffness: 140, mass: 0.9 },
  });

  const parts = highlightWord ? headline.split(highlightWord) : [headline];

  return (
    <AbsoluteFill
      style={{
        backgroundColor: PALETTE.cream,
        color: PALETTE.nearBlack,
        paddingTop: SAFE_AREA.top + 44,
        paddingBottom: SAFE_AREA.bottom + 64,
        paddingLeft: SAFE_AREA.horizontal + 12,
        paddingRight: SAFE_AREA.horizontal + 12,
        justifyContent: compactCard ? "space-between" : "center",
        alignItems: "center",
        flexDirection: "column",
        gap: 40,
      }}
    >
      {compactCard ? (
        <div
          style={{
            width: "100%",
            backgroundColor: PALETTE.white,
            borderRadius: 28,
            padding: "26px 28px",
            boxShadow: "0 12px 32px rgba(18, 18, 20, 0.08)",
            opacity: entrance,
            transform: `translateY(${(1 - entrance) * 18}px)`,
          }}
        >
          {compactCard}
        </div>
      ) : null}

      <div
        style={{
          flex: compactCard ? 1 : undefined,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          textAlign: "center",
          opacity: entrance,
          transform: `translateY(${(1 - entrance) * 24}px)`,
        }}
      >
        {eyebrow ? (
          <div
            style={{
              fontFamily: FONTS.mono,
              fontSize: 32,
              fontWeight: 700,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
              color: PALETTE.mutedText,
              marginBottom: 24,
            }}
          >
            {eyebrow}
          </div>
        ) : null}

        <div
          style={{
            fontFamily: FONTS.serif,
            fontStyle: "italic",
            fontSize: 124,
            lineHeight: 1.04,
            letterSpacing: "-0.01em",
            wordSpacing: "0.05em",
            color: PALETTE.nearBlack,
          }}
        >
          {parts.map((part, i) => (
            <React.Fragment key={i}>
              {part}
              {i < parts.length - 1 ? (
                <span style={{ color: PALETTE.coral }}>{highlightWord}</span>
              ) : null}
            </React.Fragment>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};
