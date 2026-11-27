import "./fonts";
import React from "react";
import { Composition } from "remotion";
import { SampleReel, type SampleReelProps } from "./SampleReel";
import { CANVAS } from "./tokens";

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

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="SampleReel"
      component={SampleReel}
      durationInFrames={300}
      fps={CANVAS.fps}
      width={CANVAS.width}
      height={CANVAS.height}
      defaultProps={DEFAULT_SAMPLE_PROPS}
    />
  );
};
