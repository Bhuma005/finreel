import React from "react";
import { PALETTE, SAFE_AREA } from "../tokens";

export interface ProgressBarProps {
  segments: number;
  currentFrame: number;
  totalFrames: number;
  variant?: "dark" | "light";
}

export const ProgressBar: React.FC<ProgressBarProps> = ({
  segments,
  currentFrame,
  totalFrames,
  variant = "dark",
}) => {
  const safeSegments = Math.max(1, segments);
  const overall = Math.min(1, Math.max(0, currentFrame / Math.max(1, totalFrames)));
  const trackColor = variant === "light" ? PALETTE.progressTrackLight : PALETTE.progressTrack;

  return (
    <div
      style={{
        position: "absolute",
        top: SAFE_AREA.top,
        left: SAFE_AREA.horizontal,
        right: SAFE_AREA.horizontal,
        display: "flex",
        gap: 12,
        zIndex: 30,
      }}
    >
      {Array.from({ length: safeSegments }).map((_, idx) => {
        const segStart = idx / safeSegments;
        const segEnd = (idx + 1) / safeSegments;
        const fill = Math.min(1, Math.max(0, (overall - segStart) / (segEnd - segStart)));
        return (
          <div
            key={idx}
            style={{
              flex: 1,
              height: 8,
              borderRadius: 999,
              backgroundColor: trackColor,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${fill * 100}%`,
                height: "100%",
                borderRadius: 999,
                background: PALETTE.progressGradient,
              }}
            />
          </div>
        );
      })}
    </div>
  );
};
