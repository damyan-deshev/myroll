import * as T from "three";

// Three r180 computes attenuation, specular and diffuse even for distant lamps
// whose finite-range attenuation is exactly zero. Keep the original BRDF and
// shadow code, including infinite-range lights. Only change our board materials.
const points = /getPointLightInfo\( pointLight,[\s\S]*?RE_Direct\([^;]+;/;
const lighting = T.ShaderChunk.lights_fragment_begin.replace(
  points,
  (block) => `
  if (pointLight.distance <= 0.0 || distance(pointLight.position, geometryPosition) < pointLight.distance) {
    ${block}
  }`
);
const prepared = new WeakSet();
function prepare(material) {
  if (!material?.isMeshStandardMaterial || prepared.has(material)) return;
  prepared.add(material);
  const original = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + "/local-lamps";
  material.onBeforeCompile = function (shader, renderer) {
    original.call(this, shader, renderer);
    shader.fragmentShader = shader.fragmentShader.replace("#include <lights_fragment_begin>", lighting);
  };
}

export function prepareLights(root) {
  root.traverse(({ material }) => (Array.isArray(material) ? material.forEach(prepare) : prepare(material)));
}

// Called after Three has updated world matrices, before it draws the shadow map.
// Keep the original cadence for moving casters (including cloth and rigs). A
// flickering light, changing fog or moving water needn't rebuild static depth.
export function shadowChanges() {
  const saved = new WeakMap();
  let count = 0,
    pass = 0;
  return (scene) => {
    pass++;
    let next = 0,
      dirty = false;
    scene.traverseVisible((o) => {
      if (!o.castShadow || !o.geometry) return;
      next++;
      let last = saved.get(o);
      const vertices = o.geometry.attributes.position?.version;
      const instances = o.instanceMatrix?.version;
      if (!last) {
        last = { matrix: new T.Matrix4() };
        saved.set(o, last);
      }
      if (
        last.pass !== pass - 1 ||
        last.vertices !== vertices ||
        last.instances !== instances ||
        !last.matrix.equals(o.matrixWorld) ||
        o.isSkinnedMesh ||
        o.morphTargetInfluences ||
        o.customDepthMaterial
      ) {
        dirty = true;
        last.matrix.copy(o.matrixWorld);
        last.vertices = vertices;
        last.instances = instances;
      }
      last.pass = pass;
    });
    const changed = dirty || next !== count;
    count = next;
    return changed;
  };
}
