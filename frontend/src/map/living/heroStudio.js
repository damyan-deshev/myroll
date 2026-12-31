import * as T from "three";
import { carveHero } from "./hero.js";

// One scratch context for every thumbnail, no idle frame loop. Only the small
// transparent thumbnails survive when the sheet and the tray are closed.
let studio;
const icons = new Map();
function makeStudio() {
  const gl = new T.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  gl.toneMapping = T.ACESFilmicToneMapping;
  gl.toneMappingExposure = 1.13;
  const scene = new T.Scene();
  scene.add(new T.HemisphereLight(0xfff7e3, 0xe3b797, 1.42));
  for (const [color, energy, x, y, z] of [
    [0xffe6bf, 2.4, -3, 4, 4],
    [0xffdca2, 2.86, 2, 2, -3],
    [0xc1dbff, 0.73, 3, 1, 2]
  ]) {
    const l = new T.DirectionalLight(color, energy);
    l.position.set(x, y, z);
    scene.add(l);
  }
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.01, 20);
  let live, signature;
  return {
    render(design, angle, px) {
      const key = JSON.stringify(design);
      if (signature !== key) {
        if (live) {
          scene.remove(live);
          live.geometry.dispose();
          live.material.dispose();
        }
        live = carveHero(design);
        live.geometry.computeBoundingBox();
        signature = key;
        scene.add(live);
      }
      const top = live.geometry.boundingBox.max.y;
      const half = Math.max(0.729, (top + 0.198) * 0.54);
      const center = top * 0.5 - 0.026;
      camera.position.set(0, center + 1.5, 6);
      camera.lookAt(0, center, 0);
      camera.left = camera.bottom = -half;
      camera.right = camera.top = half;
      camera.updateProjectionMatrix();
      live.rotation.y = angle;
      if (gl.domElement.width !== px) gl.setSize(px, px, false);
      gl.render(scene, camera);
      return gl.domElement;
    }
  };
}
export function paint(target, design, angle, icon) {
  const key = JSON.stringify(design);
  let src = icon && icons.get(key);
  if (!src) {
    studio ??= makeStudio();
    const rendered = studio.render(design, angle, target.width);
    if (icon) {
      src = document.createElement("canvas");
      src.width = src.height = target.width;
      src.getContext("2d").drawImage(rendered, 0, 0);
      if (icons.size >= 80) icons.delete(icons.keys().next().value);
      icons.set(key, src);
    } else src = rendered;
  }
  const ctx = target.getContext("2d");
  ctx.clearRect(0, 0, target.width, target.height);
  ctx.drawImage(src, 0, 0);
}
