// Look through each bank of cloud in local coordinates. The bounds only limit
// the sampling interval. Depth and light vary continuously through the volume.
globalThis.MarindiClouds=function(kit) {
  const T=THREE;
  const clouds=new T.Group();
  const random=kit.random(9207);
  const values=Uint8Array.from({length:128*128},()=>Math.floor(256*random()));
  const noise=new T.DataTexture(values,128,128,T.RedFormat);
  noise.magFilter=noise.minFilter=T.LinearFilter;
  noise.wrapS=noise.wrapT=T.RepeatWrapping;
  noise.needsUpdate=true;
  const material=new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.BackSide,
    uniforms:{grains:{value:noise}},
    vertexShader:`
      varying vec3 eye,exitPoint;
      varying float seed;
      void main(){
        float size=length(modelMatrix[0].xyz);
        eye=(cameraPosition-modelMatrix[3].xyz)/size;
        exitPoint=position;
        seed=size*.18;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      varying vec3 eye,exitPoint;
      varying float seed;
      uniform sampler2D grains;
      float field(vec3 p){
        vec2 st=p.xz+seed;
        float i=floor(p.y);
        vec2 uv=st+vec2(29.,41.)*i;
        return mix(texture2D(grains,uv/128.).r,texture2D(grains,(uv+vec2(29.,41.))/128.).r,
                   smoothstep(0.,1.,fract(p.y)));
      }
      float density(vec3 p){
        float base=length((p+vec3(.04,.11,0.))*vec3(.78,3.8,1.56));
        float crown=length((p-vec3(.16,.04,-.04))*vec3(1.42,2.38,1.95));
        float billow=length((p+vec3(.54,.035,.15))*vec3(1.87,2.81,2.37));
        float variation=field(p*5.)*.36+field(p*13.)*.22+field(p*31.)*.1;
        return smoothstep(.0,.32,.54+variation-min(min(base,crown),billow));
      }
      void main(){
        vec3 dir=normalize(exitPoint-eye);
        vec3 nearFace=(-sign(dir)*vec3(1.6,.7,.9)-eye)/dir;
        float first=max(0.,max(nearFace.x,max(nearFace.y,nearFace.z)));
        float stepSize=(length(exitPoint-eye)-first)/16.;
        vec3 ray=eye+(first+.5*stepSize)*dir;
        vec4 c=vec4(0.);
        for(int i=0;i<16;i++){
          float d=density(ray);
          if(d>.001){
            float lit=smoothstep(-.32,.27,ray.y+.08*ray.x);
            vec3 tint=mix(vec3(.64,.76,.83),vec3(1.,.98,.9),lit);
            tint+=.14*(1.-d)*vec3(1.,.87,.62);
            float alpha=1.-exp(-d*stepSize*9.);
            c+=(1.-c.a)*alpha*vec4(tint,1.);
            if(c.a>.992)break;
          }
          ray+=stepSize*dir;
        }
        gl_FragColor=vec4(c.rgb/max(.001,c.a),c.a);
      }`
  });
  const volume=new T.BoxGeometry(3.2,1.4,1.8);
  const banks=[
    [-4780,1760,1850,820],[-4260,1950,2440,610],[-2260,1910,3820,820],
    [-820,1020,2460,580],[-3500,980,400,660],[-3820,1370,-2560,1200],
    [4060,1680,-2560,1350],[4600,1500,140,1100],[540,1850,-4760,800],
    [-860,760,-5650,730],[-860,670,1780,335],[-2660,985,-425,710]
  ];
  for(const [x,y,z,size] of banks) {
    const cloud=new T.Mesh(volume,material);
    cloud.scale.setScalar(size);
    cloud.position.set(x,y,z);
    clouds.add(cloud);
  }
  return clouds;
};
