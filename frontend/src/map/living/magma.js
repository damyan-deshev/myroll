import * as T from "three";
// Domain warping in world space. A stationary bank mask, advected crust, eddies,
// and cooling seams all use different spatial frequencies and local velocities.
export function magma(clock) {
  return new T.ShaderMaterial({
    uniforms: { clock },
    vertexShader: `varying vec3 world;
   void main(){vec4 p=modelMatrix*vec4(position,1.);world=p.xyz;gl_Position=projectionMatrix*viewMatrix*p;}`,
    fragmentShader: `
  varying vec3 world;uniform float clock;
  float hash(vec2 p){
   vec3 q=fract(vec3(p.xyx)*vec3(.1031,.11369,.13787));q+=dot(q,q.yzx+19.19);
   return fract((q.x+q.y)*q.z);
  }
  float n(vec2 p){
   vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
   return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
  }
  const mat2 rot=mat2(.8,-.6,.6,.8);
  float rough(vec2 p){
   float t=.52*n(p);p=rot*p*2.08+3.1;t+=.264*n(p);p=rot*p*2.13-8.3;t+=.134*n(p);
   p=rot*p*2.27;t+=.065*n(p);return t;
  }
  // Opposed channels follow the edge of the island. Fixed rocks create calm wakes.
  vec2 flow(vec2 p){
    vec2 g=abs(p)-vec2(7.05,7.56);
    float side=smoothstep(-1.9,1.9,g.x-g.y);
    vec2 v=mix(vec2(sign(p.y),.08),vec2(.13,-sign(p.x)),side);
    float reach=max(g.x,g.y);
    float speed=.043+.137*smoothstep(-.05,1.1,reach)*(1.-.7*smoothstep(2.4,4.,reach));
    float whirl=(n(p*.61)-.5)*1.6;
    v=mat2(cos(whirl),sin(whirl),-sin(whirl),cos(whirl))*v;
    return speed*v*(.59+.92*n(p*.24+13.));
  }
  // Phase-shifted local advection. Warp distance stays bounded even in a long session.
  float advect(vec2 p,vec2 v,float phase,float k){
    return rough((p-(phase-.5)*v*5.4)*k);
  }
  void main(){
   vec2 q=world.xz+vec2(0.,.5);
   float t=clock,d=max(abs(q.x)-7.03,abs(q.y)-7.55);
   vec2 v=flow(q);
   vec2 distortion=vec2(n(q*.85+vec2(t*.079,-t*.04)),n(q*1.25+vec2(t*-.043,t*.081)+14.));
   vec2 p=q+.63*(distortion-.5);
   float a=fract(t*.159+n(q*.195)*.41),b=fract(a+.5);
   float w=smoothstep(0.,.5,abs(a-.5));
   float field=mix(advect(p,v,a,1.59),advect(p,v,b,1.59),w);
   float fine=rough(p*6.+1.47*field+vec2(t*.18,t*-.22));
   float fissure=1.-smoothstep(.006,.039,abs(field+.152*(fine-.5)-.451));
   float heat=field+.41*(fine-.5)+.049*(n(q*.7-t*.066)-.5);
   heat-=.127*(1.-smoothstep(.01,.47,d));
   float pool=smoothstep(.39,.593,heat);
   vec3 color=mix(vec3(.016,.017,.031)+.051*fine,vec3(.27,.028,.009),smoothstep(.31,.47,heat));
   color=mix(color,vec3(1.,.232,.026),pool);
   color=mix(color,vec3(1.,.864,.42),smoothstep(.54,.764,heat));
   color+=vec3(.51,.083,.012)*fissure;
   color*=.76+.24*smoothstep(-.2,.95,d);
   gl_FragColor=vec4(color,1.);
  }`
  });
}
