import * as T from "three";
import { MarchingCubes } from "three/addons/objects/MarchingCubes.js";

// Only requested by a waterfall scene. The file contains the volume of
// water in each cell of a Blender simulation, including its cavities.
export async function loadRapids(layout, signal) {
  const name = ["shelf", "fork", "rapid"][parseInt(layout.source.slice(-4), 16) % 3];
  const response = await fetch("/terrain/water/" + name + ".bin", { signal });
  if (!response.ok) throw Error("Missing waterfall " + name);
  const bytes = await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  const header = new DataView(bytes);
  const size = header.getUint16(4, true),
    frames = header.getUint16(6, true);
  if (
    header.getUint32(0) !== 0x4d525731 ||
    size !== 48 ||
    frames !== 96 ||
    bytes.byteLength !== 8 + size ** 3 * frames
  )
    throw Error("Invalid waterfall volume");
  return { name, size, frames, data: new Uint8Array(bytes, 8) };
}

const noise = `
float hash(vec2 p){return fract(sin(dot(mod(p,4096.),vec2(41.45,93.73)))*13767.123);}
float cloud(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1.,0.)),f.x),
             mix(hash(i+vec2(0.,1.)),hash(i+1.),f.x),f.y);
}
`;

// Interpolate the volume before polygonising. The number of vertices can
// change at every tick, e.g. when a stream divides around a boulder.
export function whitewater({ scene, R, water }, clock, x, h, z, width, reach) {
  const { size, frames, data } = water;
  const seed = R() * 13,
    rate = 20.7 + R() * 5.6;
  const mat = new T.ShaderMaterial({
    uniforms: { seconds: clock, seed: { value: seed }, rate: { value: rate / 24 } },
    vertexShader: `
      varying vec3 pos,norm,eye;
      void main(){
        pos=position;
        norm=normalMatrix*normal;
        // Merge the end of the splash into the shallow receiving pool.
        vec3 surface=position;
        surface.y=mix(surface.y,-.817+.053*(surface.y+.79),smoothstep(.22,.6,position.z));
        vec4 mv=modelViewMatrix*vec4(surface,1.);
        eye=-mv.xyz;
        gl_Position=projectionMatrix*mv;
      }`,
    fragmentShader: `
      uniform float seconds,seed,rate;
      varying vec3 pos,norm,eye;
      ${noise}
      void main(){
        vec3 n=normalize(norm);
        vec3 v=normalize(eye);

        float t=seconds*rate;
        float fall=clamp(.65-pos.y,0.,1.6);
        float flow=sqrt(fall+.04)+pos.z*.15-.98*t;
        vec2 p=vec2(pos.x*3.1+seed,flow*2.7);
        float wave=cloud(p*1.41)+.5*cloud(2.84*p+seed);
        p.x+=wave*.12;
        float detail=cloud(p*vec2(3.62,2.1))*.6+.27*cloud(p*vec2(7.5,4.8))+.13*cloud(p*18.);
        vec2 spray=p*vec2(18.,12.)+wave*3.1;
        float flecks=cloud(spray)*.6+.4*cloud(spray*2.7+detail*6.);
        // Break up highlights at a finer scale than the volume grid.
        vec2 perturb=vec2(cloud(spray*.57),flecks)-.5;
        n=normalize(n+vec3(perturb.x,perturb.y*.61,0.)*(.44+.66*fall));
        float front=max(0.,dot(n,v));
        vec3 w=normalize((vec4(n,0.)*viewMatrix).xyz);
        float foam=smoothstep(.57,1.26,detail*.79+.21*wave+.26*flecks+.23*smoothstep(.78,1.44,fall)+.16*abs(w.x));
        float fresnel=pow(1.-min(front,1.),3.);
        vec3 refl=reflect(-v,n);
        float sun=pow(max(0.,dot(refl,normalize(vec3(-.41,.7,.5)))),16.);
        float sky=pow(.5+.5*refl.y,2.);
        vec3 water=mix(vec3(.006,.085,.123),vec3(.037,.405,.49),.25+.46*wave);
        water*=.52+.48*max(.0,dot(w,normalize(vec3(-.55,.72,.56))));
        vec3 c=mix(water,vec3(.57,.84,.9),foam)+vec3(.39,.62,.65)*(fresnel*.54+.12*sky)+sun*.72;
        gl_FragColor=vec4(c,1.);
        #include <colorspace_fragment>
      }`
  });
  const river = new MarchingCubes(size, mat, false, false, 24000);
  river.isolation = 30;
  river.position.set(x, (h * 19) / 34, z + reach * 0.7);
  river.scale.set(width * 0.75, (h * 24) / 34, reach * 1.2);
  river.frustumCulled = false;
  scene.add(river);
  const length = size ** 3;
  let previous = -1;
  return (t) => {
    const phase = Math.floor((t * rate + seed * 3) * 2) * 0.5;
    if (phase === previous) return;
    previous = phase;
    const frame = Math.floor(phase) % frames;
    const a = frame * length,
      b = ((frame + 1) % frames) * length;
    river.normal_cache.fill(0);
    if (Number.isInteger(phase)) river.field.set(data.subarray(a, a + length));
    else for (let i = 0; i < length; i++) river.field[i] = (data[a + i] + data[b + i]) * 0.5;
    river.update();
  };
}

export function pool(scene, clock, x, z, r, seed) {
  const pool = new T.Mesh(
    new T.PlaneGeometry(2 * r, 1.74 * r),
    new T.ShaderMaterial({
      uniforms: { seconds: clock, seed: { value: seed } },
      transparent: true,
      depthWrite: false,
      vertexShader: `varying vec2 p;
      void main(){p=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
      fragmentShader: `varying vec2 p;uniform float seconds, seed;
      ${noise}
      void main(){
        float d=length(p);
        vec2 dir=p/(d+.03);
        float t=seconds;
        float turbulence=cloud(p*5.-dir*t*.14+seed)+.52*cloud(p*11.-dir*t*.27)-.73;
        float swirl=cloud(p*12.-dir*t*2.+turbulence*2.)+.46*cloud(p*26.-dir*t*3.);
        float wave=pow(.5+.5*sin(38.*d-t*5.1+turbulence*5.2),5.);
        float white=1.-smoothstep(.24,.91,d+.21*turbulence);
        float edge=1.-smoothstep(.62,.95,d+.16*turbulence);
        float froth=smoothstep(.51,1.3,swirl*.85+.33*white+.22*wave);
        vec3 col=mix(vec3(.015,.23,.33),vec3(.83,.96,1.),min(1.,.42*white+.72*froth));
        gl_FragColor=vec4(col,edge*(.47+.47*white+.06*wave));
        #include <colorspace_fragment>
      }`
    })
  );
  pool.rotation.x = -Math.PI / 2;
  pool.position.set(x, 0.04, z);
  pool.renderOrder = 1;
  scene.add(pool);
}
