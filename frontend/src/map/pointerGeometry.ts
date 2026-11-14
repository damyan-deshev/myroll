export type MapPoint = { x: number; y: number };
export type MapBounds = { left: number; top: number; width: number; height: number };
export type MapSize = { width: number; height: number };

export function clientToMapPoint(bounds: MapBounds, size: MapSize, client: MapPoint, clamp = true): MapPoint | null {
  if (bounds.width <= 0 || bounds.height <= 0 || size.width <= 0 || size.height <= 0) return null;
  const x = ((client.x - bounds.left) / bounds.width) * size.width;
  const y = ((client.y - bounds.top) / bounds.height) * size.height;
  return clamp ? { x: Math.max(0, Math.min(size.width, x)), y: Math.max(0, Math.min(size.height, y)) } : { x, y };
}

export function tokenDragPatch(
  kind: "move" | "resize",
  token: MapPoint & MapSize & { rotation: number },
  start: MapPoint,
  point: MapPoint,
  map: MapSize
): Partial<MapPoint & MapSize> {
  const dx = point.x - start.x;
  const dy = point.y - start.y;
  if (kind === "move") {
    return { x: Math.max(0, Math.min(map.width, token.x + dx)), y: Math.max(0, Math.min(map.height, token.y + dy)) };
  }
  // The resize handle rotates with the token; resolve movement in its local axes.
  const angle = (token.rotation * Math.PI) / 180;
  return {
    width: Math.max(8, Math.min(1000, token.width + 2 * (dx * Math.cos(angle) + dy * Math.sin(angle)))),
    height: Math.max(8, Math.min(1000, token.height + 2 * (-dx * Math.sin(angle) + dy * Math.cos(angle))))
  };
}
