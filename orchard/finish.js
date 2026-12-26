// Four tileable channels: mineral grain, broad patches, chips and fissures.
// All the static surfaces use metre coordinates so neighbouring batches line up.
globalThis.orchardGrain=function(T,rand,n=512){
  const rgb=new Uint8ClampedArray(n*n*4),noise=new Float32Array(n*n);
  for(let i=0;i<noise.length;i++)noise[i]=rand()-.5;
  const {lerp}=T.MathUtils;
  function field(x,y,scale){
    const u=x/scale,v=y/scale,i=u|0,j=v|0;
    const a=i,b=(i+1)%(n/scale),c=j*n,d=((j+1)%(n/scale))*n;
    const f=z=>z*z*(3-2*z);
    return lerp(lerp(noise[c+a],noise[c+b],f(u-i)),lerp(noise[d+a],noise[d+b],f(u-i)),f(v-j));
  }
  for(let j=0;j<n;j++)for(let i=0;i<n;i++){
    const k=j*n+i;
    const grit=noise[k]*.79+field(i,j,2)*.49+field(i,j,4)*.26;
    const broad=field(i,j,64)*.91+field(i,j,32)*.49+field(i,j,16)*.3+field(i,j,4)*.17;
    const chips=field(i,j,8)*.6+field(i,j,32)*.28+grit*.75;
    rgb[4*k]=128+198*grit;
    rgb[4*k+1]=128+208*broad;
    rgb[4*k+2]=128+238*chips;
    rgb[4*k+3]=255;
  }
  function seam(x,y,a,steps,level){
    for(let i=0;i<steps;i++){
      a+=(rand()-.5)*1.12;
      x+=Math.cos(a);y+=Math.sin(a);
      const ix=(x+n*4|0)%n,iy=(y+n*4|0)%n;
      const k=(ix+iy*n)*4;
      rgb[k+3]=rand()*75+level*38;
      if(!level && rand()<.024)seam(x,y,a+rand()*2.9-1.45,steps*.35,1);
    }
  }
  for(let i=0;i<11;i++)seam(rand()*n,rand()*n,rand()*6.28,n*(.11+rand()*.42),0);
  const texture=new T.DataTexture(new Uint8Array(rgb.buffer),n,n);
  texture.wrapS=texture.wrapT=T.RepeatWrapping;
  texture.generateMipmaps=true;
  texture.magFilter=T.LinearFilter;
  texture.minFilter=T.LinearMipMapLinearFilter;
  texture.anisotropy=4;
  texture.needsUpdate=true;
  return texture;
};

globalThis.orchardFinish=function(T,kit,groups){
  const uniforms={grit:{value:orchardGrain(T,kit.random(57311))},wet:{value:0},elapsed:{value:0},
    mirror:{value:null},viewSize:{value:new T.Vector2()}};
  const done=new Map();
  for(const group of groups)group.traverse(o=>{
    if(!o.isMesh||!o.material.isMeshStandardMaterial||o.material.emissive.getHex()!==0)return;
    const role=["asphalt","soil","earth","path"].includes(o.name)?o.name:"stone";
    const k=role+o.material.id;
    if(done.has(k)){o.material=done.get(k);return}
    const mat=o.material=o.material.clone();
    done.set(k,mat);
    const road=role==="asphalt",sand=role==="soil"||role==="earth"||role==="path";
    mat.customProgramCacheKey=()=>"lane-"+role;
    mat.onBeforeCompile=sh=>{
      Object.assign(sh.uniforms,uniforms);
      sh.vertexShader="varying vec3 vStreet; varying vec3 vFace; varying vec2 vBand;\n"+sh.vertexShader.replace(
        "#include <project_vertex>","#include <project_vertex>\n vStreet=(modelMatrix*vec4(transformed,1.)).xyz; vFace=mat3(modelMatrix)*objectNormal; vBand=uv;");
      sh.fragmentShader=`varying vec3 vStreet; varying vec3 vFace; varying vec2 vBand;
        uniform sampler2D grit,mirror;
        uniform float wet, elapsed;
        uniform vec2 viewSize;
        `+sh.fragmentShader.replace("#include <color_fragment>",`#include <color_fragment>
        vec3 nn=abs(normalize(vFace));
        vec2 st=(nn.y>.68?vStreet.xz:(nn.x>nn.z?vStreet.zy:vStreet.xy));
        vec4 fine=texture2D(grit,st*.64);
        vec4 aggregate=texture2D(grit,st*.23);
        vec4 large=texture2D(grit,st*.067);
        float patchiness=(large.g-.5)*.8+(aggregate.g-.5)*.52+(fine.g-.5)*.25;
        float sand=(fine.r-.5)*.76+(aggregate.r-.5)*.56+(fine.b-.5)*.29;
        float stain=clamp(1.0+patchiness*.47+sand*.45,.45,1.52);
        float flecks=smoothstep(.71,.95,fine.b+patchiness*.15);
        float rainCover=0.;
        ${road?`
          float crossZ=vStreet.z+163.3-(vStreet.x+444.)*.06635;
          float d=abs(crossZ);
          float shoulder=smoothstep(1.39,2.18,d+patchiness*.29)*(1.-smoothstep(2.15,2.4,d))*
            smoothstep(-468.,-461.,vStreet.x)*(1.-smoothstep(-430.,-426.,vStreet.x));
          float track=(1.-smoothstep(.06,.68,abs(d-1.06)))*(1.-smoothstep(-430.,-416.,vStreet.x));
          vec3 roadBase=mix(vec3(.096,.109,.13),vec3(.183,.17,.158),clamp(.5+1.6*patchiness,0.,1.));
          float lane=abs(vBand.x);
          float spur=step(vStreet.x,-477.)*step(vStreet.z,-134.);
          if(spur>.5 && (lane>2.22+patchiness*.46+.074*fine.b||vBand.y<.34+patchiness*.91))discard;
          float paving=.94-.14*track-.35*shoulder-.18*spur*smoothstep(1.71,2.38,lane);
          float seam=mix(.37,1.,smoothstep(.03,.91,aggregate.a));
          float repair=.27*smoothstep(.305,.336,patchiness+aggregate.b*.078);
          diffuseColor.rgb=roadBase*paving*seam*max(.34,stain+sand*.65-repair)+flecks*.052;
          // Remnants of short white edge marks on the two through streets.
          float paint=step(abs(lane-2.74),.044)*step(mod(vBand.y,5.3),1.16);
          diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.69,.668,.584),paint*.63*smoothstep(.15,.64,fine.b+patchiness));
          rainCover=wet*(.22+.78*smoothstep(.13,.25,patchiness+.14*aggregate.b+shoulder*.18));
          diffuseColor.rgb*=1.-wet*.51;
        `:sand?`
          vec3 soil=mix(vec3(.155,.107,.063),vec3(.34,.254,.133),.5+patchiness);
          vec3 grass=mix(vec3(.086,.114,.037),vec3(.22,.249,.075),.5+aggregate.g-.5);
          float growth=smoothstep(-.32,.08,patchiness+sand*.22);
          diffuseColor.rgb=${role==="soil"?"mix(soil,grass,growth)":role==="earth"?"soil":"soil*1.14"}*max(.34,stain+sand*.59+flecks*.23)*(1.-wet*.39);
        `:`
          float vertical=texture2D(grit,vec2(st.x*.68,st.y*.049)).g;
          float tide=1.-smoothstep(.06,.65,vStreet.y-1.69+patchiness*.95);
          float weather=clamp(.17+patchiness*.55+.21*vertical+.33*tide,0.,.92);
          float chips=smoothstep(.73,.79,weather*.75+.19*aggregate.b+.16*fine.g);
          diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.49,.414,.32),chips*.61);
          diffuseColor.rgb*=clamp(stain+.055-.23*weather-.25*tide+.13*(vertical-.5)+.07*flecks,.33,1.46);
          diffuseColor.rgb*=1.-wet*(.1+.19*nn.y);
        `}`)
      .replace("#include <normal_fragment_maps>",`#include <normal_fragment_maps>
        normal=normalize(normal+vec3(fine.r-.5,aggregate.r-.5,fine.b-.5)*${road?".29":sand?".23":".13"});`)
      .replace("#include <opaque_fragment>",`${road?`
        if(wet>.01){
          vec2 uv=gl_FragCoord.xy/viewSize;
          vec2 ripples=vec2(aggregate.r-.5,aggregate.b-.5)*.014;
          ripples.y+=sin(st.x*14.+st.y*19.+elapsed*4.)*.003;
          vec3 reflection=texture2D(mirror,vec2(uv.x,1.-uv.y)+ripples).rgb;
          float grazing=pow(max(0.,1.-abs(normalize(cameraPosition-vStreet).y)),2.);
          outgoingLight=mix(outgoingLight,reflection,(.22+.56*grazing)*rainCover);
        }`:""}
        #include <opaque_fragment>`);
    };
  });
  return uniforms;
};

// A depth-aware contact shadow pass. Sample at two physical scales so
// the bicycle and the underside of an eave both meet the surface below.
globalThis.orchardFilm=function(T,renderer,scene,camera,street,uniforms,mobile){
  const hdr=renderer.extensions.has("EXT_color_buffer_float");
  const target=new T.WebGLRenderTarget(1,1,{
    type:hdr?T.HalfFloatType:T.UnsignedByteType,samples:mobile?0:Math.min(4,renderer.capabilities.maxSamples),
    depthTexture:new T.DepthTexture(1,1,T.UnsignedIntType)
  });
  const reflected=new T.WebGLRenderTarget(1,1);
  const lower=camera.clone();
  uniforms.mirror.value=reflected.texture;
  const film=new T.Scene(),eye=new T.OrthographicCamera(-1,1,1,-1,0,1);
  const pass=new T.ShaderMaterial({
    uniforms:{image:{value:target.texture},zmap:{value:target.depthTexture},size:uniforms.viewSize,
      invProj:{value:camera.projectionMatrixInverse},toWorld:{value:camera.matrixWorld},wet:uniforms.wet},
    vertexShader:`varying vec2 v;
      void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`varying vec2 v;
      uniform mat4 invProj,toWorld;
      uniform sampler2D image,zmap;
      uniform vec2 size;
      uniform float wet;
      vec3 pos(vec2 p){
        vec4 q=invProj*vec4(2.*p-1.,texture2D(zmap,p).x*2.-1.,1.);
        return q.xyz/q.w;
      }
      float grain(vec2 p){return fract(52.982*.999*fract(dot(p,vec2(.06711056,.00583715))));}
      float occlusion(vec3 p,float seed){
        if(-p.z>66.)return 0.;
        vec2 u=vec2(1./size.x,0.),w=vec2(0.,1./size.y);
        vec3 r=pos(v+u)-p,l=p-pos(v-u),t=pos(v+w)-p,b=p-pos(v-w);
        vec3 n=normalize(cross(abs(r.z)<abs(l.z)?r:l,abs(t.z)<abs(b.z)?t:b));
        float a=seed*6.283,occ=0.;
        vec2 d=vec2(cos(a),sin(a));
        const int steps=${mobile?7:13};
        for(int i=0;i<steps;i++){
          d=mat2(-.73737,.67549,-.67549,-.73737)*d;
          float scale=(float(i)+.3+seed)/float(steps);
          float radius=clamp(.62*size.y/(-p.z),5.,114.)*scale*scale+1.7;
          vec3 s=pos(v+round(d*radius)/size)-p;
          float len=length(s);
          occ+=max(0.,dot(n,s)/max(.0001,len)-.052)*(1.-smoothstep(.16,1.25,len));
        }
        return min(.63,1.82*occ/float(steps))*(1.-smoothstep(28.,66.,-p.z));
      }
      void main(){
        float g=grain(gl_FragCoord.xy);
        vec3 p=pos(v),raw=texture2D(image,v).rgb;
        // At the valley floor humid air veils the join to the coarse DEM.
        if(-p.z>100.){
          float alt=(mat3(toWorld)*normalize(p)).y;
          float haze=(1.-smoothstep(.0,.115,alt))*smoothstep(100.,260.,-p.z);
          raw=mix(raw,vec3(.536,.672,.694),haze);
        }
        float ao=occlusion(p,g);
        vec3 c=raw*(1.-ao);
        vec2 r=vec2(1.)/size;
        vec3 glow=texture2D(image,v+r*3.).rgb+texture2D(image,v-r*3.).rgb+
          texture2D(image,v+vec2(-7.,6.)*r).rgb+texture2D(image,v+vec2(7.,-6.)*r).rgb;
        c+=max(vec3(0.),glow*.25-.64)*.086;
        vec3 balance=mix(vec3(1.,1.024,1.083),vec3(.96,1.027,1.08),wet);
        c*=balance*1.24;
        float peak=max(max(c.r,c.g),c.b);
        if(peak>.72)c*=(.72+.28*(1.-exp(-3.57*(peak-.72))))/peak;
        float grey=dot(c,vec3(.24,.68,.08));
        c=mix(vec3(grey),c,.94-.085*wet);
        c+=vec3(.003,.004,.007)*(1.-smoothstep(.0,.32,grey));
        c*=1.025-.38*dot(v-.5,v-.5);
        gl_FragColor=vec4(max(c,vec3(0.)),1.);
        #include <colorspace_fragment>
        gl_FragColor.rgb+=.016*(g-.5);
      }`
  });
  film.add(new T.Mesh(new T.PlaneGeometry(2,2),pass));
  function resize(){
    const size=renderer.getDrawingBufferSize(uniforms.viewSize.value);
    target.setSize(size.x,size.y);
    reflected.setSize(Math.ceil(size.x*.42),Math.ceil(size.y*.42));
  }
  function draw(t,wet,level){
    uniforms.wet.value=wet?1:0;uniforms.elapsed.value=t;
    if(wet){
      lower.copy(camera);lower.position.y=2*level-camera.position.y;
      lower.rotation.x*=-1;
      street.group.visible=false;
      renderer.setRenderTarget(reflected);
      renderer.render(scene,lower);
      street.group.visible=true;
    }
    renderer.setRenderTarget(target);renderer.render(scene,camera);
    renderer.setRenderTarget(null);renderer.render(film,eye);
  }
  return {resize,draw};
};
