import * as T from "three";
import { stainNoise } from "../downfall/patina.js";
import { Batch, random, tau } from "../downfall/craft.js";
const { sin, cos } = Math;

// Two drifting wave fields share the board clock and the normal fog mask.
// Surfaces can be exposed at different heights, including inside the palace.
export function atmosphere(scene, layout, animate) {
  const { style, points } = layout.realm,
    { cols: w, rows: h } = layout.grid;
  const t = { value: 0 },
    water = new Batch(),
    r = random("air/" + style);
  const land = style === "world",
    clouds = ["mountain", "drama", "spire", "palace", "world"].includes(style);
  const tint = land ? 0x8798ba : clouds ? 0x514774 : style === "bog" ? 0x324d49 : 0x296171;
  if (!["night"].includes(style)) water.box(tint, 0, -0.045, 0, w, 0.035, h);
  for (const p of points) {
    if (["shell", "wings", "swan", "pool", "reeds", "boat"].includes(p.prop))
      water.drum(0x356b78, p.x, p.h + 0.059, p.z, p.r, 0.014, p.r, 48);
    if (p.prop === "cauldron") water.drum(0x48a8a2, p.x, p.h + 1.6, p.z, 0.86, 0.031, 0.86, 40);
  }
  if (water.pos.length) {
    const sheet = water.mesh({ roughness: 0.36, metalness: 0.22 });
    sheet.castShadow = false;
    const mat = sheet.material;
    mat.customProgramCacheKey = () => (clouds ? "cloud-banks" : "ripples");
    mat.onBeforeCompile = (s) => {
      s.uniforms.witchTime = t;
      s.vertexShader =
        "varying vec3 field;\n" +
        s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nfield=position;");
      s.fragmentShader =
        "varying vec3 field; uniform float witchTime;\n" +
        stainNoise +
        "\n" +
        s.fragmentShader.replace(
          "#include <color_fragment>",
          `
   #include <color_fragment>
   vec2 drift=vec2(.17,.067)*witchTime;
   vec2 p=field.xz*vec2(.74,1.08);
   float cloud=bloomField(p*.59-drift*.46);
   float wake=tide(p*vec2(2.,11.) + drift + vec2(cloud,3.*cloud));
   float wave=tide(p*vec2(2.,21.)-drift.yx*2.7+vec2(wake,3.2*cloud));
   float shine=smoothstep(.71,.93,wave*.67+wake*.33);
   diffuseColor.rgb*=.49+cloud;
   ` +
            (clouds
              ? `diffuseColor.rgb+=vec3(.29,.29,.45)*smoothstep(.31,.77,cloud);`
              : `diffuseColor.rgb+=vec3(.32,.44,.49)*shine+.047*wake;`)
        );
    };
    scene.add(sheet);
    animate.push((time) => {
      t.value = time;
    });
  }
  // Low pools of mist at the edges. Small planes avoid drawing a stack of full-screen layers.
  if (!["fair", "palace", "spire"].includes(style)) {
    const n = land ? 64 : 32;
    const geometry = new T.PlaneGeometry(1, 1);
    const material = new T.MeshBasicMaterial({
      transparent: true,
      opacity: 0.27,
      depthWrite: false,
      side: T.DoubleSide,
      color: clouds ? 0xb7b9d1 : style === "wood" ? 0x99acba : 0xa8aea0
    });
    material.customProgramCacheKey = () => "mist/1";
    material.onBeforeCompile = (s) => {
      s.uniforms.wind = t;
      s.vertexShader =
        "varying vec2 bank; varying float offset; uniform float wind;\n" +
        s.vertexShader.replace(
          "#include <begin_vertex>",
          `#include <begin_vertex>
 bank=uv; offset=instanceMatrix[3].x*2.+instanceMatrix[3].z;
 transformed.x+=.12*sin(.24*wind+offset);`
        );
      s.fragmentShader =
        "varying vec2 bank; varying float offset; uniform float wind;\n" +
        stainNoise +
        "\n" +
        s.fragmentShader.replace(
          "#include <color_fragment>",
          `
 #include <color_fragment>
 float wash=bloomField(bank*vec2(4.,2.8)+offset-wind*vec2(.146,.016));
 diffuseColor.a*=1.-smoothstep(.08,.51,length(bank-.5)+(wash-.46)*.52);
 `
        );
    };
    const banks = new T.InstancedMesh(geometry, material, n),
      mt = new T.Object3D();
    for (let i = 0; i < n; i++) {
      const a = (tau * i) / n,
        R = land ? 0.79 + r() * 0.21 : 0.63 + r() * 0.47;
      const x = sin(a) * w * 0.5 * R,
        z = cos(a) * h * 0.5 * R;
      mt.position.set(x, 0.22 + r() * 0.75, z);
      mt.rotation.set(-1.36 + r() * 0.3, 0.17 * r(), 0.35 * r());
      mt.scale.set(6 + r() * 7, 2 + r() * 4, 1);
      mt.updateMatrix();
      banks.setMatrixAt(i, mt.matrix);
    }
    scene.add(banks);
  }
}
