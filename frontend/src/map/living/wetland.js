import * as T from "three";

export function lake(scene, time, panoramic) {
  const mat = new T.ShaderMaterial({
    uniforms: { time, panoramic, lakeOffset: { value: scene.position } },
    vertexShader: `
    varying vec3 p;
    void main(){p=vec3(position.x,-.018,-position.y);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
  `,
    fragmentShader: `
    uniform float time;
    varying vec3 p;
    uniform vec3 lakeOffset;
    uniform bool panoramic;
    float hash(vec2 p){vec3 p3=fract(p.xyx*.1031);p3+=dot(p3,p3.yzx+33.33);return fract((p3.x+p3.y)*p3.z);}
    float noise(vec2 p){
      vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
      return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);
    }
    void main(){
      vec2 uv=p.xz;
      float t=time*.36;
      float drift=noise(uv*.74+vec2(.3*t,0.))-.5;
      float h=noise(uv*vec2(2.,11.)+drift*4.+vec2(t,-t));
      float rip=noise(uv*vec2(4.,32.)+drift*6.-t*1.35);
      float wave=h*.6+rip*.4;
      float bank=min(length(uv-vec2(-10,1))-5.13,length(uv-vec2(10,-1))-5.47);
      float d=min(bank,max(abs(uv.y)-.51,abs(uv.x)-5.));
      float sky=smoothstep(.04,3.,d+.52*(wave-.45));
      float eddy=sin(bank*21.+h*5.-3.*t);
      vec3 v=normalize(cameraPosition-lakeOffset-p);
      float f=pow(1.-abs(v.y),4.);
      vec2 q=uv*.58+drift*.68;
      float scum=.55*noise(q)+.3*noise(q*3.1+h*.17)+.15*noise(q*9.+rip*.28);
      float mat=smoothstep(.57,.74,scum+.117*(1.-sky));
      float sheen=smoothstep(.45,.89,wave)*(.18+.82*f);
      vec3 col=mix(vec3(.006,.013,.008),vec3(.012,.029,.026)+drift*vec3(.018,.021,.015)+f*vec3(.029,.053,.051),sky);
      col+=vec3(.14,.186,.166)*sheen;
      float rafts=noise(q*24.-drift);
      col=mix(col,vec3(.072,.067,.017)*(.4+1.6*rafts),mat);
      col+=vec3(.116,.097,.046)*smoothstep(.68,.92,rafts)*smoothstep(.81,.985,1.-abs(scum-.615)*5.);
      col+=vec3(.042,.065,.044)*smoothstep(.78,.97,wave+.12*eddy)*(1.-smoothstep(.1,2.,abs(bank)));
      float gleam=abs(uv.x+1.5+drift*4.+sin(uv.y*.76)*.6);
      col+=vec3(.074,.21,.174)*smoothstep(.55,.95,wave)*exp(-gleam*.58);
      float lamp=abs(abs(uv.x+.31*drift)-4.96);
      col+=vec3(1.,.352,.058)*smoothstep(.26,.86,wave)*exp(-lamp*2.35-abs(uv.y-.18)*.632);
      col+=vec3(.54,.235,.05)*smoothstep(.52,.92,wave)*exp(-abs(uv.x+10.+drift)*.6-abs(uv.y-5.7)*.4);
      float fade=panoramic?smoothstep(46.,68.,length(uv-vec2(14.,28.))):smoothstep(9.,19.,length(uv*vec2(.4,1.)));
      col=mix(col,vec3(.041,.064,.053),fade);
      gl_FragColor=vec4(col,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }
  `
  });
  const water = new T.Mesh(new T.PlaneGeometry(540, 540), mat);
  water.rotation.x = -Math.PI * 0.5;
  water.position.y = -0.018;
  water.renderOrder = 1;
  scene.add(water);
}
