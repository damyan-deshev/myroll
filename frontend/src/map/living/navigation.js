import { word } from "./witchlight/words";
import * as T from "three";
import original from "../../../../bundled/terrain/obsidian-v1/board.json";

export function createNavigation(board = original) {
  const { cells, positions, grid } = board;
  const labels = board.labels ?? {
    court: "Двор",
    west: "Западно стълбище",
    bridge: "Мост",
    east: "Източно стълбище",
    gallery: "Галерия"
  };
  function cellOf(token) {
    const x = Math.floor(token.x / grid.pxPerCell) + 0.5 - grid.cols / 2;
    const y = grid.rows / 2 - Math.floor(token.y / grid.pxPerCell) - 0.5;
    const support = !board.pack && token.surface?.startsWith("relief-") ? "court" : (token.surface ?? "court");
    return cells.findIndex(
      (c) => (board.relief || (board.placement === "lift" && board.single!==false) || c.on === support) && c.x === x && c.y === y
    );
  }
  function ground(i) {
    const c = cells[i],
      p = new T.Vector3(c.x, c.z, -c.y);
    if (board === original && c.on === "court" && Math.hypot(p.x, p.z + 1.35) < 1.76) p.y += 0.064;
    return p;
  }
  function describe(i) {
    if (i < 0) return "За поставяне";
    const c = cells[i],
      h = c.z * grid.feetPerCell;
    const x = Math.floor(c.x + grid.cols / 2);
    const column = (x >= 26 ? String.fromCharCode(64 + Math.floor(x / 26)) : "") + String.fromCharCode(65 + (x % 26));
    return (
      (board.realm ? word(labels[c.on]??"") : labels[c.on]) +
      " · " +
      column +
      Math.ceil(grid.rows / 2 - c.y) +
      " · " +
      (h ? "+" + Math.round(h * 10) / 10 : 0) +
      (board.realm || (board.placement === "lift" && board.single!==false) ? " фута" : " ft")
    );
  }
  // A solid but unusable tile blocks drops onto the floor underneath by default.
  const targets = cells.map((c, i) => ({ ...c, i }));
  for (const p of board.surfaces) {
    const [x0, y0, x1, y1] = p.bounds;
    for (let a = x0; a < x1; a++)
      for (let b = y0; b < y1; b++)
        if (!cells.some((c) => c.x === a + 0.5 && c.y === b + 0.5 && c.on === p.id))
          targets.push({ x: a + 0.5, y: b + 0.5, z: p.z, level: p.level, on: p.id, i: -1 });
  }
  function hits(ray, layer) {
    const h = [],
      p = new T.Vector3();
    for (const c of targets) {
      if (layer >= 0 && c.level !== layer) continue;
      const s = (c.z - ray.origin.y) / ray.direction.y;
      if (!Number.isFinite(s) || s < 0) continue;
      ray.at(s, p);
      if (Math.abs(p.x - c.x) < 0.5 && Math.abs(p.z + c.y) < 0.5) h.push([s, c.i]);
    }
    h.sort((a, b) => a[0] - b[0]);
    return h.filter((it, k) => it[1] !== -1 || k === 0).map((u) => u[1]);
  }
  return { cells, positions, grid, ground, cellOf, describe, hits };
}

// In a cropped cell the centre of its visible part is still on the artwork.
export function tableLanding(x, y, width, height, grid) {
  if (!grid?.visible || !(grid.size_px > 0)) return { x, y };
  const size = grid.size_px;
  function centre(v, length, offset) {
    const start = offset + size * Math.floor((v - offset) / size);
    return (Math.max(0, start) + Math.min(length, start + size)) / 2;
  }
  return { x: centre(x, width, grid.offset_x), y: centre(y, height, grid.offset_y) };
}
export const { positions, ground, grid } = createNavigation();
