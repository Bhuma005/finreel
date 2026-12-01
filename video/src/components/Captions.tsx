import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { CANVAS, FONTS, PALETTE, SAFE_AREA } from "../tokens";

export interface CaptionCue {
  text: string;
  startFrame: number;
  endFrame: number;
}

export interface CaptionsProps {
  cues: CaptionCue[];
  theme: "dark" | "light";
  language?: "en" | "te";
}

export const Captions: React.FC<CaptionsProps> = ({
  cues,
  theme,
  language = "en",
}) => {
  const frame = useCurrentFrame();
  const active = cues.find((c) => frame >= c.startFrame && frame < c.endFrame);
  if (!active) {
    return null;
  }

  const localFrame = frame - active.startFrame;
  const cueDur = Math.max(1, active.endFrame - active.startFrame);
  const opacity = interpolate(localFrame, [0, 4], [0.55, 1], {
    extrapolateRight: "clamp",
  });
  const scale = interpolate(localFrame, [0, 5], [0.96, 1], {
    extrapolateRight: "clamp",
  });

  // Word-by-word progressive highlight synced evenly across the beat
  const words = active.text.split(/\s+/).filter(Boolean);
  const activeWordIdx = Math.min(
    words.length - 1,
    Math.floor((localFrame / cueDur) * words.length)
  );

  const isLightScene = theme === "light";
  const maxWidth = CANVAS.width - SAFE_AREA.horizontal - 170;

  return (
    <div
      style={{
        position: "absolute",
        bottom: SAFE_AREA.bottom,
        left: SAFE_AREA.horizontal,
        right: 170,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        zIndex: 40,
      }}
    >
      <div
        style={{
          maxWidth,
          padding: "14px 28px",
          borderRadius: 18,
          backgroundColor: isLightScene
            ? "rgba(18, 18, 20, 0.08)"
            : "rgba(18, 18, 20, 0.80)",
          backdropFilter: "blur(8px)",
          color: isLightScene ? PALETTE.nearBlack : PALETTE.white,
          fontFamily: language === "te" ? FONTS.telugu : FONTS.sans,
          fontSize: 40,
          fontWeight: 800,
          lineHeight: 1.22,
          textAlign: "center",
          letterSpacing: "-0.01em",
          opacity,
          transform: `scale(${scale})`,
          overflowWrap: "break-word",
        }}
      >
        {words.map((w, idx) => {
          const isHighlighted = idx === activeWordIdx;
          return (
            <React.Fragment key={`${idx}-${w}`}>
              <span
                style={{
                  color: isHighlighted ? "#FCD34D" : isLightScene ? PALETTE.nearBlack : PALETTE.white,
                  transition: "color 80ms linear",
                }}
              >
                {w}
              </span>
              {idx < words.length - 1 ? " " : ""}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
