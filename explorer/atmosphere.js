// The skyline uses a coarser crop of the national grid. Exaggeration fades
// to zero at the walkable district. Small facets break up distant ridges.
globalThis.explorerAtmosphere=function(T,kit,data,scene) {
  const rand=kit.random(7721),{smoothstep,lerp}=T.MathUtils;
  const {x,z,cols,rows,step,heights}=data.horizon;
  const shape=new T.PlaneGeometry((cols-1)*step,(rows-1)*step,(cols-1)*3,(rows-1)*3).rotateX(-Math.PI/2);
  const position=shape.attributes.position;
  const tint=new T.Color(),colors=[],dark=new T.Color("#47785a"),pale=new T.Color("#71874c");
  for(let n=0;n<position.count;n++){
    const u=n%((cols-1)*3+1)/3,v=Math.floor(n/((cols-1)*3+1))/3;
    const i=Math.min(cols-2,Math.floor(u)),j=Math.min(rows-2,Math.floor(v)),a=j*cols+i;
    const h=lerp(lerp(heights[a],heights[a+1],u-i),lerp(heights[a+cols],heights[a+cols+1],u-i),v-j);
    const px=x+step*u,pz=z+step*v,r=Math.max(Math.abs(px),Math.abs(pz));
    const s=smoothstep(r,750,2100);
    const ridge=Math.sin(px/95+pz/47)*Math.cos(pz/156)*19+Math.sin(px/201-pz/43)*13;
    position.setXYZ(n,px,(h*(1+1.14*s)+Math.min(1,h/210)*(ridge+(rand()-.5)*48))*s-35*(1-s),pz);
    tint.copy(dark).lerp(pale,rand()*.28+.17*Math.sin(px/403)+.22);
    colors.push(tint.r,tint.g,tint.b);
  }
  shape.setAttribute("color",new T.Float32BufferAttribute(colors,3));
  shape.computeVertexNormals();
  const weather={value:0},clock={value:0};
  const noise=`
    float hash(vec2 p){return fract(sin(dot(mod(p,553.),vec2(79.4,17.2)))*4500.867);}
    float noise(vec2 p) {
      vec2 i=floor(p),a=fract(p);a=a*a*(3.-2.*a);
      return mix(mix(hash(i),hash(i+vec2(1.,0.)),a.x),
                 mix(hash(i+vec2(0.,1.)),hash(i+1.),a.x),a.y);
    }`;
  // Keep the 10 km horizon legible. The Atlas determines where high ground
  // breaks the skyline. Shading adds the small rock faces and orographic mist.
  const hills=new T.Mesh(shape,new T.ShaderMaterial({
    vertexColors:true,uniforms:{weather,clock},
    vertexShader:`
      varying vec3 pos,n,tint;
      void main(){
        n=normal; pos=position; tint=color;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      varying vec3 pos,n,tint;
      uniform float weather,clock;
      ${noise}
      void main(){
        float distanceToEye=length(pos-cameraPosition);
        float slope=1.-normalize(n).y;
        vec2 q=pos.xz*.005+pos.y*.003;
        float f=noise(q)*.4+noise(3.*q)*.26+noise(8.*q)*.17+noise(21.*q)*.1+noise(64.*q)*.07;
        float rock=smoothstep(.35,.8,slope+f*.42);
        vec3 base=mix(tint,vec3(.29,.26,.23),rock);
        float light=max(0.,dot(normalize(n),normalize(vec3(.8,.33,.06))));
        vec3 ridge=base*(.34+light)*(.35+f)*vec3(.87,.98,1.14);
        float haze=.17+.66*smoothstep(1400.,11700.,distanceToEye);
        vec3 air=mix(vec3(.39,.55,.69),vec3(.54,.65,.71),weather);
        vec3 outColor=mix(ridge,air,haze+weather*.14);
        float veil=1.-smoothstep(0.,220.,abs(pos.y-410.+155.*(f-.5)));
        float cloud=noise(pos.xz*.0014+clock*.003)*.64+f*.36;
        outColor=mix(outColor,vec3(.86,.91,.94),.84*veil*smoothstep(.32,.68,cloud));
        gl_FragColor=vec4(outColor,1.);
        #include <colorspace_fragment>
      }`
  }));
  scene.add(hills);
  const sky=new T.Mesh(new T.SphereGeometry(16000,48,32),new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,uniforms:{weather,clock},
    vertexShader:`
      varying vec3 ray;
      void main(){ ray=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }
    `,
    fragmentShader:`
      varying vec3 ray;
      uniform float weather,clock;
      ${noise}
      void main(){
        vec3 d=normalize(ray);
        float h=clamp(d.y,0.,1.);
        vec3 base=mix(vec3(.81,.87,.91),vec3(.11,.38,.72),pow(h,.57));
        vec2 p=d.xz/(.12+h)*2.5+vec2(clock*.007,clock*.003);
        float c=0.,amp=.54;
        for(int i=0;i<6;i++) {
          c+=noise(p)*amp;
          p=mat2(1.63,-1.29,1.29,1.63)*p+13.;amp*=.52;
        }
        float clouds=smoothstep(.04,.26,h)*smoothstep(.48-.29*weather,.72,c);
        vec3 white=mix(vec3(1.,.98,.94),vec3(.81,.88,.92),smoothstep(.63,.91,c));
        base=mix(base,white,clouds);
        float light=max(0.,dot(d,normalize(vec3(.7,.82,.39))));
        base+=vec3(1.,.86,.65)*(.6*pow(light,18.)+1.7*pow(light,450.));
        base=mix(base,vec3(.41,.49,.58)*(.85+.42*c),weather*.86);
        gl_FragColor=vec4(base,1.);
        #include <colorspace_fragment>
      }
    `
  }));
  sky.renderOrder=-2;
  scene.add(sky);
  const drops=[];
  for(let i=0;i<880;i++){
    const x=(rand()-.5)*37,y=rand()*23,z=(rand()-.5)*37;
    drops.push(x,y,z,x+.037,y-.55,z+.024);
  }
  const lines=new T.BufferGeometry();
  lines.setAttribute("position",new T.Float32BufferAttribute(drops,3));
  const rain=new T.LineSegments(lines,new T.LineBasicMaterial({color:"#f5faff",transparent:true,opacity:.32,depthWrite:false}));
  scene.add(rain);
  return function(t,camera,wet) {
    clock.value=t;weather.value=wet?1:0;
    sky.position.copy(camera.position);
    rain.visible=wet && camera.position.y<35;
    if(rain.visible){
      const p=lines.attributes.position;
      for(let i=0;i<p.count;i+=2){
        const y=(drops[i*3+1]+23-(t*15)%23)%23-5;
        p.setY(i,y);p.setY(i+1,y-.55);
      }
      p.needsUpdate=true;
      rain.position.copy(camera.position);
      if(Math.abs(rain.position.x)<13 && Math.abs(rain.position.z)<18)rain.visible=false;
    }
  };
};
