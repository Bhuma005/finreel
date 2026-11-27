import React from "react";
import { AbsoluteFill, Img, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { pickMotionDirection } from "../tokens";

export interface PhotoLayerProps {
  backgroundSrc?: string;
  cutoutSrc: string;
  seed: number;
}

export const PhotoLayer: React.FC<PhotoLayerProps> = ({
  cutoutSrc,
  seed,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const direction = pickMotionDirection(seed);

  let glowX = 50;
  let glowY = 58;
  let fgScale = 1.0;
  let fgX = 0;

  if (direction === "zoom-in") {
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

  return (
    <AbsoluteFill style={{ backgroundColor: "#0D0E12", overflow: "hidden" }}>
      {/* Ultra-soft full-frame radial gradient with smooth falloff (no rectangular/hard edge) */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 130% 95% at ${glowX}% ${glowY}%, rgba(96, 56, 48, 0.34) 0%, rgba(44, 34, 38, 0.22) 32%, rgba(20, 21, 27, 0.10) 62%, rgba(13, 14, 18, 0) 92%)`,
        }}
      />

      {/* Subject cutout scaled up 25% and anchored flush at bottom so shoulders bleed off edge */}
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

      {/* Soft bottom vignette fade so any lower edge blends smoothly */}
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
