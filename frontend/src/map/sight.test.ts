import { test, expect, vi } from "vitest";
import { decodeField, gradePlan, type Sight } from "./sight";
// @ts-expect-error Three in this project is the plain JS runtime.
import * as T from "three";
// @ts-expect-error Exercise the same JS fog pass as the WebGL renderer.
import { createFog } from "./living/fog.js";
const field = (...raw: number[]): Sight => ({
  left: 0,
  top: 0,
  size: 1,
  depth: 2,
  cols: 2,
  rows: 1,
  feet: 5,
  veils: [],
  data: btoa(String.fromCharCode(...raw))
});
test("reject truncated, mismatched and invalid sight revisions", () => {
  for (const data of [field(3, 40), field(3, 0, 3, 40, 0, 0, 1, 1), field(1, 40, 1, 40, 0, 0, 7, 70)])
    expect(() => decodeField(data, 2, 1)).toThrow();
  expect(() => decodeField(field(3, 40, 5, 40, 5, 70, 0, 0), 3, 1)).toThrow();
});
test("a visible bridge does not disclose the plan underneath", () => {
  const data = new Uint8ClampedArray([255, 0, 0, 255, 255, 0, 0, 255]);
  gradePlan(
    { getImageData: () => ({ data }), putImageData: vi.fn() } as unknown as CanvasRenderingContext2D,
    field(0, 40, 3, 40, 5, 70, 0, 0),
    2,
    1
  );
  expect([...data.slice(0, 4)]).toEqual([115, 124, 128, 255]);
  expect(data[4]).toEqual(data[6]);
  expect(data[4]).toBeGreaterThan(15);
});
test("partial sight suppresses cast shadows and decorative lamps, restores them on exit, and never shows the scene on decode error", () => {
  const scene = new T.Scene(),
    bulb = new T.PointLight(),
    sun = new T.DirectionalLight();
  scene.add(bulb, sun);
  const render = vi.fn((root: unknown) => ({ root, bulb: bulb.visible, sun: sun.visible }));
  const gl = {
    domElement: document.createElement("canvas"),
    capabilities: { maxTextureSize: 2048 },
    shadowMap: { enabled: true },
    render,
    getDrawingBufferSize: vi.fn()
  };
  const fail = vi.fn();
  const f = createFog(scene, gl, { value: 0 }, 2, 1, 1, vi.fn(), fail);
  const frame = { enabled: true, mask_url: "sight:1", sight: field(1, 40, 3, 40, 0, 0, 0, 70), revision: 1 };
  const cam = new T.PerspectiveCamera();
  f.sync(frame, new Map());
  f.render(cam);
  expect(render.mock.results.at(-1)?.value).toEqual({ root: scene, bulb: false, sun: true });
  expect(gl.shadowMap.enabled).toBe(false);
  expect(bulb.visible).toBe(true);
  expect(scene.children.length).toBe(4);
  f.sync(null, new Map());
  f.render(cam);
  expect(gl.shadowMap.enabled).toBe(true);
  expect(render.mock.results.at(-1)?.value.bulb).toBe(true);
  expect(scene.children.length).toBe(3);
  f.sync({ ...frame, mask_url: "sight:2", sight: field(1, 40) }, new Map());
  f.render(cam);
  expect(fail).toHaveBeenCalledOnce();
  expect(render.mock.results.at(-1)?.value.root).not.toBe(scene);
  f.dispose();
});
