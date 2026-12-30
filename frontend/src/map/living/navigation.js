import * as T from "three";
import original from "../../../../bundled/terrain/obsidian-v1/board.json";

export function createNavigation(board = original) {
  const { cells, rope, positions, grid } = board;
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
    const support = token.surface?.startsWith("relief-") ? "court" : (token.surface ?? "court");
    return cells.findIndex(
      (c) => (board.relief || board.placement === "lift" || c.on === support) && c.x === x && c.y === y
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
    const column = (x >= 26 ? "A" : "") + String.fromCharCode(65 + (x % 26));
    return (
      labels[c.on] +
      " · " +
      column +
      Math.ceil(grid.rows / 2 - c.y) +
      " · " +
      (h ? "+" + Math.round(h * 10) / 10 : 0) +
      " ft"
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
  const isRope = (a, b) => a !== b && rope.includes(a) && rope.includes(b);
  // Preview only. The server rechecks both occupancy and the board version on drop.
  function reachable(start, model, taken) {
    if (board.placement === "lift")
      return new Map(
        cells.flatMap((_, i) => (taken.has(i) || i === start ? [] : [[i, start < 0 ? [i] : [start, i]]]))
      );
    if (start < 0) return new Map(cells.flatMap((_, i) => (taken.has(i) ? [] : [[i, [i]]])));
    const via = new Map([[start, [start]]]),
      dist = new Map([[start, 0]]),
      q = [start];
    while (q.length) {
      q.sort((u, v) => dist.get(v) - dist.get(u) || v - u);
      const i = q.pop();
      let neigh = cells[i].next;
      if (["azure", "red"].includes(model) && rope.includes(i))
        neigh = neigh.concat([rope[1 - rope.indexOf(i)]]);
      for (const j of neigh) {
        if (taken.has(j)) continue;
        const ascent = board.relief ? 4 * Math.abs(cells[i].z - cells[j].z) : 0;
        const d = dist.get(i) + (isRope(i, j) ? 6 : 1 + ascent);
        if (d < (dist.get(j) ?? Infinity)) {
          dist.set(j, d);
          via.set(j, [...via.get(i), j]);
          q.push(j);
        }
      }
    }
    via.delete(start);
    return via;
  }
  // Keep the base above the leading edge of each tread. The rope has distinct
  // boarding and dismount points so climbing follows the visible strand.
  function linePath(path) {
    const out = [ground(path[0])];
    if (board.placement === "lift" && path.length === 2) {
      const a = out[0],
        b = ground(path[1]);
      const lift = Math.min(3.35, 0.53 + 0.32 * a.distanceTo(b));
      for (let i = 1; i <= 12; i++) {
        const t = i / 12,
          p = a.clone().lerp(b, t);
        p.y += lift * Math.sin(t * Math.PI);
        out.push(p);
      }
      return out;
    }
    for (let i = 1; i < path.length; i++) {
      const a = ground(path[i - 1]);
      const b = ground(path[i]);
      if (isRope(path[i - 1], path[i])) {
        const strand = [new T.Vector3(-1.16, 0.22, -5.43), new T.Vector3(-1.16, 5.08, -5.43)];
        if (a.y > b.y) strand.reverse();
        out.push(...strand);
      } else if (Math.abs(b.y - a.y) > 0.2) {
        out.push(
          a
            .clone()
            .lerp(b, a.y < b.y ? 0.06 : 0.94)
            .setY(Math.max(a.y, b.y))
        );
      }
      out.push(b);
    }
    return out;
  }
  return { cells, positions, grid, ground, cellOf, describe, hits, reachable, isRope, linePath };
}
export const { positions, ground, grid } = createNavigation();
