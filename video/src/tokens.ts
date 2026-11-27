export const CANVAS = {
  width: 1080,
  height: 1920,
  fps: 30,
} as const;

/**
 * Safe area margins for YouTube Shorts & Instagram Reels UI overlays (at 1080x1920):
 * - Top >= 12% of 1920 (230.4px) -> 232px
 * - Bottom >= 20% of 1920 (384px) -> 392px
 */
export const SAFE_AREA = {
  top: 232,
  bottom: 392,
  horizontal: 68,
} as const;

export const PALETTE = {
  cream: "#F7F3E9",
  creamMuted: "#EDE6D6",
  nearBlack: "#121214",
  darkSlate: "#1C1D22",
  mutedBar: "#7A766E",
  coral: "#E85D3F",
  coralSoft: "#FBE5DF",
  mutedText: "#524F4A",
  white: "#FFFFFF",
  progressGradient: "linear-gradient(90deg, #EC4899 0%, #A855F7 55%, #7C3AED 100%)",
  progressTrack: "rgba(255, 255, 255, 0.24)",
  progressTrackLight: "rgba(18, 18, 20, 0.14)",
} as const;

export const FONTS = {
  serif: "'Instrument Serif', Georgia, serif",
  mono: "'JetBrains Mono', monospace",
  sans: "'Plus Jakarta Sans', 'Noto Sans Telugu', sans-serif",
  telugu: "'Noto Sans Telugu', 'Plus Jakarta Sans', sans-serif",
} as const;

export type MotionDirection = "zoom-in" | "zoom-out" | "pan-left" | "pan-right";

export function pickMotionDirection(seed: number): MotionDirection {
  const directions: MotionDirection[] = ["zoom-in", "zoom-out", "pan-left", "pan-right"];
  const idx = Math.abs(Math.floor(seed)) % directions.length;
  return directions[idx];
}
