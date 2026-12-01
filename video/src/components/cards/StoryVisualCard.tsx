import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, PALETTE } from "../../tokens";

export type StorySceneTheme =
  | "car"
  | "gadgets"
  | "party"
  | "tea"
  | "lottery"
  | "savings"
  | "bank";

export interface StoryVisualCardProps {
  theme: StorySceneTheme;
  headline: string;
  detail: string;
  imageSrc?: string;
  extraImages?: string[];
  badgeText?: string;
  keyPoints?: string[];
}

const THEME_META: Record<
  StorySceneTheme,
  { badge: string; accent: string; bg: string }
> = {
  car: { badge: "LUXURY SPEND", accent: "#E85D3F", bg: "#1E1A24" },
  gadgets: { badge: "TECH & GADGETS", accent: "#4C9AFF", bg: "#151D2B" },
  party: { badge: "IMPULSE PARTIES", accent: "#F59E0B", bg: "#231B16" },
  tea: { badge: "DAILY HABIT", accent: "#22C55E", bg: "#14231C" },
  lottery: { badge: "WINDFALL", accent: "#A855F7", bg: "#1E1628" },
  savings: { badge: "COMPOUNDING", accent: "#10B981", bg: "#13221D" },
  bank: { badge: "WEALTH PLAN", accent: "#38BDF8", bg: "#141F29" },
};

function renderIllustration(theme: StorySceneTheme, accent: string): React.ReactNode {
  switch (theme) {
    case "car":
      return (
        <svg width="240" height="140" viewBox="0 0 240 140" fill="none">
          <path
            d="M32 92 L54 54 C60 44 70 40 84 40 H150 C164 40 176 46 184 58 L208 88 C216 92 220 98 220 106 V112 H20 V102 C20 96 24 92 32 92 Z"
            fill={accent}
            opacity="0.92"
          />
          <path d="M68 50 H144 L168 74 H54 L68 50 Z" fill="#14151B" opacity="0.85" />
          <circle cx="68" cy="114" r="18" fill="#14151B" stroke="#F7F5F0" strokeWidth="5" />
          <circle cx="174" cy="114" r="18" fill="#14151B" stroke="#F7F5F0" strokeWidth="5" />
        </svg>
      );
    case "gadgets":
      return (
        <svg width="240" height="140" viewBox="0 0 240 140" fill="none">
          <rect x="26" y="24" width="126" height="84" rx="12" fill="#14151B" stroke={accent} strokeWidth="6" />
          <path d="M12 114 H166" stroke="#F7F5F0" strokeWidth="8" strokeLinecap="round" />
          <rect x="172" y="34" width="46" height="82" rx="10" fill={accent} />
          <rect x="178" y="44" width="34" height="58" rx="4" fill="#14151B" />
          <circle cx="195" cy="108" r="3" fill="#F7F5F0" />
        </svg>
      );
    case "party":
      return (
        <svg width="220" height="140" viewBox="0 0 220 140" fill="none">
          <path d="M55 122 L92 36 L142 86 L55 122 Z" fill={accent} />
          <circle cx="148" cy="36" r="10" fill="#FDE047" />
          <circle cx="176" cy="58" r="8" fill="#38BDF8" />
          <circle cx="122" cy="24" r="7" fill="#F472B6" />
          <path d="M132 52 Q158 32 178 44" stroke="#F7F5F0" strokeWidth="5" strokeLinecap="round" />
        </svg>
      );
    case "tea":
      return (
        <svg width="220" height="140" viewBox="0 0 220 140" fill="none">
          <path d="M62 54 H154 V96 C154 114 138 126 108 126 C78 126 62 114 62 96 V54 Z" fill={accent} />
          <path d="M154 64 H172 C184 64 188 74 188 82 C188 92 180 100 170 100 H154" stroke={accent} strokeWidth="9" />
          <path d="M88 40 Q94 24 88 14" stroke="#F7F5F0" strokeWidth="5" strokeLinecap="round" />
          <path d="M110 40 Q116 24 110 14" stroke="#F7F5F0" strokeWidth="5" strokeLinecap="round" />
          <path d="M132 40 Q138 24 132 14" stroke="#F7F5F0" strokeWidth="5" strokeLinecap="round" />
        </svg>
      );
    case "lottery":
      return (
        <svg width="230" height="140" viewBox="0 0 230 140" fill="none">
          <rect x="28" y="34" width="174" height="76" rx="14" fill={accent} />
          <circle cx="115" cy="72" r="26" fill="#14151B" />
          <text x="115" y="82" textAnchor="middle" fill="#F7F5F0" fontSize="30" fontWeight="900">₹</text>
        </svg>
      );
    case "savings":
    case "bank":
    default:
      return (
        <svg width="230" height="140" viewBox="0 0 230 140" fill="none">
          <rect x="34" y="86" width="38" height="36" rx="8" fill={accent} opacity="0.6" />
          <rect x="92" y="56" width="38" height="66" rx="8" fill={accent} opacity="0.8" />
          <rect x="150" y="24" width="38" height="98" rx="8" fill={accent} />
        </svg>
      );
  }
}

export const StoryVisualCard: React.FC<StoryVisualCardProps> = ({
  theme,
  headline,
  detail,
  imageSrc,
  extraImages,
  badgeText,
  keyPoints,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 20, stiffness: 240 } });
  const kenBurnsScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.07], {
    extrapolateRight: "clamp",
  });
  const kenBurnsX = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, -10], {
    extrapolateRight: "clamp",
  });
  const meta = THEME_META[theme] ?? THEME_META.savings;
  const badgeLabel = badgeText || meta.badge;
  const gallery = (extraImages ?? []).filter(Boolean).slice(0, 3);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 16,
        opacity: pop,
        transform: `scale(${0.95 + 0.05 * pop})`,
      }}
    >
      <div
        style={{
          position: "relative",
          borderRadius: 24,
          backgroundColor: meta.bg,
          padding: imageSrc ? "14px" : "24px 20px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: imageSrc ? "flex-start" : "center",
          minHeight: imageSrc ? (gallery.length > 0 ? 270 : 320) : 210,
          overflow: "hidden",
          border: `2px solid ${meta.accent}55`,
        }}
      >
        {imageSrc ? (
          <Img
            src={staticFile(imageSrc)}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${kenBurnsScale}) translateX(${kenBurnsX}px)`,
            }}
          />
        ) : null}
        <div
          style={{
            position: "relative",
            zIndex: 2,
            alignSelf: "flex-start",
            fontFamily: FONTS.mono,
            fontSize: 20,
            fontWeight: 800,
            color: "#FFFFFF",
            backgroundColor: meta.accent,
            padding: "6px 14px",
            borderRadius: 999,
            marginBottom: 8,
            boxShadow: "0 4px 14px rgba(0,0,0,0.45)",
          }}
        >
          {badgeLabel}
        </div>
        {!imageSrc ? (
          <div style={{ position: "relative", zIndex: 2 }}>{renderIllustration(theme, meta.accent)}</div>
        ) : null}
      </div>

      {gallery.length > 0 ? (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: `repeat(${gallery.length}, 1fr)`,
            gap: 10,
          }}
        >
          {gallery.map((src, i) => (
            <div
              key={`${src}-${i}`}
              style={{
                borderRadius: 16,
                overflow: "hidden",
                height: 132,
                border: `2px solid ${meta.accent}44`,
                backgroundColor: meta.bg,
              }}
            >
              <Img
                src={staticFile(src)}
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                }}
              />
            </div>
          ))}
        </div>
      ) : null}

      <div
        style={{
          fontFamily: FONTS.sans,
          fontSize: 36,
          fontWeight: 900,
          color: PALETTE.nearBlack,
          lineHeight: 1.15,
        }}
      >
        {headline}
      </div>
      <div
        style={{
          fontFamily: FONTS.sans,
          fontSize: 27,
          fontWeight: 600,
          color: PALETTE.mutedText,
          lineHeight: 1.32,
        }}
      >
        {detail}
      </div>
      {keyPoints && keyPoints.length > 0 ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
          {keyPoints.slice(0, 3).map((pt, i) => (
            <div
              key={i}
              style={{
                display: "flex",
                alignItems: "flex-start",
                gap: 10,
                fontFamily: FONTS.sans,
                fontSize: 23,
                fontWeight: 700,
                color: PALETTE.nearBlack,
                backgroundColor: `${meta.accent}14`,
                borderLeft: `4px solid ${meta.accent}`,
                padding: "8px 12px",
                borderRadius: 10,
                lineHeight: 1.25,
              }}
            >
              <span>{pt}</span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
};
