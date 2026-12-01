import React from "react";
import { AbsoluteFill } from "remotion";
import { CANVAS, FONTS, SAFE_AREA } from "../tokens";

export interface SafeAreaGuideProps {
  visible: boolean;
}

export const SafeAreaGuide: React.FC<SafeAreaGuideProps> = ({ visible }) => {
  if (!visible) {
    return null;
  }

  const rightDangerWidth = Math.round(CANVAS.width * 0.15); // 162px (right 15%)
  const rightDangerTop = Math.round(CANVAS.height * 0.45); // 864px (45%)
  const rightDangerHeight = Math.round(CANVAS.height * 0.45); // 45% -> 90%

  return (
    <AbsoluteFill style={{ pointerEvents: "none", zIndex: 100 }}>
      {/* Top 12% danger zone */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: SAFE_AREA.top,
          backgroundColor: "rgba(239, 68, 68, 0.16)",
          borderBottom: "2px dashed #EF4444",
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "center",
          paddingBottom: 8,
          fontFamily: FONTS.mono,
          fontSize: 20,
          color: "#FCA5A5",
        }}
      >
        TOP SAFE MARGIN ({Math.round((SAFE_AREA.top / CANVAS.height) * 100)}%)
      </div>

      {/* Bottom 20% danger zone */}
      <div
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          right: 0,
          height: SAFE_AREA.bottom,
          backgroundColor: "rgba(239, 68, 68, 0.16)",
          borderTop: "2px dashed #EF4444",
          display: "flex",
          alignItems: "flex-start",
          justifyContent: "center",
          paddingTop: 8,
          fontFamily: FONTS.mono,
          fontSize: 20,
          color: "#FCA5A5",
        }}
      >
        BOTTOM SAFE MARGIN ({Math.round((SAFE_AREA.bottom / CANVAS.height) * 100)}%)
      </div>

      {/* Right 15% action buttons zone (45% to 90% height) */}
      <div
        style={{
          position: "absolute",
          top: rightDangerTop,
          right: 0,
          width: rightDangerWidth,
          height: rightDangerHeight,
          backgroundColor: "rgba(245, 158, 11, 0.20)",
          borderLeft: "2px dashed #F59E0B",
          borderTop: "2px dashed #F59E0B",
          borderBottom: "2px dashed #F59E0B",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontFamily: FONTS.mono,
          fontSize: 18,
          color: "#FCD34D",
          writingMode: "vertical-rl",
          textOrientation: "mixed",
        }}
      >
        RIGHT 15% UI BUTTONS
      </div>

      {/* Inner safe box */}
      <div
        style={{
          position: "absolute",
          top: SAFE_AREA.top,
          bottom: SAFE_AREA.bottom,
          left: SAFE_AREA.horizontal,
          right: rightDangerWidth + 8,
          border: "2px dashed rgba(34, 197, 94, 0.85)",
        }}
      />
    </AbsoluteFill>
  );
};
