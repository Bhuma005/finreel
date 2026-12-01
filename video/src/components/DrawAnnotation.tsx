import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { PALETTE } from "../tokens";

export interface DrawAnnotationProps {
  kind: "underline" | "circle" | "arrow";
  width?: number;
  height?: number;
  color?: string;
  delayFrames?: number;
}

/**
 * Self-drawing SVG annotation (underline, circle, or arrow) that animates in <= 0.35s.
 */
export const DrawAnnotation: React.FC<DrawAnnotationProps> = ({
  kind,
  width = 320,
  height = 36,
  color = PALETTE.coral,
  delayFrames = 4,
}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [delayFrames, delayFrames + 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  if (kind === "circle") {
    const len = 420;
    return (
      <svg width={width} height={height} viewBox="0 0 180 70" fill="none" style={{ overflow: "visible" }}>
        <ellipse
          cx="90"
          cy="35"
          rx="82"
          ry="28"
          stroke={color}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={len}
          strokeDashoffset={len * (1 - progress)}
        />
      </svg>
    );
  }

  if (kind === "arrow") {
    const len = 180;
    return (
      <svg width={width} height={height} viewBox="0 0 140 44" fill="none" style={{ overflow: "visible" }}>
        <path
          d="M6 22 Q 66 6, 126 22 M112 12 L128 22 L114 33"
          stroke={color}
          strokeWidth="6"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeDasharray={len}
          strokeDashoffset={len * (1 - progress)}
        />
      </svg>
    );
  }

  const len = 360;
  return (
    <svg width={width} height={height} viewBox="0 0 320 28" fill="none" style={{ overflow: "visible" }}>
      <path
        d="M6 18 Q 160 4, 314 16"
        stroke={color}
        strokeWidth="7"
        strokeLinecap="round"
        strokeDasharray={len}
        strokeDashoffset={len * (1 - progress)}
      />
    </svg>
  );
};
