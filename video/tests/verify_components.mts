import assert from "node:assert/strict";
import { CANVAS, SAFE_AREA, pickMotionDirection } from "../src/tokens.ts";
import { isSupportedCompoundExample } from "../src/compoundExample.ts";
import { planScene } from "../src/scenePlanner.ts";

const topicCases = [
  ['Inflation makes everyday prices higher.', 'inflation'],
  ['Save ₹500 each month for emergencies.', 'savings'],
  ['Pay your credit card debt on time.', 'debt'],
  ['Check monthly subscriptions.', 'subscription'],
  ['List your monthly expenses in a budget.', 'budget'],
  ['Your salary arrives in your account.', 'income'],
  ['A mutual fund invests in shares.', 'investment'],
  ['Investments can go down as well as up.', 'investment'],
  ['An emergency fund can help with unexpected expenses.', 'savings'],
  ['She keeps her savings in a bank account.', 'bank'],
  ['She checks her bank account and spots two monthly services.', 'bank'],
  ['She saves coins in a piggy bank.', 'savings'],
  ['Keep your deposit in the bank.', 'bank'],
  ['Rent can affect the cost of a home.', 'home'],
  ['Compare grocery prices before shopping.', 'shopping'],
  ['Returns are not guaranteed.', 'risk'],
  ['The plan takes several years.', 'time'],
  ['Why does this happen?', 'discussion'],
] as const;
for (const [caption,kind] of topicCases) assert.equal(planScene({caption},0).kind,kind,caption);
assert.deepEqual(planScene({caption:'Save ₹500 each month.'},0).amounts,['₹500']);
assert.deepEqual(planScene({caption:'Save ₹500, then ₹1,000.'},0).amounts,['₹500','₹1,000']);
assert.deepEqual(planScene({caption:'There is no quoted amount.'},0).amounts,[]);
assert.equal(planScene({caption:'Withdraw savings when needed.'},0).action,'take');
assert.notEqual(planScene({caption:'Saving is useful.'},0,3).layout,planScene({caption:'Saving is useful.'},1,3).layout);
const metadataWithOtherNumbers={caption:'A savings plan.',data:{unrelatedAmount:'₹1,00,000'}};
assert.deepEqual(planScene(metadataWithOtherNumbers,0).amounts,[]);

const exampleSentences = [
  'Maya puts ₹1,000 into an account for a simple two-year example.',
  'Imagine the account earns 10% interest once a year, with no withdrawals or fees.',
  'After the first year, she earns ₹100 in interest.', 'Her balance becomes ₹1,100.',
  'In the second year, interest is calculated on the full ₹1,100—not just the original ₹1,000.',
  'She earns ₹110, bringing the balance to ₹1,210.',
  'The extra ₹10 came from earning interest on the first year’s interest.',
  'That is how compounding works: the balance can grow on both the original money and previously earned interest.',
  'This is an illustration, not a guaranteed return.',
  'Actual rates, compounding frequency, taxes and fees can change the result.',
];
const exampleBeats=exampleSentences.map((caption,i)=>({sentenceId:`s${i+1}`,caption}));
assert.equal(isSupportedCompoundExample(exampleBeats), true);
assert.equal(isSupportedCompoundExample(exampleBeats.map(b=>({...b,caption:b.caption.replace('₹1,210','₹1,500')}))), false);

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
