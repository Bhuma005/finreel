import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Captions, type CaptionCue } from "./components/Captions";
import { FullScreenCard } from "./components/FullScreenCard";
import { PhotoLayer } from "./components/PhotoLayer";
import { ProgressBar } from "./components/ProgressBar";
import { SafeAreaGuide } from "./components/SafeAreaGuide";
import { TopCard } from "./components/TopCard";
import { BarChart, type BarItem } from "./components/cards/BarChart";
import { BigNumber } from "./components/cards/BigNumber";
import { Checklist } from "./components/cards/Checklist";
import { Comparison } from "./components/cards/Comparison";
import { Timeline } from "./components/cards/Timeline";

export type SampleReelProps = {
  backgroundSrc: string;
  cutoutSrc: string;
  audioSrc: string;
  seed: number;
  hookHeader: string;
  hookTag: string;
  bars: BarItem[];
  bigNumberValue: number;
  bigNumberLabel: string;
  fullScreenHeadline: string;
  fullScreenHighlight: string;
  fullScreenEyebrow: string;
  ctaHeader: string;
  ctaTag: string;
  ctaItems: string[];
  captions: CaptionCue[];
  captionLanguage?: "en" | "te";
  showSafeAreaGuide?: boolean;
  audioVolume?: number;
  durationInFramesOverride?: number;
};

export const SampleReel: React.FC<SampleReelProps> = ({
  backgroundSrc,
  cutoutSrc,
  audioSrc,
  seed,
  hookHeader,
  hookTag,
  bars,
  bigNumberValue,
  bigNumberLabel,
  fullScreenHeadline,
  fullScreenHighlight,
  fullScreenEyebrow,
  ctaHeader,
  ctaTag,
  ctaItems,
  captions,
  captionLanguage = "en",
  showSafeAreaGuide = false,
  audioVolume = 1.0,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const layout1End = Math.round(durationInFrames * 0.40);
  const layout2End = Math.round(durationInFrames * 0.75);
  const isFullScreen = frame >= layout1End && frame < layout2End;

  return (
    <AbsoluteFill>
      <Audio src={staticFile(audioSrc)} volume={audioVolume} />

      {/* Layout 1: Photo + TopCard (BarChart -> BigNumber) */}
      <Sequence from={0} durationInFrames={layout1End}>
        <PhotoLayer
          backgroundSrc={staticFile(backgroundSrc)}
          cutoutSrc={staticFile(cutoutSrc)}
          seed={seed}
        />
        <Sequence from={0} durationInFrames={Math.round(layout1End * 0.55)}>
          <TopCard header={hookHeader} tag={hookTag}>
            <BarChart
              items={bars}
              caption="Invested at the start of each month, illustrative, not guaranteed."
            />
          </TopCard>
        </Sequence>
        <Sequence from={Math.round(layout1End * 0.55)} durationInFrames={layout1End - Math.round(layout1End * 0.55)}>
          <TopCard header={hookHeader} tag="10 YRS">
            <BigNumber
              value={bigNumberValue}
              prefix="₹"
              label={bigNumberLabel}
              sublabel="Invested at the start of each month, illustrative, not guaranteed."
            />
          </TopCard>
        </Sequence>
      </Sequence>

      {/* Layout 2: FullScreenCard cream scene */}
      <Sequence from={layout1End} durationInFrames={layout2End - layout1End}>
        <FullScreenCard
          eyebrow={fullScreenEyebrow}
          headline={fullScreenHeadline}
          highlightWord={fullScreenHighlight}
          compactCard={
            <Comparison
              left={{ title: "FD", metric: "6.5%", note: "Steady, lower growth" }}
              right={{ title: "SIP", metric: "12%", note: "Compounds faster", winner: true }}
            />
          }
        />
      </Sequence>

      {/* Layout 3: Photo + CTA Card */}
      <Sequence from={layout2End} durationInFrames={durationInFrames - layout2End}>
        <PhotoLayer
          backgroundSrc={staticFile(backgroundSrc)}
          cutoutSrc={staticFile(cutoutSrc)}
          seed={seed + 1}
        />
        <TopCard header={ctaHeader} tag={ctaTag}>
          <Checklist items={ctaItems} />
          <div style={{ marginTop: 14 }}>
            <Timeline steps={[{ marker: "STEP 1", text: "Comment SIP for the guide" }]} />
          </div>
        </TopCard>
      </Sequence>

      {/* Top segmented progress bar */}
      <ProgressBar
        segments={4}
        currentFrame={frame}
        totalFrames={durationInFrames}
        variant={isFullScreen ? "light" : "dark"}
      />

      {/* Safe-area captions */}
      <Captions
        cues={captions}
        theme={isFullScreen ? "light" : "dark"}
        language={captionLanguage}
      />

      {/* Toggleable safe-area guide */}
      <SafeAreaGuide visible={showSafeAreaGuide} />
    </AbsoluteFill>
  );
};
