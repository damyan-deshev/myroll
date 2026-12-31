import { HeroFigure } from "./living/HeroFigure";
import { gradePlan } from "./sight";
import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { WifiOff } from "lucide-react";

import type { MapRenderPayload, PublicMapToken } from "../types";

function gridLinePositions(length: number, size: number, offset: number): number[] {
  if (!Number.isFinite(length) || !Number.isFinite(size) || size <= 0) return [];
  const positions: number[] = [];
  let start = offset % size;
  if (start < 0) start += size;
  for (let position = start; position <= length; position += size) positions.push(position);
  return positions.slice(0, 1000);
}

function mapStageSize(
  payload: MapRenderPayload,
  containerSize: { width: number; height: number } | null
): { width: number; height: number } {
  const fallback = { width: payload.width, height: payload.height };
  if (!containerSize || containerSize.width <= 0 || containerSize.height <= 0) return fallback;
  if (payload.fit_mode === "stretch") {
    return { width: containerSize.width, height: containerSize.height };
  }
  const scaleX = containerSize.width / payload.width;
  const scaleY = containerSize.height / payload.height;
  const scale =
    payload.fit_mode === "fill"
      ? Math.max(scaleX, scaleY)
      : payload.fit_mode === "actual_size"
        ? Math.min(1, scaleX, scaleY)
        : Math.min(scaleX, scaleY);
  return {
    width: payload.width * scale,
    height: payload.height * scale
  };
}

function drawFoggedMap(canvas: HTMLCanvasElement, payload: MapRenderPayload, renderMode: "gm" | "player", onFailure: () => void) {
  const image = new Image();
  const mask = new Image();
  image.crossOrigin = mask.crossOrigin = "anonymous";
  let cancelled = false;

  function draw() {
    if (cancelled) return;
    const { width, height, grid } = payload;
    const sight = payload.fog?.sight;
    if (!sight && (mask.naturalWidth !== width || mask.naturalHeight !== height)) throw Error("Mismatched fog mask");
    const layer = document.createElement("canvas");
    if (!sight) {
      layer.width = width;
      layer.height = height;
      const maskContext = layer.getContext("2d")!;
      maskContext.drawImage(mask, 0, 0);
      const pixels = maskContext.getImageData(0, 0, width, height);
      for (let i = 0; i < pixels.data.length; i += 4) {
        const covered = pixels.data[i] < 128;
        pixels.data[i] = 5;
        pixels.data[i + 1] = 8;
        pixels.data[i + 2] = 12;
        pixels.data[i + 3] = covered ? (renderMode === "gm" ? 173 : 255) : 0;
      }
      maskContext.putImageData(pixels, 0, 0);
    }

    // Composite off screen so a bad mask can never flash the source image.
    const frame = document.createElement("canvas");
    frame.width = width;
    frame.height = height;
    const ctx = frame.getContext("2d")!;
    ctx.drawImage(image, 0, 0, width, height);
    if (renderMode === "player" && grid.visible) {
      ctx.strokeStyle = grid.color;
      ctx.globalAlpha = grid.opacity;
      ctx.beginPath();
      for (const x of gridLinePositions(width, grid.size_px, grid.offset_x)) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
      }
      for (const y of gridLinePositions(height, grid.size_px, grid.offset_y)) {
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
      }
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    if (sight) gradePlan(ctx, sight, width, height);
    else ctx.drawImage(layer, 0, 0);
    canvas.getContext("2d")!.drawImage(frame, 0, 0);
    canvas.dataset.fog = String(payload.fog!.revision);
  }

  function load(img: HTMLImageElement, url: string) {
    return new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = reject;
      img.src = url;
    });
  }
  void Promise.all([load(image, payload.asset_url), payload.fog!.sight ? Promise.resolve() : load(mask, payload.fog!.mask_url)]).then(draw).catch(() => {
    if (!cancelled) onFailure();
  });
  return () => { cancelled = true; };
}

function FogCanvas({
  payload,
  renderMode,
  onFailure
}: {
  payload: MapRenderPayload;
  renderMode: "gm" | "player";
  onFailure: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { grid, fog } = payload;
  const fail = useRef(onFailure);
  fail.current = onFailure;
  useEffect(() => {
    if (!fog?.enabled || !canvasRef.current) return;
    return drawFoggedMap(canvasRef.current, payload, renderMode, () => fail.current());
  }, [payload.asset_url, payload.width, payload.height, fog?.enabled, fog?.mask_url, fog?.revision,
      grid.visible, grid.size_px, grid.offset_x, grid.offset_y, grid.color, grid.opacity, renderMode]);
  return <canvas ref={canvasRef} className="map-canvas" aria-label={payload.title} width={payload.width} height={payload.height} />;
}

function TokenMarker({ token, mapWidth, mapHeight }: { token: PublicMapToken; mapWidth: number; mapHeight: number }) {
  const [assetFailed, setAssetFailed] = useState(false);
  useEffect(() => setAssetFailed(false), [token.asset_url]);
  const left = `${(token.x / mapWidth) * 100}%`;
  const top = `${(token.y / mapHeight) * 100}%`;
  const width = `${(token.width / mapWidth) * 100}%`;
  const height = `${(token.height / mapHeight) * 100}%`;
  const shapeClass = token.style.shape === "portrait" && token.asset_url && !assetFailed ? "portrait" : token.style.shape;
  return (
    <div
      className={`map-token shape-${shapeClass}`}
      style={{
        left,
        top,
        width,
        height,
        transform: `translate(-50%, -50%) rotate(${token.rotation}deg)`,
        filter: token.tone === 3 ? "grayscale(1) brightness(.77)" : token.tone === 4 ? "brightness(.74)" : undefined,
        opacity: token.style.opacity,
        color: token.style.color,
        borderColor: token.style.border_color,
        backgroundColor: token.style.shape === "portrait" ? token.style.color : token.style.color
      }}
      data-token-id={token.id}
    >
      {token.carving ? <HeroFigure design={token.carving}/> : token.style.shape === "portrait" && token.asset_url && !assetFailed ? (
        <div className="map-token-portrait-frame">
          <img src={token.asset_url} alt={token.name ?? "Token portrait"} onError={() => setAssetFailed(true)} />
        </div>
      ) : null}
      {token.name ? <span>{token.name}</span> : null}
    </div>
  );
}

function TokenLayer({ payload }: { payload: MapRenderPayload }) {
  const tokens = payload.tokens ?? [];
  if (!tokens.length) return null;
  return (
    <div className="map-token-layer" aria-label="Map tokens">
      {tokens.map((token) => (
        <TokenMarker key={token.id} token={token} mapWidth={payload.width} mapHeight={payload.height} />
      ))}
    </div>
  );
}

export function MapRenderer({
  payload,
  reconnecting = false,
  renderMode = "player",
  interactionLayer
}: {
  payload: MapRenderPayload | null;
  reconnecting?: boolean;
  renderMode?: "gm" | "player";
  interactionLayer?: ReactNode;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [containerSize, setContainerSize] = useState<{ width: number; height: number } | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [payload?.asset_url, payload?.fog?.mask_url, renderMode]);
  useEffect(() => {
    const element = containerRef.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const updateSize = (rect: DOMRectReadOnly | DOMRect) => {
      setContainerSize({ width: rect.width, height: rect.height });
    };
    updateSize(element.getBoundingClientRect());
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry) updateSize(entry.contentRect);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  if (!payload || !payload.width || !payload.height || failed) {
    return (
      <div className="map-unavailable">
        <WifiOff size={28} />
        <strong>Map unavailable</strong>
        <span>Reconnecting to local map asset.</span>
      </div>
    );
  }
  const usesFog = Boolean(payload.fog?.enabled && payload.fog.mask_url);
  const showSvgGrid = payload.grid.visible && !(renderMode === "player" && usesFog);
  const xLines = showSvgGrid ? gridLinePositions(payload.width, payload.grid.size_px, payload.grid.offset_x) : [];
  const yLines = showSvgGrid ? gridLinePositions(payload.height, payload.grid.size_px, payload.grid.offset_y) : [];
  const aspectRatio = `${payload.width} / ${payload.height}`;
  const stageSize = mapStageSize(payload, containerSize);
  const stageStyle: CSSProperties = {
    aspectRatio,
    width: stageSize.width,
    height: stageSize.height
  };
  return (
    <div ref={containerRef} className={`map-renderer fit-${payload.fit_mode} render-${renderMode}`} style={renderMode === "gm" ? { aspectRatio } : undefined}>
      <div className="map-stage" style={stageStyle}>
        {usesFog ? (
          <FogCanvas key={payload.asset_url + payload.fog?.mask_url} payload={payload} renderMode={renderMode} onFailure={() => setFailed(true)} />
        ) : (
          <img src={payload.asset_url} alt={payload.title} onError={() => setFailed(true)} />
        )}
        {showSvgGrid ? (
          <svg className="map-grid" viewBox={`0 0 ${payload.width} ${payload.height}`} aria-hidden="true">
            <g stroke={payload.grid.color} strokeOpacity={payload.grid.opacity} strokeWidth={1}>
              {xLines.map((x) => (
                <line key={`x-${x}`} x1={x} y1={0} x2={x} y2={payload.height} />
              ))}
              {yLines.map((y) => (
                <line key={`y-${y}`} x1={0} y1={y} x2={payload.width} y2={y} />
              ))}
            </g>
          </svg>
        ) : null}
        <TokenLayer payload={payload} />
        {interactionLayer}
      </div>
      {reconnecting ? <div className="player-reconnecting">Reconnecting</div> : null}
    </div>
  );
}
