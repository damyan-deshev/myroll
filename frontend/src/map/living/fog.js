import * as T from "three";

// A reveal is a column in board coordinates. Reconstruct the fragment position
// after vertex displacement, instancing, camera projection and sprite expansion.
// This also clips translucent water, particles and light cards without relying
// on them writing to a depth buffer.
const clip = `
uniform mat4 mapUnproject;
uniform vec2 mapViewport, mapSpan;
uniform sampler2D mapReveal;
uniform bool mapMasked;
void main() {
  if (mapMasked) {
    vec4 worldPoint = mapUnproject * vec4(vec3(gl_FragCoord.xy / mapViewport, gl_FragCoord.z) * 2. - 1., 1.);
    vec2 boardUV = worldPoint.xz / worldPoint.w / mapSpan + .5;
    if (gl_FragCoord.z >= 1. || any(greaterThan(abs(boardUV - .5), vec2(.5))) ||
        texture2D(mapReveal, boardUV).r < .5) discard;
  }
`;

// Screen-space mist has no dependence on the height or silhouette of hidden objects.
function mist(clock) {
  const mesh = new T.Mesh(
    new T.PlaneGeometry(2, 2),
    new T.ShaderMaterial({
      uniforms: { time: clock },
      depthWrite: false,
      vertexShader: `
      varying vec2 p;
      void main() { p = uv; gl_Position = vec4(position.xy, 1., 1.); }
    `,
      fragmentShader: `
      varying vec2 p;
      uniform float time;
      float hash(vec2 p) {
        vec3 q = fract(p.xyx * .1031);
        q += dot(q,q.yzx+33.33);
        return fract((q.x+q.y)*q.z);
      }
      float cloud(vec2 s) {
        vec2 i = floor(s), u = fract(s);
        u = u*u*(3.-2.*u);
        return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);
      }
      void main() {
        vec2 q = p * vec2(5.,4.) + vec2(.023,-.009)*time;
        float a = cloud(q);
        float b = cloud(q*2.7 + a*2. + vec2(-.04,.02)*time);
        float c = cloud(q*6.3 + b*1.6);
        float haze = (.48*a + .34*b + .18*c) * (1.-.84*length(p-.5));
        gl_FragColor = vec4(mix(vec3(.016,.029,.052),vec3(.16,.244,.273),haze),1.);
      }
    `
    })
  );
  mesh.frustumCulled = false;
  mesh.renderOrder = 10000;
  return mesh;
}

export function createFog(scene, renderer, clock, width, height, unit, invalidate, failure) {
  const el = renderer.domElement;
  const background = mist(clock);
  background.visible = false;
  scene.add(background);
  const uniforms = {
    mapMasked: { value: false },
    mapUnproject: { value: new T.Matrix4() },
    mapViewport: { value: new T.Vector2() },
    mapSpan: { value: new T.Vector2(width * unit, height * unit) },
    mapReveal: { value: null }
  };
  const attached = new WeakSet();
  function attach(material) {
    if (!material || attached.has(material)) return;
    attached.add(material);
    const previous = material.onBeforeCompile;
    const cacheKey = material.customProgramCacheKey();
    material.customProgramCacheKey = () => cacheKey + "/map-reveal";
    material.onBeforeCompile = function (shader, gl) {
      previous.call(this, shader, gl);
      Object.assign(shader.uniforms, uniforms);
      const main = /void\s+main\s*\(\s*(?:void)?\s*\)\s*\{/;
      if (!main.test(shader.fragmentShader)) throw Error("Cannot apply visibility mask");
      shader.fragmentShader = shader.fragmentShader.replace(main, clip);
    };
    material.needsUpdate = true;
  }

  let url, pending, revision;
  let covered = false;
  function sync(fog, pieces) {
    const next = fog?.enabled ? fog.mask_url : null;
    if (next !== url) {
      url = next;
      pending?.abort();
      pending = null;
      uniforms.mapReveal.value?.dispose();
      uniforms.mapReveal.value = null;
      background.visible = uniforms.mapMasked.value = false;
      covered = false;
      revision = "";
      if (next) {
        // Never show the previous (possibly more permissive) revision while loading.
        el.style.visibility = "hidden";
        delete el.dataset.fog;
        pending = new AbortController();
        const { signal } = pending;
        fetch(next, { signal })
          .then(async (response) => {
            if (!response.ok) throw Error("Missing fog mask");
            const bitmap = await createImageBitmap(await response.blob());
            try {
              if (signal.aborted) return;
              if (bitmap.width !== width || bitmap.height !== height) throw Error("Mismatched fog mask");
              const ctx = new OffscreenCanvas(width, height).getContext("2d");
              ctx.drawImage(bitmap, 0, 0);
              const data = ctx.getImageData(0, 0, width, height).data;
              const mask = new Uint8Array(width * height);
              for (let i = 0; i < mask.length; i++) mask[i] = data[4 * i];
              covered = !mask.some((value) => value >= 128);
              if (covered) {
                background.visible = true;
              } else if (mask.some((value) => value < 128)) {
                const texture = new T.DataTexture(mask, width, height, T.RedFormat);
                texture.needsUpdate = true;
                uniforms.mapReveal.value = texture;
                background.visible = uniforms.mapMasked.value = true;
              }
              pending = null;
              revision = String(fog.revision);
              invalidate();
            } finally {
              bitmap.close();
            }
          })
          .catch((error) => {
            if (!signal.aborted) failure(error);
          });
      }
      invalidate();
    }
    if (!next) return;
    // The server already filtered whole pieces by their base centre, including
    // names and portraits. Don't slice a figure at the edge of a brush stroke.
    const actors = new Set(Array.from(pieces.values(), (actor) => actor.piece));
    for (const root of scene.children) {
      if (root === background || actors.has(root)) continue;
      root.traverse(({ material }) =>
        Array.isArray(material) ? material.forEach(attach) : attach(material)
      );
    }
  }
  return {
    sync,
    get pending() {
      return !!pending;
    },
    get covered() {
      return covered;
    },
    render(camera) {
      if (pending) return;
      if (uniforms.mapMasked.value) {
        uniforms.mapUnproject.value.multiplyMatrices(camera.matrixWorld, camera.projectionMatrixInverse);
        renderer.getDrawingBufferSize(uniforms.mapViewport.value);
      }
      // A fully concealed board only needs the animated screen-space mist.
      renderer.render(covered ? background : scene, camera);
      if (el.style.visibility) el.style.visibility = "";
      if (revision && el.dataset.fog !== revision) el.dataset.fog = revision;
      if (!revision && el.dataset.fog) delete el.dataset.fog;
    },
    dispose() {
      pending?.abort();
      uniforms.mapReveal.value?.dispose();
    }
  };
}
