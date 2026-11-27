import assert from "node:assert/strict";
import { CANVAS, SAFE_AREA, pickMotionDirection } from "../src/tokens.ts";

// 1. Exact 9:16 canvas check
assert.equal(CANVAS.width / CANVAS.height, 9 / 16, "Canvas must be exact 9:16");
assert.equal(CANVAS.width, 1080);
assert.equal(CANVAS.height, 1920);
assert.equal(CANVAS.fps, 30);

// 2. Safe area checks (Shorts & Reels UI clearance: >= 12% top, >= 20% bottom)
assert.ok(SAFE_AREA.top >= Math.ceil(CANVAS.height * 0.12), "Top safe area must be >= 12% (231px)");
assert.ok(SAFE_AREA.bottom >= Math.ceil(CANVAS.height * 0.2), "Bottom safe area must be >= 20% (384px)");
assert.ok(SAFE_AREA.horizontal >= 64, "Horizontal safe area must be >= 64px");

// 3. Motion seed determinism
assert.equal(pickMotionDirection(0), "zoom-in");
assert.equal(pickMotionDirection(1), "zoom-out");
assert.equal(pickMotionDirection(2), "pan-left");
assert.equal(pickMotionDirection(3), "pan-right");

// 4. Caption cues must be 2-4 words and fit comfortably within safe area width
const sampleCues = [
  { text: "Why SIP beats FD", startFrame: 0, endFrame: 45 },
  { text: "over ten years", startFrame: 45, endFrame: 90 },
  { text: "with steady compounding", startFrame: 90, endFrame: 120 },
  { text: "Small monthly steps", startFrame: 120, endFrame: 170 },
  { text: "grow given time", startFrame: 170, endFrame: 225 },
  { text: "Comment SIP below", startFrame: 225, endFrame: 300 },
];
const maxSafeWidthPx = CANVAS.width - SAFE_AREA.horizontal * 2;
assert.ok(maxSafeWidthPx >= 900);
for (const cue of sampleCues) {
  const words = cue.text.trim().split(/\s+/);
  assert.ok(words.length >= 2 && words.length <= 4, `Caption must be 2-4 words: "${cue.text}"`);
  // At 40px fontSize + 52px horizontal padding, <= 28 chars safely fits inside 952px
  assert.ok(cue.text.length <= 28, `Caption too wide for safe area: "${cue.text}"`);
}

console.log("Safe-area, 9:16, motion-seed, and caption checks passed!");
