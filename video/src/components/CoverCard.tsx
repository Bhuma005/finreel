import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { FONTS, PALETTE, SAFE_AREA } from "../tokens";

export interface CoverCardProps {
  cutoutSrc: string;
  tag: string;
  bigNumber: string;
  title: string;
  subtitle: string;
  channelName?: string;
}

/**
 * Auto-generated 1080x1920 cover image (big number + title + photo) for Instagram Reels & Shorts.
 */
export const CoverCard: React.FC<CoverCardProps> = ({
  cutoutSrc,
  tag,
  bigNumber,
  title,
  subtitle,
  channelName = "@FinReelTelugu",
}) => {
  return (
    <AbsoluteFill style={{ backgroundColor: "#14151B", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse 115% 85% at 45% 65%, rgba(232, 93, 63, 0.30) 0%, rgba(20, 21, 27, 0) 75%)",
        }}
      />

      {/* Top safe text block */}
      <div
        style={{
          position: "absolute",
          top: SAFE_AREA.top + 36,
          left: SAFE_AREA.horizontal,
          right: 170,
          zIndex: 20,
          display: "flex",
          flexDirection: "column",
          gap: 18,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
          <span
            style={{
              fontFamily: FONTS.mono,
              fontSize: 30,
              fontWeight: 800,
              color: PALETTE.coral,
              backgroundColor: PALETTE.coralSoft,
              padding: "8px 22px",
              borderRadius: 999,
            }}
          >
            {tag}
          </span>
          <span
            style={{
              fontFamily: FONTS.mono,
              fontSize: 26,
              fontWeight: 700,
              color: PALETTE.creamMuted,
            }}
          >
            {channelName}
          </span>
        </div>

        <div
          style={{
            fontFamily: FONTS.sans,
            fontSize: 148,
            fontWeight: 900,
            lineHeight: 0.96,
            letterSpacing: "-0.03em",
            color: PALETTE.coral,
            textShadow: "0 6px 24px rgba(0,0,0,0.45)",
          }}
        >
          {bigNumber}
        </div>

        <div
          style={{
            fontFamily: FONTS.sans,
            fontSize: 74,
            fontWeight: 900,
            lineHeight: 1.06,
            color: PALETTE.cream,
          }}
        >
          {title}
        </div>

        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 34,
            fontWeight: 700,
            color: PALETTE.creamMuted,
          }}
        >
          {subtitle}
        </div>
      </div>

      {/* Creator photo centered-bottom, clear of right 15% */}
      <AbsoluteFill
        style={{
          justifyContent: "flex-end",
          alignItems: "center",
          paddingRight: 90,
          pointerEvents: "none",
        }}
      >
        <Img
          src={staticFile(cutoutSrc)}
          style={{
            width: "80%",
            maxHeight: "52%",
            objectFit: "contain",
            objectPosition: "bottom center",
            filter: "drop-shadow(0 18px 42px rgba(0, 0, 0, 0.55))",
          }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
