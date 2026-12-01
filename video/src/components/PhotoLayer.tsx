import React from "react";
import { AbsoluteFill, Img, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { PALETTE, pickMotionDirection } from "../tokens";

export type PhotoMode = "full_zoom" | "corner_circle" | "parallax";

export interface PhotoLayerProps {
  backgroundSrc?: string;
  cutoutSrc: string;
  seed: number;
  photoMode?: PhotoMode;
}

export const PhotoLayer: React.FC<PhotoLayerProps> = ({
  cutoutSrc,
  seed,
  photoMode = "full_zoom",
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const direction = pickMotionDirection(seed);

  let glowX = 50;
  let glowY = 58;
  let fgScale = 1.0;
  let fgX = 0;

  if (photoMode === "parallax") {
    glowX = interpolate(progress, [0, 1], [62, 38]);
    fgX = interpolate(progress, [0, 1], [-18, 18]);
    fgScale = interpolate(progress, [0, 1], [1.02, 1.06]);
  } else if (direction === "zoom-in") {
    glowY = interpolate(progress, [0, 1], [62, 52]);
    fgScale = interpolate(progress, [0, 1], [1.0, 1.05]);
  } else if (direction === "zoom-out") {
    glowY = interpolate(progress, [0, 1], [52, 62]);
    fgScale = interpolate(progress, [0, 1], [1.05, 1.0]);
  } else if (direction === "pan-left") {
    glowX = interpolate(progress, [0, 1], [56, 44]);
    fgX = interpolate(progress, [0, 1], [14, -14]);
  } else {
    glowX = interpolate(progress, [0, 1], [44, 56]);
    fgX = interpolate(progress, [0, 1], [-14, 14]);
  }

  if (photoMode === "corner_circle") {
    return (
      <div
        style={{
          position: "absolute",
          bottom: 420,
          right: 68,
          width: 210,
          height: 210,
          borderRadius: "50%",
          overflow: "hidden",
          backgroundColor: PALETTE.darkSlate,
          border: `5px solid ${PALETTE.coral}`,
          boxShadow: "0 16px 36px rgba(0, 0, 0, 0.25)",
          zIndex: 35,
          transform: `scale(${interpolate(progress, [0, 1], [0.97, 1.03])})`,
        }}
      >
        <Img
          src={cutoutSrc}
          style={{
            width: "118%",
            height: "118%",
            objectFit: "cover",
            objectPosition: "center 18%",
            marginLeft: "-9%",
            marginTop: "2%",
          }}
        />
      </div>
    );
  }

  return (
    <AbsoluteFill style={{ backgroundColor: "#0D0E12", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 130% 95% at ${glowX}% ${glowY}%, rgba(96, 56, 48, 0.34) 0%, rgba(44, 34, 38, 0.22) 32%, rgba(20, 21, 27, 0.10) 62%, rgba(13, 14, 18, 0) 92%)`,
        }}
      />

      <AbsoluteFill
        style={{
          justifyContent: "flex-end",
          alignItems: "center",
          pointerEvents: "none",
        }}
      >
        <Img
          src={cutoutSrc}
          style={{
            width: "108%",
            maxHeight: "66%",
            objectFit: "contain",
            objectPosition: "bottom center",
            transform: `scale(${fgScale}) translateX(${fgX}px)`,
            transformOrigin: "bottom center",
            filter: "drop-shadow(0 18px 42px rgba(0, 0, 0, 0.55))",
          }}
        />
      </AbsoluteFill>

      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(13,14,18,0) 68%, rgba(13,14,18,0.45) 88%, rgba(13,14,18,0.82) 100%)",
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
};
