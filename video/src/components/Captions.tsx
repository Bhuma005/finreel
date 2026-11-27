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
  const opacity = interpolate(localFrame, [0, 4], [0.4, 1], {
    extrapolateRight: "clamp",
  });
  const scale = interpolate(localFrame, [0, 5], [0.95, 1], {
    extrapolateRight: "clamp",
  });

  const isLightScene = theme === "light";
  const maxWidth = CANVAS.width - SAFE_AREA.horizontal * 2;

  return (
    <div
      style={{
        position: "absolute",
        bottom: SAFE_AREA.bottom,
        left: SAFE_AREA.horizontal,
        right: SAFE_AREA.horizontal,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        zIndex: 40,
      }}
    >
      <div
        style={{
          maxWidth,
          padding: "12px 26px",
          borderRadius: 18,
          backgroundColor: isLightScene
            ? "rgba(18, 18, 20, 0.08)"
            : "rgba(18, 18, 20, 0.72)",
          backdropFilter: "blur(8px)",
          color: isLightScene ? PALETTE.nearBlack : PALETTE.white,
          fontFamily: language === "te" ? FONTS.telugu : FONTS.sans,
          fontSize: 40,
          fontWeight: 800,
          lineHeight: 1.2,
          textAlign: "center",
          letterSpacing: "-0.01em",
          opacity,
          transform: `scale(${scale})`,
          overflowWrap: "break-word",
        }}
      >
        {active.text}
      </div>
    </div>
  );
};
