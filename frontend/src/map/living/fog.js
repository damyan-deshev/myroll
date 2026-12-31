import * as T from "three";

import { decodeField } from "../sight";

// Reconstruct each fragment after instancing and vertex displacement, including
// translucent water. Sample the highest supporting floor below that fragment.
const grade = `
  if(tone < 2.5) gl_FragColor.rgb = vec3(.092, .137, .157);
  else if(tone < 3.5) gl_FragColor.rgb = vec3(.05 + .68 * dot(gl_FragColor.rgb,vec3(.27,.65,.08)));
  else if(tone < 4.5) gl_FragColor.rgb *= vec3(.64,.64,.70);
`;
const clip = `
uniform mat4 mapUnproject;
uniform vec2 mapViewport, mapSpan, mapCells;
uniform vec2 mapGrid, mapOrigin;
uniform sampler2D mapReveal;
uniform bool mapMasked;
uniform float mapLayers;
void main(){
  float tone = 5.;
  if (mapMasked) {
    vec4 worldPoint = mapUnproject * vec4(vec3(gl_FragCoord.xy / mapViewport, gl_FragCoord.z) * 2. - 1., 1.);
    vec2 boardUV = worldPoint.xz / worldPoint.w / mapSpan + .5;
    if (gl_FragCoord.z >= 1. || any(greaterThan(abs(boardUV - .5), vec2(.5)))) discard;
    if(mapLayers > 0.) {
      vec2 cell = floor(boardUV * mapGrid.xy + mapOrigin);
      vec2 extent = mapCells * vec2(1.,mapLayers);
      float y = worldPoint.y / worldPoint.w;
      tone = 0.;
      for(int i=0;i<8;i++){
        if(float(i)>=mapLayers)break;
        vec2 data = texture2D(mapReveal,(cell+.5+vec2(0.,float(i)*mapCells.y))/extent).rg * 255.;
        if(data.g < .5 || (i>0 && y < (data.g-40.)*.1-.18))break;
        tone=data.r;
      }
      if(tone<1.5)discard;
    }else if(texture2D(mapReveal, boardUV).r < .5) discard;
  }
  renderBoardFragment();
  ${grade}
}
`;
const main = /void\s+main\s*\(\s*(?:void)?\s*\)\s*\{/;
function wrap(shader, body) {
  if (!main.test(shader.fragmentShader)) throw Error("Cannot apply visibility mask");
  shader.fragmentShader = shader.fragmentShader.replace(main, "void renderBoardFragment(){") + "\n" + body;
}

// A token's grade applies to the whole sculpture. Never mutate the shared kit.
export function gradePiece(actor, tone) {
  if (tone !== 3 && tone !== 4) return;
  const originals = new Map(),
    copies = new Map();
  function tint(m) {
    if (!copies.has(m)) {
      const copy = m.clone();
      const key = m.customProgramCacheKey();
      copy.customProgramCacheKey = () => key + "/sight/" + tone;
      copy.onBeforeCompile = function (shader, gl) {
        m.onBeforeCompile.call(this, shader, gl);
        wrap(shader, `void main(){float tone=${tone}.; renderBoardFragment(); ${grade}}`);
      };
      copies.set(m, copy);
    }
    return copies.get(m);
  }
  actor.piece.traverse((o) => {
    if (!o.material) return;
    originals.set(o, o.material);
    o.material = Array.isArray(o.material) ? o.material.map(tint) : tint(o.material);
  });
  const dispose = actor.dispose;
  actor.dispose = () => {
    for (const [o, m] of originals) o.material = m;
    for (const m of copies.values()) m.dispose();
    dispose.call(actor);
  };
}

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
    mapOrigin: { value: new T.Vector2() },
    mapGrid: { value: new T.Vector2() },
    mapCells: { value: new T.Vector2() },
    mapLayers: { value: 0 },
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
      wrap(shader, clip);
    };
    material.needsUpdate = true;
  }

  // Memory is a separate, static footprint. No live props, lamps or actors.
  let footprint;
  function forget() {
    if (!footprint) return;
    scene.remove(footprint);
    footprint.dispose();
    footprint.geometry.dispose();
    footprint.material.dispose();
    footprint = null;
  }
  function remember(bytes, s) {
    let count = 0;
    for (let i = 0; i < bytes.length; i += 2) if (bytes[i] === 1) count++;
    if (!count) return;
    footprint = new T.InstancedMesh(
      new T.PlaneGeometry(1, 1).rotateX(-Math.PI / 2),
      new T.MeshBasicMaterial({ color: 0x344953, side: T.DoubleSide }),
      count
    );
    const m = new T.Matrix4();
    let j = 0;
    for (let i = 0; i < bytes.length; i += 2) {
      if (bytes[i] !== 1) continue;
      const x = s.left + ((i / 2) % s.cols) * s.size,
        y = s.top + (Math.floor(i / 2 / s.cols) % s.rows) * s.size;
      const l = Math.max(0, x),
        r = Math.min(width, x + s.size),
        t = Math.max(0, y),
        b = Math.min(height, y + s.size);
      const h = (bytes[i + 1] - 40) / 10;
      footprint.setMatrixAt(
        j++,
        m
          .makeScale(0.976 * (r - l) * unit, 1, 0.976 * (b - t) * unit)
          .setPosition((l + r - width) * 0.5 * unit, h + 0.012, (t + b - height) * 0.5 * unit)
      );
    }
    scene.add(footprint);
  }
  const shadows = renderer.shadowMap.enabled;
  const lights = new Set();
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
      forget();
      uniforms.mapLayers.value = 0;
      renderer.shadowMap.enabled = shadows && !fog?.sight;
      renderer.shadowMap.needsUpdate = true;
      lights.clear();
      if (next && fog.sight) {
        el.style.visibility = "hidden";
        delete el.dataset.fog;
        const s = fog.sight;
        try {
          const bytes = decodeField(s, width, height);
          if (s.rows * s.depth > renderer.capabilities.maxTextureSize)
            throw Error("Map exceeds texture height");
          const texture = new T.DataTexture(bytes, s.cols, s.rows * s.depth, T.RGFormat);
          texture.needsUpdate = true;
          uniforms.mapReveal.value = texture;
          uniforms.mapLayers.value = s.depth;
          uniforms.mapGrid.value.set(width / s.size, height / s.size);
          uniforms.mapOrigin.value.set(-s.left / s.size, -s.top / s.size);
          uniforms.mapCells.value.set(s.cols, s.rows);
          background.visible = uniforms.mapMasked.value = true;
          covered = !bytes.some((v, i) => i % 2 === 0 && v);
          remember(bytes, s);
          revision = String(fog.revision);
        } catch (e) {
          covered = background.visible = true;
          failure(e);
        }
      } else if (next) {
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
      if (root === background || root === footprint || actors.has(root)) continue;
      if (fog.sight)
        root.traverse((o) => {
          if (o.isPointLight || o.isSpotLight) lights.add(o);
        });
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
      const muted = [];
      if (!covered)
        for (const l of lights)
          if (l.visible) {
            muted.push(l);
            l.visible = false;
          }
      try {
        renderer.render(covered ? background : scene, camera);
      } finally {
        for (const l of muted) l.visible = true;
      }
      if (el.style.visibility) el.style.visibility = "";
      if (revision && el.dataset.fog !== revision) el.dataset.fog = revision;
      if (!revision && el.dataset.fog) delete el.dataset.fog;
    },
    dispose() {
      forget();
      pending?.abort();
      uniforms.mapReveal.value?.dispose();
    }
  };
}
