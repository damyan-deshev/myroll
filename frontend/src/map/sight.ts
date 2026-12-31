import type { Landing, PlayerDisplayState } from "../types";

export type Grid = { cols: number; rows: number; size: number; left: number; top: number; feet: number };
export type Sight = Grid & { depth: number; data: string; veils: number[] };
export type Source = {
  kind: "light" | "dark" | "dim" | "magic" | "fog" | "reveal" | "hide";
  radius: number;
  fringe: number;
  magical: boolean;
  blocks_light: boolean;
  blocks_sight: boolean;
};
export type Zone = Source & { x: number; y: number; layer: number };
export type Senses = {
  shares: boolean;
  blind: boolean;
  dark: number;
  true_sight: number;
  devil: number;
  blindsight: number;
  source: Source | null;
};
export type Panel = {
  key: string;
  kind: "wall" | "door" | "window";
  x: number;
  y: number;
  end_x: number;
  end_y: number;
  base: number;
  height: number;
};
export type SheetSense = "dark" | "devil" | "true_sight" | "blindsight" | "blind";
export type Draft = {
  inherit?: Record<string, SheetSense[]>;
  version: string;
  clear_memory?: boolean;
  config: {
    mode: "manual" | "party" | "single";
    focus: string;
    ambient: "day" | "dim" | "dark";
    feet: number;
    memory: boolean;
    tracing: boolean;
    removed: string[];
    converted: string[];
    horizon: number;
    open_veils: string[];
    opened: string[];
    walls: Panel[];
    zones: Zone[];
  };
  actors: Record<string, Senses>;
};
export type VisionEditor = Draft & {
  grid: Grid;
  kind: string;
  flat: boolean;
  edges: Panel[];
  characters: Record<string, string>;
  sheets?: Record<string, { values: Partial<Pick<Senses, SheetSense>>; overrides: SheetSense[] }>;
  veils: { key: string; label: string; distance: number }[];
};
export type Preview = {
  field: Sight;
  current: string[];
  target?: { x: number; y: number; layer: number } | null;
};
export type Look = Landing & { token_id: string };
export type SavedVision = { editor: VisionEditor; player_display: PlayerDisplayState | null };

export function decodeField(s: Sight, width: number, height: number) {
  const { cols, rows, depth, size, top, left } = s;
  if (
    ![cols, rows, depth, size].every((n) => Number.isSafeInteger(n) && n > 0) ||
    cols * rows > 40000 ||
    depth > 8 ||
    !Number.isFinite(left) ||
    !Number.isFinite(top) ||
    left > 0 ||
    top > 0 ||
    left <= -size ||
    top <= -size ||
    Math.ceil((width - left) / size) !== cols ||
    Math.ceil((height - top) / size) !== rows
  )
    throw Error("Invalid sight extent");
  const bytes = Uint8Array.from(atob(s.data), (c) => c.charCodeAt(0));
  if (bytes.length !== cols * rows * depth * 2) throw Error("Invalid sight layers");
  for (let i = 0; i < bytes.length; i += 2) {
    if (bytes[i] > 5 || ((i < cols * rows * 2 || bytes[i]) && !bytes[i + 1]))
      throw Error("Invalid sight sample");
  }
  return bytes;
}

// Actor tones and the map use the same ordinal scale. Only the base sheet
// samples the bitmap. Higher floors never unmask the underlying art.
export function gradePlan(ctx: CanvasRenderingContext2D, s: Sight, w: number, h: number) {
  const packed = decodeField(s, w, h);
  // An elevated observer can see a platform without seeing the raster
  // underneath. Use a neutral raised tile and keep all lower pixels private.
  const cells = s.rows * s.cols;
  const upper = new Uint8Array(cells);
  for (let i = cells; i < cells * s.depth; i++) {
    const p = i % cells;
    upper[p] = Math.max(upper[p], packed[2 * i]);
  }
  const image = ctx.getImageData(0, 0, w, h),
    rgba = image.data;
  const xs = Array.from({ length: w }, (_, x) => Math.floor((x + 0.5 - s.left) / s.size));
  for (let y = 0; y < h; y++) {
    const row = Math.floor((y + 0.5 - s.top) / s.size) * s.cols;
    for (let x = 0, i = y * w * 4; x < w; x++, i += 4) {
      const tone = packed[2 * (row + xs[x])] ?? 0;
      if (tone === 5) continue;
      const l = 0.27 * rgba[i] + 0.65 * rgba[i + 1] + 0.08 * rgba[i + 2];
      const above = upper[row + xs[x]];
      if (tone < 2 && above > tone) {
        const u = (x + 0.5 - s.left) % s.size,
          v = (y + 0.5 - s.top) % s.size;
        const edge = Math.min(u, v, s.size - u, s.size - v) < s.size * 0.035;
        const shade = [0, 25, 40, 70, 83, 115][above] * (edge ? 0.67 : 1);
        rgba[i] = shade;
        rgba[i + 1] = shade + (above === 3 ? 0 : 9);
        rgba[i + 2] = shade + (above === 3 ? 0 : 13);
      } else if (tone < 2) {
        const shade = tone ? l * 0.21 + 9 : 0;
        rgba[i] = 5 + shade;
        rgba[i + 1] = 10 + shade;
        rgba[i + 2] = 15 + shade;
      } else if (tone === 4) {
        rgba[i] *= 0.64;
        rgba[i + 1] *= 0.64;
        rgba[i + 2] *= 0.7;
      } else {
        const shade = tone === 2 ? 35 : 13 + l * 0.68;
        rgba[i] = shade;
        rgba[i + 1] = shade;
        rgba[i + 2] = shade;
      }
      rgba[i + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
}
