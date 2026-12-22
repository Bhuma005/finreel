/**
 * SyncedReel – Phase 4F-FIX
 *
 * 1. Zero double-exposed text: card-to-card ("slide-up") uses sequential content swap
 *    (outgoing exits in last 4 frames / 0.13s; incoming slides up with overshoot in 8 frames / 0.27s).
 *    No two text layers ever overlap on any frame.
 * 2. One background per visual run (cream for run 0, darkSlate for run 1); switches only at photo ("push").
 * 3. Corner avatar fades in only AFTER the photo->visual push completes (never overlaps outgoing headline).
 * 4. Closing photo (Framing C): face centered at ~55-65% height, shoulders bleed off bottom, head above bottom 20%.
 * 5. Channel chip (@FinReelTelugu): left-aligned under the hook headline for first 3 s.
 */

import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Captions, type CaptionStyleId } from "./components/Captions";
import { AnimatedExplainer } from "./AnimatedExplainer";
import { CompoundInterestScene } from "./CompoundInterestScene";
import { isSupportedCompoundExample } from "./compoundExample";
import { DrawAnnotation } from "./components/DrawAnnotation";
import { ProgressBar } from "./components/ProgressBar";
import { SafeAreaGuide } from "./components/SafeAreaGuide";
import { BarChart } from "./components/cards/BarChart";
import { BigNumber } from "./components/cards/BigNumber";
import { CalculatorPanel } from "./components/cards/CalculatorPanel";
import { Checklist } from "./components/cards/Checklist";
import { Comparison } from "./components/cards/Comparison";
import { ComparisonTable } from "./components/cards/ComparisonTable";
import { FlowDiagram } from "./components/cards/FlowDiagram";
import { IconRow } from "./components/cards/IconRow";
import { LineChart } from "./components/cards/LineChart";
import { MoneyStack } from "./components/cards/MoneyStack";
import { MythFact } from "./components/cards/MythFact";
import { ProgressRing } from "./components/cards/ProgressRing";
import { StepList } from "./components/cards/StepList";
import { StoryVisualCard } from "./components/cards/StoryVisualCard";
import { TermCard } from "./components/cards/TermCard";
import { Timeline } from "./components/cards/Timeline";
import { CANVAS, FONTS, PALETTE, SAFE_AREA } from "./tokens";

export type TransitionType =
  | "push"
  | "zoom-through"
  | "slide-up"
  | "iris"
  | "wipe"
  | "flip"
  | "dip"
  | "mask";

export type VisualBeatProps = {
  sentenceId: string;
  beat: string;
  startFrame: number;
  endFrame: number;
  caption: string;
  secondaryCaption?: string;
  disclaimer?: string;
  header: string;
  tag: string;
  component: string;
  data: Record<string, unknown>;
  photoMode: string;
  sceneMode?: "photo" | "visual";
  photoFraming?: "A" | "B" | "C";
  transitionIn?: TransitionType;
  sticker?: "money" | "alert" | "trophy" | "rocket" | "sparkle" | "";
  sfx?: string;
  wordTimings?: number[];
};

export type CutoutFaceBox = {
  centerYFrac: number;
  centerXFrac: number;
};

export type SyncedReelProps = {
  cutoutSrc: string;
  photoBackgroundSrc?: string;
  audioSrc: string;
  seed: number;
  beats: VisualBeatProps[];
  durationInFrames: number;
  captionLanguage?: "en" | "te";
  captionStyle?: CaptionStyleId;
  headlineLanguage?: "en" | "te";
  aspectRatio?: "9:16" | "16:9" | "1:1";
  cardScale?: number;
  showCornerAvatar?: boolean;
  cornerAvatarPosition?: "top-left" | "top-right";
  showSafeAreaGuide?: boolean;
  channelName?: string;
  disclaimerText?: string;
  layoutMode?: "classic-card" | "split-screen" | "dark-kinetic" | "editorial-banner" | "presenter-side" | "minimal-grid";
  sources?: string[];
  transitionPair?: [TransitionType, TransitionType];
  loopFriendlyEnding?: boolean;
  cutoutFaceBox?: CutoutFaceBox;
  visualStyle?: "classic" | "animated";
  subtitleCues?: {startFrame:number;endFrame:number;text:string}[];
};

const RIGHT_SAFE_PADDING = 170;
const PUSH_FRAMES = 9; // 0.30 s @ 30fps
const PHOTO_HEADLINE_BOX_STYLE: React.CSSProperties = {
  backgroundColor: "rgba(20, 21, 27, 0.86)",
  border: "2px solid rgba(255, 255, 255, 0.14)",
  borderRadius: 28,
  padding: "24px 30px",
  boxShadow: "0 20px 52px rgba(0, 0, 0, 0.50)",
};

function renderCardContent(
  component: string,
  data: Record<string, unknown>
): React.ReactNode {
  switch (component) {
    case "BigNumber":
      return <BigNumber {...(data as any)} />;
    case "BarChart":
      return <BarChart {...(data as any)} />;
    case "Comparison":
      return <Comparison {...(data as any)} />;
    case "Checklist":
      return <Checklist {...(data as any)} />;
    case "Timeline":
      return <Timeline {...(data as any)} />;
    case "StepList":
      return <StepList {...(data as any)} />;
    case "MoneyStack":
      return <MoneyStack {...(data as any)} />;
    case "FlowDiagram":
      return <FlowDiagram {...(data as any)} />;
    case "CalculatorPanel":
      return <CalculatorPanel {...(data as any)} />;
    case "MythFact":
      return <MythFact {...(data as any)} />;
    case "ProgressRing":
      return <ProgressRing {...(data as any)} />;
    case "LineChart":
      return <LineChart {...(data as any)} />;
    case "ComparisonTable":
      return <ComparisonTable {...(data as any)} />;
    case "IconRow":
      return <IconRow {...(data as any)} />;
    case "TermCard":
      return <TermCard {...(data as any)} />;
    case "StoryVisualCard":
      return <StoryVisualCard {...(data as any)} />;
    default:
      return <BigNumber value={0} label={String(data.label ?? "")} />;
  }
}

// ---- Corner Avatar (visual scenes only, appears AFTER push completes) --------

const CornerAvatar: React.FC<{
  cutoutSrc: string;
  position: "top-left" | "top-right";
  framesIntoRun: number;
}> = ({ cutoutSrc, position, framesIntoRun }) => {
  const frame = useCurrentFrame();
  // Wait until push completes (9 frames), then fade in over 4 frames
  if (framesIntoRun < PUSH_FRAMES) {
    return null;
  }
  const avatarOpacity = interpolate(
    framesIntoRun,
    [PUSH_FRAMES, PUSH_FRAMES + 4],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const cycle = (frame % 180) / 90;
  const t = cycle <= 1 ? cycle : 2 - cycle;
  const zoom = interpolate(t, [0, 1], [1.0, 1.03]);

  return (
    <div
      style={{
        position: "absolute",
        top: 270,
        left: position === "top-left" ? 48 : undefined,
        right: position === "top-right" ? 48 : undefined,
        width: 160,
        height: 160,
        borderRadius: "50%",
        overflow: "hidden",
        backgroundColor: PALETTE.darkSlate,
        border: `4px solid ${PALETTE.coral}`,
        boxShadow: "0 12px 32px rgba(0, 0, 0, 0.28)",
        opacity: avatarOpacity,
        zIndex: 35,
      }}
    >
      <Img
        src={cutoutSrc}
        style={{
          width: "122%",
          height: "122%",
          objectFit: "cover",
          objectPosition: "center 16%",
          marginLeft: "-11%",
          marginTop: "2%",
          transform: `scale(${zoom})`,
        }}
      />
    </div>
  );
};

// ---- Visual Scene (constant background per run, sequential content-swap) -----

const StickerBadge: React.FC<{ kind?: string }> = ({ kind }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!kind) return null;
  const pop = spring({ frame, fps, config: { damping: 12, stiffness: 220 } });
  const wobble = Math.sin(frame * 0.25) * 4;
  const labels: Record<string, { icon: string; bg: string }> = {
    money: { icon: "₹+", bg: "#10B981" },
    alert: { icon: "!", bg: "#EF4444" },
    trophy: { icon: "★", bg: "#F59E0B" },
    rocket: { icon: "↗", bg: "#3B82F6" },
    sparkle: { icon: "✦", bg: "#A855F7" },
  };
  const cfg = labels[kind] ?? { icon: "★", bg: PALETTE.coral };
  return (
    <div
      style={{
        position: "absolute",
        top: 18,
        right: 18,
        width: 68,
        height: 68,
        borderRadius: 20,
        backgroundColor: cfg.bg,
        color: "#FFFFFF",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 34,
        fontWeight: 900,
        fontFamily: FONTS.mono,
        boxShadow: "0 10px 24px rgba(0,0,0,0.25)",
        transform: `scale(${pop}) rotate(${wobble.toFixed(1)}deg)`,
        zIndex: 10,
      }}
    >
      {cfg.icon}
    </div>
  );
};

const VisualScene: React.FC<{
  beat: VisualBeatProps;
  runIndex: number;
  hasTopLeftAvatar: boolean;
  headlineLanguage: "en" | "te";
  transitionIn: TransitionType | null;
  isLastInRun: boolean;
  isFinalBeat?: boolean;
  cardScale?: number;
  layoutMode?: string;
}> = ({
  beat,
  runIndex,
  hasTopLeftAvatar,
  headlineLanguage,
  transitionIn,
  isLastInRun,
  isFinalBeat = false,
  cardScale = 1.0,
  layoutMode = "classic-card",
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();
  const isWide = width > height;
  const isSquare = width === height;

  // Distinct visual background & styling per format layoutMode
  const isCreamBg = layoutMode === "editorial-banner" || layoutMode === "minimal-grid" || (layoutMode === "classic-card" && runIndex % 2 === 0);
  const bg =
    layoutMode === "editorial-banner"
      ? "#F4EDE0"
      : layoutMode === "dark-kinetic"
      ? "#0F1219"
      : layoutMode === "presenter-side"
      ? "#161B26"
      : isCreamBg
      ? PALETTE.cream
      : PALETTE.darkSlate;
  const fg = isCreamBg ? PALETTE.nearBlack : PALETTE.cream;
  const bgImage =
    layoutMode === "split-screen"
      ? "linear-gradient(180deg, #151924 0%, #151924 44%, #F7F5F0 44%, #F7F5F0 100%)"
      : layoutMode === "minimal-grid"
      ? "radial-gradient(rgba(20, 21, 27, 0.08) 1.5px, transparent 1.5px)"
      : layoutMode === "dark-kinetic"
      ? "radial-gradient(circle at 50% 35%, rgba(232, 93, 63, 0.16), transparent 65%)"
      : undefined;

  // Content-swap timing (slide-up):
  // - Incoming content slides up with slight overshoot over first 8 frames (0.27s)
  // - Outgoing content exits in last 4 frames before next beat (or hides during push overlap)
  let contentTranslateY = 0;
  let contentOpacity = 1;

  if (transitionIn === "slide-up") {
    const enterP = spring({ frame, fps, config: { damping: 16, stiffness: 280 } });
    contentTranslateY = interpolate(enterP, [0, 1], [54, 0]);
    contentOpacity = interpolate(frame, [0, 4], [0.2, 1], { extrapolateRight: "clamp" });
  } else if (transitionIn === "dip" && frame < 6) {
    contentOpacity = interpolate(frame, [0, 6], [0, 1], { extrapolateRight: "clamp" });
  }

  // Hide outgoing text completely before push overlap or slide-up exit
  if (isLastInRun && durationInFrames > PUSH_FRAMES + 4 && frame >= durationInFrames - PUSH_FRAMES - 2) {
    contentOpacity = 0;
  } else if (!isLastInRun && durationInFrames > 8 && frame >= durationInFrames - 4) {
    const exitP = interpolate(frame, [durationInFrames - 4, durationInFrames], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    contentTranslateY = -28 * exitP;
    contentOpacity = 1 - exitP;
  }

  return (
    <AbsoluteFill
      style={{
        backgroundColor: bg,
        backgroundImage: bgImage,
        backgroundSize: layoutMode === "minimal-grid" ? "32px 32px" : undefined,
        color: fg,
        paddingTop: isWide ? 110 : isSquare ? 130 : 270,
        paddingBottom: isWide ? 140 : isSquare ? 150 : SAFE_AREA.bottom + 80,
        paddingLeft: SAFE_AREA.horizontal,
        paddingRight: isWide || isSquare ? 72 : RIGHT_SAFE_PADDING,
        display: "flex",
        flexDirection: "column",
        justifyContent: "flex-start",
        gap: 28,
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: isWide ? "row" : "column",
          alignItems: isWide ? "stretch" : "stretch",
          flex: 1,
          gap: isWide ? 42 : 28,
          opacity: contentOpacity,
          transform: `translateY(${contentTranslateY}px)`,
        }}
      >
        <div
          style={{
            minHeight: isWide ? undefined : 160,
            flex: isWide ? "0 0 38%" : undefined,
            paddingLeft: !isWide && hasTopLeftAvatar ? 176 : 0,
            paddingTop: isWide && hasTopLeftAvatar ? 140 : 0,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
            alignItems: "flex-start",
            gap: 10,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                fontFamily: FONTS.mono,
                fontSize: 28,
                fontWeight: 800,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: PALETTE.coral,
                backgroundColor: PALETTE.coralSoft,
                padding: "8px 22px",
                borderRadius: 999,
              }}
            >
              {beat.tag}
            </div>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 28 }}>
              {[0, 1, 2, 3, 4].map((barIdx) => {
                const h = 8 + Math.round(18 * Math.abs(Math.sin(frame * 0.36 + barIdx * 1.15)));
                return (
                  <div
                    key={barIdx}
                    style={{
                      width: 5,
                      height: h,
                      borderRadius: 3,
                      backgroundColor: PALETTE.coral,
                      opacity: 0.85,
                    }}
                  />
                );
              })}
            </div>
          </div>

          <div
            style={{
              fontFamily: headlineLanguage === "te" ? FONTS.telugu : FONTS.sans,
              fontSize: 72,
              fontWeight: 800,
              letterSpacing: "-0.02em",
              lineHeight: 1.08,
              color: fg,
            }}
          >
            {beat.header}
          </div>

          <DrawAnnotation kind="underline" width={220} height={18} delayFrames={2} />
        </div>

        <div
          style={{
            position: "relative",
            width: "100%",
            flex: 1,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
            backgroundColor: PALETTE.white,
            color: PALETTE.nearBlack,
            borderRadius: 36,
            overflow: "hidden",
            padding: "40px 38px",
            boxShadow: isCreamBg
              ? "0 18px 48px rgba(18, 18, 20, 0.10)"
              : "0 20px 54px rgba(0, 0, 0, 0.42)",
            transform: `scale(${(cardScale * interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.025], { extrapolateRight: "clamp" })).toFixed(4)})`,
            border: isCreamBg ? `2px solid ${PALETTE.creamMuted}` : "none",
          }}
        >
          <StickerBadge kind={beat.sticker} />
          {renderCardContent(beat.component, beat.data)}
          {isFinalBeat || beat.beat === "cta" ? (
            <div
              style={{
                marginTop: 18,
                padding: "10px 14px",
                borderRadius: 12,
                backgroundColor: "rgba(24, 24, 27, 0.06)",
                borderTop: `2px solid ${PALETTE.creamMuted}`,
                fontFamily: FONTS.sans,
                fontSize: 25,
                fontWeight: 700,
                color: PALETTE.mutedText,
                textAlign: "center",
              }}
            >
              {beat.disclaimer ?? "Educational only, not investment advice"}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---- Photo Scene (Framings A, B, C; left-aligned channel chip on opening) ---

type PhotoFraming = "A" | "B" | "C";

const PhotoBackgroundLayer: React.FC<{
  backgroundSrc?: string;
  framing: PhotoFraming;
  zoom: number;
  fallbackGradient: string;
}> = ({ backgroundSrc, framing, zoom, fallbackGradient }) => {
  if (!backgroundSrc) {
    return <AbsoluteFill style={{ background: fallbackGradient }} />;
  }
  const objectPosition =
    framing === "A" ? "50% 42%" : framing === "B" ? "28% 58%" : "72% 48%";
  const parallaxX =
    framing === "A"
      ? (zoom - 1.0) * 180
      : framing === "B"
      ? -(zoom - 1.0) * 240
      : (zoom - 1.0) * 200;
  const parallaxY = framing === "B" ? (zoom - 1.0) * 140 : -(zoom - 1.0) * 160;
  const bgScale = 1.1 + (zoom - 1.0) * 0.7;
  return (
    <>
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <Img
          src={backgroundSrc}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition,
            transform: `scale(${bgScale}) translate(${parallaxX.toFixed(1)}px, ${parallaxY.toFixed(1)}px)`,
            filter: "blur(14px) brightness(0.58) contrast(1.06)",
          }}
        />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse 92% 84% at 50% 52%, rgba(14,16,22,0.18) 0%, rgba(14,16,22,0.72) 100%)",
        }}
      />
    </>
  );
};

const PhotoScene: React.FC<{
  beat: VisualBeatProps;
  cutoutSrc: string;
  photoBackgroundSrc?: string;
  framing: PhotoFraming;
  headlineLanguage: "en" | "te";
  isOpeningHook: boolean;
  isFinalBeat: boolean;
  channelName: string;
  showChannelChip: boolean;
  transitionIn: TransitionType | null;
  isLastInPhotoGroup: boolean;
  cutoutFaceBox: CutoutFaceBox;
}> = ({
  beat,
  cutoutSrc,
  photoBackgroundSrc,
  framing,
  headlineLanguage,
  isOpeningHook,
  isFinalBeat,
  channelName,
  showChannelChip,
  transitionIn,
  isLastInPhotoGroup,
  cutoutFaceBox,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();
  const isWide = width > height;
  const isSquare = width === height;
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));

  const zoom = interpolate(progress, [0, 1], [1.0, 1.06]);
  const activeHeadline =
    beat.secondaryCaption && progress >= 0.5 ? beat.secondaryCaption : beat.caption;

  // Content-swap for photo->photo text state change (no overlapping text!)
  // + hide outgoing text completely before push overlap!
  let textOpacity = 1;
  let textShiftY = 0;
  if (transitionIn === "slide-up") {
    const p = spring({ frame, fps, config: { damping: 16, stiffness: 280 } });
    textShiftY = interpolate(p, [0, 1], [40, 0]);
    textOpacity = interpolate(frame, [0, 4], [0.2, 1], { extrapolateRight: "clamp" });
  }
  if (isLastInPhotoGroup && !isFinalBeat && durationInFrames > PUSH_FRAMES + 4 && frame >= durationInFrames - PUSH_FRAMES - 2) {
    textOpacity = 0;
  } else if (!isLastInPhotoGroup && durationInFrames > 8 && frame >= durationInFrames - 4) {
    const exitP = interpolate(frame, [durationInFrames - 4, durationInFrames], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    textOpacity = 1 - exitP;
    textShiftY = -20 * exitP;
  }

  // Face-detector-driven image size (compact creator framing: ~1053 px tall, chin ~80%, crisp headroom)
  const targetCenterY = framing === "B" ? 0.705 : 0.71;
  const imgSize = Math.round(((1.0 - targetCenterY) * CANVAS.height) / Math.max(0.1, 1.0 - cutoutFaceBox.centerYFrac));
  const targetCenterX = framing === "C" ? 420 : 500;
  const imgLeft = Math.round(targetCenterX - imgSize * cutoutFaceBox.centerXFrac);

  let hookTransform = "";
  if (isOpeningHook && frame < 36) {
    const slam = spring({ frame, fps, config: { damping: 14, stiffness: 260 } });
    const scale = interpolate(slam, [0, 1], [1.22, 1.0]);
    const shakeAmp = interpolate(frame, [0, 14], [6, 0], { extrapolateRight: "clamp" });
    const shakeX = Math.sin(frame * 1.9) * shakeAmp;
    hookTransform = `scale(${scale}) translateX(${shakeX.toFixed(1)}px)`;
  }

  const endFade =
    isFinalBeat && durationInFrames > 10
      ? interpolate(frame, [durationInFrames - 7, durationInFrames - 1], [1, 0.90], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  const fontFam = headlineLanguage === "te" ? FONTS.telugu : FONTS.sans;

  /* ── Framing A (opening): centered bottom photo, hook + left-aligned channel chip above ── */
  if (framing === "A") {
    return (
      <AbsoluteFill style={{ backgroundColor: "#14151B", overflow: "hidden", opacity: endFade }}>
        <PhotoBackgroundLayer
          backgroundSrc={photoBackgroundSrc}
          framing={framing}
          zoom={zoom}
          fallbackGradient="radial-gradient(ellipse 120% 80% at 50% 68%, rgba(232, 93, 63, 0.24) 0%, rgba(20, 21, 27, 0) 75%)"
        />
        <div
          style={{
            position: "absolute",
            top: SAFE_AREA.top + 28,
            left: SAFE_AREA.horizontal,
            right: RIGHT_SAFE_PADDING,
            zIndex: 20,
            display: "flex",
            flexDirection: "column",
            gap: 14,
            ...PHOTO_HEADLINE_BOX_STYLE,
            opacity: textOpacity,
            transform: hookTransform || `translateY(${textShiftY}px)`,
            transformOrigin: "left center",
          }}
        >
          <span
            style={{
              alignSelf: "flex-start",
              fontFamily: FONTS.mono,
              fontSize: 30,
              fontWeight: 800,
              color: PALETTE.coral,
              backgroundColor: PALETTE.coralSoft,
              padding: "8px 22px",
              borderRadius: 999,
            }}
          >
            {beat.tag}
          </span>
          <div
            style={{
              fontFamily: fontFam,
              fontSize: 82,
              fontWeight: 900,
              lineHeight: 1.08,
              color: PALETTE.cream,
              textShadow: "0 4px 20px rgba(0,0,0,0.45)",
            }}
          >
            {activeHeadline}
          </div>
          <DrawAnnotation kind="underline" width={300} height={22} delayFrames={5} />

          {/* Left-aligned channel chip under headline for first 3 s */}
          {showChannelChip ? (
            <div
              style={{
                alignSelf: "flex-start",
                marginTop: 6,
                backgroundColor: "rgba(255, 255, 255, 0.10)",
                border: `2px solid ${PALETTE.coral}`,
                borderRadius: 999,
                padding: "8px 20px",
                fontFamily: FONTS.mono,
                fontSize: 24,
                fontWeight: 800,
                color: PALETTE.cream,
              }}
            >
              {channelName}
            </div>
          ) : null}
        </div>

        <AbsoluteFill
          style={{
            justifyContent: "flex-end",
            alignItems: "center",
            paddingRight: 80,
            pointerEvents: "none",
          }}
        >
          <Img
          src={cutoutSrc}
          style={{
            position: "absolute",
            bottom: 0,
            left: imgLeft,
            width: imgSize,
            height: imgSize,
            maxWidth: "none",
            objectFit: "contain",
            transform: `scale(${zoom})`,
            transformOrigin: "bottom center",
            filter: "drop-shadow(0 18px 42px rgba(0, 0, 0, 0.55))",
          }}
        />
        </AbsoluteFill>
      </AbsoluteFill>
    );
  }

  /* ── Framing B (middle pivot): tight crop centered, headline above ── */
  if (framing === "B") {
    return (
      <AbsoluteFill style={{ backgroundColor: PALETTE.darkSlate, overflow: "hidden", opacity: endFade }}>
        <PhotoBackgroundLayer
          backgroundSrc={photoBackgroundSrc}
          framing={framing}
          zoom={zoom}
          fallbackGradient="radial-gradient(circle at 46% 66%, rgba(232, 93, 63, 0.20) 0%, rgba(28, 29, 34, 0) 70%)"
        />
        <div
          style={{
            position: "absolute",
            top: SAFE_AREA.top + 32,
            left: SAFE_AREA.horizontal,
            right: RIGHT_SAFE_PADDING,
            zIndex: 20,
            display: "flex",
            flexDirection: "column",
            gap: 16,
            ...PHOTO_HEADLINE_BOX_STYLE,
            opacity: textOpacity,
            transform: `translateY(${textShiftY}px)`,
          }}
        >
          <span
            style={{
              alignSelf: "flex-start",
              fontFamily: FONTS.mono,
              fontSize: 30,
              fontWeight: 800,
              color: PALETTE.coral,
              backgroundColor: PALETTE.coralSoft,
              padding: "8px 22px",
              borderRadius: 999,
            }}
          >
            {beat.tag}
          </span>
          <div
            style={{
              fontFamily: fontFam,
              fontSize: 80,
              fontWeight: 900,
              lineHeight: 1.08,
              color: PALETTE.cream,
            }}
          >
            {activeHeadline}
          </div>
          <DrawAnnotation kind="arrow" width={140} height={38} delayFrames={4} />
        </div>

        <AbsoluteFill
          style={{
            justifyContent: "flex-end",
            alignItems: "center",
            paddingRight: 70,
            pointerEvents: "none",
          }}
        >
          <Img
            src={cutoutSrc}
            style={{
              position: "absolute",
              bottom: 0,
              left: imgLeft,
              width: imgSize,
              height: imgSize,
              maxWidth: "none",
              objectFit: "contain",
              transform: `scale(${zoom * 1.04})`,
              transformOrigin: "bottom center",
              filter: "drop-shadow(0 18px 42px rgba(0, 0, 0, 0.55))",
            }}
          />
        </AbsoluteFill>
      </AbsoluteFill>
    );
  }

  /* ── Framing C (closing): face center at ~55-65% height, head above bottom 20%, CTA card above ── */
  return (
    <AbsoluteFill style={{ backgroundColor: "#14151B", overflow: "hidden", opacity: endFade }}>
      <PhotoBackgroundLayer
        backgroundSrc={photoBackgroundSrc}
        framing={framing}
        zoom={zoom}
        fallbackGradient="radial-gradient(ellipse 100% 80% at 38% 62%, rgba(232, 93, 63, 0.25) 0%, rgba(20, 21, 27, 0) 72%)"
      />

      {/* CTA card + disclaimer above photo */}
      <div
        style={{
          position: "absolute",
          top: SAFE_AREA.top + 16,
          left: SAFE_AREA.horizontal,
          right: RIGHT_SAFE_PADDING,
          zIndex: 20,
          backgroundColor: PALETTE.cream,
          borderRadius: 30,
          padding: "26px 32px",
          boxShadow: "0 20px 52px rgba(0, 0, 0, 0.45)",
          display: "flex",
          flexDirection: "column",
          gap: 12,
          opacity: textOpacity,
          transform: `translateY(${textShiftY}px)`,
        }}
      >
        <div
          style={{
            alignSelf: "flex-start",
            fontFamily: FONTS.mono,
            fontSize: 28,
            fontWeight: 800,
            color: PALETTE.coral,
            backgroundColor: PALETTE.coralSoft,
            padding: "6px 20px",
            borderRadius: 999,
          }}
        >
          {beat.tag}
        </div>
        <div
          style={{
            fontFamily: fontFam,
            fontSize: 66,
            fontWeight: 900,
            lineHeight: 1.08,
            color: PALETTE.nearBlack,
          }}
        >
          {activeHeadline}
        </div>
        <div
          style={{
            fontFamily: FONTS.sans,
            fontSize: 34,
            fontWeight: 700,
            color: PALETTE.mutedText,
            borderTop: `2px solid ${PALETTE.creamMuted}`,
            paddingTop: 12,
          }}
        >
          {beat.disclaimer ?? "Educational only, not investment advice"}
        </div>
      </div>

      {/* Closing photo: larger scale so face sits at 55-65% height (above bottom 20% UI), shoulders bleed off bottom */}
      <AbsoluteFill
        style={{
          justifyContent: "flex-end",
          alignItems: "flex-start",
          paddingLeft: 24,
          pointerEvents: "none",
        }}
      >
        <Img
          src={cutoutSrc}
          style={{
            position: "absolute",
            bottom: 0,
            left: imgLeft,
            width: imgSize,
            height: imgSize,
            maxWidth: "none",
            objectFit: "contain",
            transform: `scale(${zoom})`,
            transformOrigin: "bottom left",
            filter: "drop-shadow(0 18px 42px rgba(0, 0, 0, 0.55))",
          }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ---- 8-Transition Container Wrapper (0.25-0.40s, zero black frames) ------

const TRANSITION_FRAMES: Record<TransitionType, number> = {
  push: 9,
  "zoom-through": 10,
  "slide-up": 9,
  iris: 10,
  wipe: 9,
  flip: 10,
  dip: 9,
  mask: 10,
};

function useContainerTransition(type: TransitionType | null): React.CSSProperties {
  const frame = useCurrentFrame();
  if (!type || type === "slide-up") {
    return {};
  }
  const durFrames = TRANSITION_FRAMES[type] ?? PUSH_FRAMES;
  if (frame >= durFrames) {
    return {};
  }
  const p = interpolate(frame, [0, durFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  switch (type) {
    case "push": {
      const x = interpolate(p, [0, 1], [CANVAS.width, 0]);
      return {
        transform: `translateX(${x}px)`,
        boxShadow: "-24px 0 48px rgba(0,0,0,0.35)",
      };
    }
    case "zoom-through": {
      const s = interpolate(p, [0, 1], [1.28, 1.0]);
      return {
        transform: `scale(${s})`,
        opacity: interpolate(p, [0, 0.4, 1], [0.15, 0.85, 1.0]),
      };
    }
    case "iris": {
      const r = interpolate(p, [0, 1], [6, 140]);
      return {
        clipPath: `circle(${r.toFixed(1)}% at 128px 350px)`,
      };
    }
    case "wipe": {
      const edge = interpolate(p, [0, 1], [-14, 114]);
      return {
        WebkitMaskImage: `linear-gradient(90deg, #000 ${edge.toFixed(1)}%, transparent ${(edge + 14).toFixed(1)}%)`,
        maskImage: `linear-gradient(90deg, #000 ${edge.toFixed(1)}%, transparent ${(edge + 14).toFixed(1)}%)`,
      };
    }
    case "flip": {
      const deg = interpolate(p, [0, 1], [72, 0]);
      return {
        transform: `perspective(1400px) rotateY(${deg.toFixed(1)}deg)`,
        opacity: interpolate(p, [0, 0.3, 1], [0.25, 0.9, 1.0]),
      };
    }
    case "mask": {
      const insetTop = interpolate(p, [0, 1], [35, 0]);
      return {
        clipPath: `inset(${insetTop.toFixed(1)}% 0% 0% 0% round 28px)`,
        opacity: interpolate(p, [0, 0.35, 1], [0.35, 0.9, 1.0]),
      };
    }
    case "dip":
    default:
      return {
        opacity: interpolate(p, [0, 1], [0.22, 1.0]),
      };
  }
}

// ---- Main Composition -------------------------------------------------------

const ClassicSyncedReel: React.FC<SyncedReelProps> = ({
  cutoutSrc,
  photoBackgroundSrc,
  audioSrc,
  beats,
  captionLanguage = "en",
  captionStyle = "bold-stroke",
  headlineLanguage = "en",
  aspectRatio = "9:16",
  cardScale = 1.0,
  showCornerAvatar = true,
  cornerAvatarPosition = "top-left",
  showSafeAreaGuide = false,
  channelName = "@FinReelTelugu",
  disclaimerText = "Educational purposes only • Not investment advice",
  layoutMode = "classic-card",
  sources = [],
  loopFriendlyEnding = false,
  cutoutFaceBox = { centerYFrac: 0.471, centerXFrac: 0.554 },
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const activeIdx = Math.max(
    0,
    beats.findIndex((b) => frame >= b.startFrame && frame < b.endFrame)
  );
  const active = beats[activeIdx] ?? beats[beats.length - 1];
  const isPhotoScene = (active?.sceneMode ?? "visual") === "photo";

  // Precompute visual run index (0, 1, ...) and run start frame for each beat
  const runIndices: number[] = [];
  const runStartFrames: number[] = [];
  let currentVisualRun = -1;
  let currentRunStart = 0;

  beats.forEach((b, idx) => {
    const mode = b.sceneMode ?? "visual";
    const prevMode = idx > 0 ? (beats[idx - 1].sceneMode ?? "visual") : null;
    if (mode === "visual") {
      if (prevMode !== "visual") {
        currentVisualRun += 1;
        currentRunStart = b.startFrame;
      }
      runIndices.push(currentVisualRun);
      runStartFrames.push(currentRunStart);
    } else {
      runIndices.push(0);
      runStartFrames.push(b.startFrame);
    }
  });

  const visualCaptions = beats
    .filter((b) => (b.sceneMode ?? "visual") === "visual")
    .map((b) => ({
      text: b.caption,
      startFrame: b.startFrame,
      endFrame: b.endFrame,
      wordTimings: b.wordTimings,
    }));

  const photoBeats = beats.filter((b) => (b.sceneMode ?? "visual") === "photo");
  const photoFramingMap = new Map<string, PhotoFraming>();
  photoBeats.forEach((b, i) => {
    if (b.photoFraming) {
      photoFramingMap.set(b.sentenceId, b.photoFraming);
    } else if (i < 2) {
      photoFramingMap.set(b.sentenceId, "A");
    } else if (i >= photoBeats.length - 2) {
      photoFramingMap.set(b.sentenceId, "C");
    } else {
      photoFramingMap.set(b.sentenceId, "B");
    }
  });

  const hasTopLeftAvatar = showCornerAvatar && cornerAvatarPosition === "top-left";
  const framesIntoVisualRun = !isPhotoScene ? frame - (runStartFrames[activeIdx] ?? 0) : 0;

  const loopOverlayOpacity =
    loopFriendlyEnding && frame >= durationInFrames - 15
      ? interpolate(frame, [durationInFrames - 15, durationInFrames - 1], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 0;

  return (
    <AbsoluteFill style={{ backgroundColor: PALETTE.darkSlate }}>
      <Audio src={staticFile(audioSrc)} volume={1.0} />

      {beats.map((b, idx) => {
        const baseDur = Math.max(1, b.endFrame - b.startFrame);
        const mode = b.sceneMode ?? "visual";
        const prevMode = idx > 0 ? (beats[idx - 1].sceneMode ?? "visual") : mode;
        const nextMode = idx < beats.length - 1 ? (beats[idx + 1].sceneMode ?? "visual") : null;
        const isModeChange = idx > 0 && mode !== prevMode;
        const nextIsPush = nextMode !== null && nextMode !== mode;

        // ONLY overlap outgoing scene when next transition is a "push" (never for slide-up content-swap!)
        const seqDur = nextIsPush ? baseDur + PUSH_FRAMES : baseDur;
        const transType: TransitionType | null =
          idx === 0 ? null : b.transitionIn ?? (isModeChange ? "push" : "slide-up");
        const framing = photoFramingMap.get(b.sentenceId) ?? "A";
        const isFinalBeat = idx === beats.length - 1;
        const isLastInSameMode = nextMode !== mode;

        return (
          <Sequence key={b.sentenceId + idx} from={b.startFrame} durationInFrames={seqDur}>
            {mode === "photo" ? (
              <PhotoSceneSequence
                beat={b}
                cutoutSrc={staticFile(cutoutSrc)}
                photoBackgroundSrc={photoBackgroundSrc ? staticFile(photoBackgroundSrc) : undefined}
                framing={framing}
                headlineLanguage={headlineLanguage}
                transitionIn={transType}
                isOpeningHook={idx === 0}
                isFinalBeat={isFinalBeat}
                channelName={channelName}
                showChannelChip={frame < 90 && idx <= 1}
                isLastInPhotoGroup={isLastInSameMode}
                cutoutFaceBox={cutoutFaceBox}
              />
            ) : (
              <VisualSceneSequence
                beat={b}
                runIndex={runIndices[idx]}
                hasTopLeftAvatar={hasTopLeftAvatar}
                headlineLanguage={headlineLanguage}
                transitionIn={transType}
                isLastInRun={isLastInSameMode}
                isFinalBeat={isFinalBeat}
                cardScale={cardScale}
                layoutMode={layoutMode}
              />
            )}
          </Sequence>
        );
      })}

      {loopOverlayOpacity > 0 && beats[0] ? (
        <AbsoluteFill style={{ opacity: loopOverlayOpacity, zIndex: 32 }}>
          <PhotoScene
            beat={beats[0]}
            cutoutSrc={staticFile(cutoutSrc)}
            framing="A"
            headlineLanguage={headlineLanguage}
            isOpeningHook={false}
            isFinalBeat={false}
            channelName={channelName}
            showChannelChip={false}
            transitionIn={null}
            isLastInPhotoGroup={true}
            cutoutFaceBox={cutoutFaceBox}
          />
        </AbsoluteFill>
      ) : null}

      {/* Corner avatar: visible ONLY in visual scenes AFTER push completes */}
      {!isPhotoScene && showCornerAvatar ? (
        <CornerAvatar
          cutoutSrc={staticFile(cutoutSrc)}
          position={cornerAvatarPosition}
          framesIntoRun={framesIntoVisualRun}
        />
      ) : null}

      <ProgressBar
        segments={5}
        currentFrame={frame}
        totalFrames={durationInFrames}
        variant={isPhotoScene ? "light" : "dark"}
      />

      {!isPhotoScene && framesIntoVisualRun >= PUSH_FRAMES ? (
        <Captions
          cues={visualCaptions}
          theme="dark"
          language={captionLanguage}
          captionStyle={captionStyle}
        />
      ) : null}

      <div
        style={{
          position: "absolute",
          top: 96,
          right: 46,
          padding: "5px 14px",
          borderRadius: 999,
          backgroundColor: "rgba(15, 17, 23, 0.56)",
          border: "1px solid rgba(255, 255, 255, 0.16)",
          color: "rgba(255, 255, 255, 0.86)",
          fontFamily: FONTS.mono,
          fontSize: 19,
          fontWeight: 700,
          letterSpacing: "0.02em",
          pointerEvents: "none",
          zIndex: 45,
        }}
      >
        {disclaimerText}
      </div>

      {sources && sources.length > 0 ? (
        <div
          style={{
            position: "absolute",
            top: 96,
            left: 46,
            maxWidth: 480,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
            padding: "5px 14px",
            borderRadius: 999,
            backgroundColor: "rgba(15, 17, 23, 0.56)",
            border: "1px solid rgba(255, 255, 255, 0.16)",
            color: "rgba(255, 255, 255, 0.86)",
            fontFamily: FONTS.mono,
            fontSize: 18,
            fontWeight: 700,
            pointerEvents: "none",
            zIndex: 45,
          }}
        >
          {`Source: ${sources.slice(0, 2).join(" • ")}`}
        </div>
      ) : null}

      <SafeAreaGuide visible={showSafeAreaGuide} />
    </AbsoluteFill>
  );
};

export const SyncedReel: React.FC<SyncedReelProps> = (props) => props.visualStyle === "animated" ? (isSupportedCompoundExample(props.beats) ? <CompoundInterestScene {...props} /> : <AnimatedExplainer {...props} />) : <ClassicSyncedReel {...props} />;

const PhotoSceneSequence: React.FC<{
  beat: VisualBeatProps;
  cutoutSrc: string;
  photoBackgroundSrc?: string;
  framing: PhotoFraming;
  headlineLanguage: "en" | "te";
  transitionIn: TransitionType | null;
  isOpeningHook: boolean;
  isFinalBeat: boolean;
  channelName: string;
  showChannelChip: boolean;
  isLastInPhotoGroup: boolean;
  cutoutFaceBox: CutoutFaceBox;
}> = ({
  beat,
  cutoutSrc,
  photoBackgroundSrc,
  framing,
  headlineLanguage,
  transitionIn,
  isOpeningHook,
  isFinalBeat,
  channelName,
  showChannelChip,
  isLastInPhotoGroup,
  cutoutFaceBox,
}) => {
  const containerStyle = useContainerTransition(transitionIn);
  return (
    <AbsoluteFill style={containerStyle}>
      <PhotoScene
        beat={beat}
        cutoutSrc={cutoutSrc}
        photoBackgroundSrc={photoBackgroundSrc}
        framing={framing}
        headlineLanguage={headlineLanguage}
        isOpeningHook={isOpeningHook}
        isFinalBeat={isFinalBeat}
        channelName={channelName}
        showChannelChip={showChannelChip}
        transitionIn={transitionIn}
        isLastInPhotoGroup={isLastInPhotoGroup}
        cutoutFaceBox={cutoutFaceBox}
      />
    </AbsoluteFill>
  );
};

const VisualSceneSequence: React.FC<{
  beat: VisualBeatProps;
  runIndex: number;
  hasTopLeftAvatar: boolean;
  headlineLanguage: "en" | "te";
  transitionIn: TransitionType | null;
  isLastInRun: boolean;
  isFinalBeat: boolean;
  cardScale?: number;
  layoutMode?: string;
}> = ({ beat, runIndex, hasTopLeftAvatar, headlineLanguage, transitionIn, isLastInRun, isFinalBeat, cardScale, layoutMode }) => {
  const containerStyle = useContainerTransition(transitionIn);
  return (
    <AbsoluteFill style={containerStyle}>
      <VisualScene
        beat={beat}
        runIndex={runIndex}
        hasTopLeftAvatar={hasTopLeftAvatar}
        headlineLanguage={headlineLanguage}
        transitionIn={transitionIn}
        isLastInRun={isLastInRun}
        isFinalBeat={isFinalBeat}
        cardScale={cardScale}
        layoutMode={layoutMode}
      />
    </AbsoluteFill>
  );
};
