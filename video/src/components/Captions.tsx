import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { CANVAS, FONTS, PALETTE, SAFE_AREA } from "../tokens";

export type CaptionStyleId =
  | "classic-pill"
  | "karaoke-box"
  | "bold-stroke"
  | "neon-glow"
  | "minimal-editorial"
  | "yellow-bar";

export interface CaptionCue {
  text: string;
  startFrame: number;
  endFrame: number;
  wordTimings?: number[];
}

export interface CaptionsProps {
  cues: CaptionCue[];
  theme: "dark" | "light";
  language?: "en" | "te";
  captionStyle?: CaptionStyleId;
}

export const Captions: React.FC<CaptionsProps> = ({
  cues,
  theme,
  language = "en",
  captionStyle = "classic-pill",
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

  const words = active.text.split(/\s+/).filter(Boolean);
  const frac = localFrame / cueDur;
  let activeWordIdx = Math.min(words.length - 1, Math.floor(frac * words.length));
  if (active.wordTimings && active.wordTimings.length === words.length) {
    const found = active.wordTimings.findIndex((t) => frac <= t);
    activeWordIdx = found === -1 ? words.length - 1 : found;
  }

  const isLightScene = theme === "light";
  const maxWidth = CANVAS.width - SAFE_AREA.horizontal - 170;

  let containerBg = isLightScene ? "rgba(18, 18, 20, 0.08)" : "rgba(18, 18, 20, 0.80)";
  let baseColor: string = isLightScene ? PALETTE.nearBlack : PALETTE.white;
  let textShadow = "none";
  let border = "none";
  let padding = "14px 28px";
  let fontSize = 40;
  let fontFamily: string = language === "te" ? FONTS.telugu : FONTS.sans;

  if (captionStyle === "bold-stroke") {
    containerBg = "transparent";
    baseColor = "#FFFFFF";
    textShadow =
      "-3px -3px 0 #0B0D12, 3px -3px 0 #0B0D12, -3px 3px 0 #0B0D12, 3px 3px 0 #0B0D12, 0 6px 16px rgba(0,0,0,0.85)";
    fontSize = 46;
  } else if (captionStyle === "neon-glow") {
    containerBg = "rgba(10, 12, 22, 0.86)";
    baseColor = "#E2E8F0";
    border = "2px solid rgba(56, 189, 248, 0.6)";
    textShadow = "0 0 12px rgba(56, 189, 248, 0.45)";
  } else if (captionStyle === "minimal-editorial") {
    containerBg = isLightScene ? "rgba(255, 255, 255, 0.78)" : "rgba(20, 22, 28, 0.65)";
    border = isLightScene ? "1px solid rgba(18,18,20,0.12)" : "1px solid rgba(255,255,255,0.14)";
    fontFamily = language === "te" ? FONTS.telugu : FONTS.serif;
    fontSize = 42;
  } else if (captionStyle === "yellow-bar") {
    containerBg = "#09090B";
    baseColor = "#FACC15";
    border = "2px solid #FACC15";
  }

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
          padding,
          borderRadius: 18,
          backgroundColor: containerBg,
          border,
          backdropFilter: containerBg === "transparent" ? undefined : "blur(8px)",
          color: baseColor,
          textShadow,
          fontFamily,
          fontSize,
          fontWeight: 800,
          lineHeight: 1.25,
          textAlign: "center",
          letterSpacing: "-0.01em",
          opacity,
          transform: `scale(${scale})`,
          overflowWrap: "break-word",
        }}
      >
        {words.map((w, idx) => {
          const isHighlighted = idx === activeWordIdx;
          let wordColor: string = baseColor;
          let wordBg = "transparent";
          let wordPad = "0";
          let wordRadius = 0;

          if (captionStyle === "karaoke-box") {
            wordColor = isHighlighted ? "#FFFFFF" : baseColor;
            wordBg = isHighlighted ? PALETTE.coral : "transparent";
            wordPad = isHighlighted ? "2px 10px" : "0";
            wordRadius = 10;
          } else if (captionStyle === "neon-glow") {
            wordColor = isHighlighted ? "#38BDF8" : baseColor;
          } else if (captionStyle === "yellow-bar") {
            wordColor = isHighlighted ? "#FFFFFF" : "#FACC15";
          } else if (isHighlighted) {
            wordColor = "#FCD34D";
          }

          return (
            <React.Fragment key={`${idx}-${w}`}>
              <span
                style={{
                  color: wordColor,
                  backgroundColor: wordBg,
                  padding: wordPad,
                  borderRadius: wordRadius,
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
