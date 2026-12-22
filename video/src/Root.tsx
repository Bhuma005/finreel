import "./fonts";
import React from "react";
import { Composition } from "remotion";
import { CoverCard, type CoverCardProps } from "./components/CoverCard";
import { SampleReel, type SampleReelProps } from "./SampleReel";
import { SyncedReel, type SyncedReelProps } from "./SyncedReel";
import { CANVAS } from "./tokens";
import { ExplainerDemo } from "./ExplainerDemo";
import { FinanceExplainer } from "./FinanceExplainer";
import financeTiming from './finance_timing.json';
import storyTiming from './educational_timing.json';
import { StoryExplainer } from './StoryExplainer';
import inflationTiming from './inflation_test_timing.json';
import { InflationAnimationTest } from './InflationAnimationTest';

export const DEFAULT_SAMPLE_PROPS: SampleReelProps = {
  backgroundSrc: "me.jpg",
  cutoutSrc: "me_cutout.png",
  audioSrc: "placeholder_tone.wav",
  seed: 1,
  hookHeader: "SIP vs FD",
  hookTag: "₹5,000 / MO",
  bars: [
    { label: "FD 6.5%", value: 840000, displayValue: "₹8.4L" },
    { label: "SIP 12%", value: 1160000, displayValue: "₹11.6L", highlight: true },
  ],
  bigNumberValue: 1161695,
  bigNumberLabel: "Potential 10-year SIP corpus",
  fullScreenEyebrow: "THE REAL DIFFERENCE",
  fullScreenHeadline: "Small steps grow given time",
  fullScreenHighlight: "given time",
  ctaHeader: "Want the guide?",
  ctaTag: "SAVE THIS",
  ctaItems: ["Start with ₹500/month", "Stay consistent 10+ years"],
  captions: [
    { text: "Why SIP beats FD", startFrame: 0, endFrame: 45 },
    { text: "over ten years", startFrame: 45, endFrame: 90 },
    { text: "with steady compounding", startFrame: 90, endFrame: 120 },
    { text: "Small monthly steps", startFrame: 120, endFrame: 170 },
    { text: "grow given time", startFrame: 170, endFrame: 225 },
    { text: "Comment SIP below", startFrame: 225, endFrame: 300 },
  ],
  captionLanguage: "en",
  showSafeAreaGuide: false,
};

export const DEFAULT_SYNCED_PROPS: SyncedReelProps = {
  cutoutSrc: "me_cutout.png",
  audioSrc: "sample_voice.wav",
  seed: 1,
  durationInFrames: 1410,
  beats: [
    {
      sentenceId: "s1",
      beat: "hook",
      startFrame: 0,
      endFrame: 90,
      caption: "₹5,000/mo: RD vs SIP?",
      header: "SIP vs RD",
      tag: "10 YRS",
      component: "BigNumber",
      data: { value: 5000, prefix: "₹", label: "Monthly investment for 10 years" },
      photoMode: "full_zoom",
    },
  ],
  captionLanguage: "en",
};

export const DEFAULT_COVER_PROPS: CoverCardProps = {
  cutoutSrc: "me_cutout.png",
  tag: "10 YRS",
  bigNumber: "₹11.6L",
  title: "Bank RD vs Equity SIP",
  subtitle: "₹5,000/mo compared • Educational only",
  channelName: "@FinReelTelugu",
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition id="ExplainerDemo" component={ExplainerDemo} durationInFrames={420} fps={30} width={720} height={1280} />
      <Composition id="FinanceExplainer" component={FinanceExplainer} durationInFrames={Math.ceil(financeTiming.duration*24)} fps={24} width={540} height={960} />
      <Composition id="StoryExplainer" component={StoryExplainer} durationInFrames={Math.ceil(storyTiming.duration*24)} fps={24} width={540} height={960} />
      <Composition id="InflationAnimationTest" component={InflationAnimationTest} durationInFrames={Math.ceil(inflationTiming.duration*24)} fps={24} width={540} height={960} />
      <Composition
        id="CoverCard"
        component={CoverCard as any}
        durationInFrames={1}
        fps={CANVAS.fps}
        width={CANVAS.width}
        height={CANVAS.height}
        defaultProps={DEFAULT_COVER_PROPS}
      />
      <Composition
        id="SampleReel"
        component={SampleReel}
        durationInFrames={300}
        fps={CANVAS.fps}
        width={CANVAS.width}
        height={CANVAS.height}
        defaultProps={DEFAULT_SAMPLE_PROPS}
        calculateMetadata={({ props }) => ({
          durationInFrames: props.durationInFramesOverride ?? 300,
        })}
      />
      <Composition
        id="SyncedReel"
        component={SyncedReel}
        durationInFrames={1410}
        fps={CANVAS.fps}
        width={CANVAS.width}
        height={CANVAS.height}
        defaultProps={DEFAULT_SYNCED_PROPS}
        calculateMetadata={({ props }) => {
          const ar = props.aspectRatio ?? "9:16";
          const width = ar === "16:9" ? 1920 : 1080;
          const height = ar === "16:9" ? 1080 : ar === "1:1" ? 1080 : 1920;
          return {
            durationInFrames: props.durationInFrames ?? 1410,
            width,
            height,
          };
        }}
      />
    </>
  );
};
