// Contact shade in camera space, highlight roll-off and a reflected wet lane.
// Depth reconstruction follows the active projection from high flight to walking.
globalThis.worldFilm=function(T,renderer,scene,camera,grain,street,small,dusk){
  const half=renderer.extensions.has("EXT_color_buffer_float");
  const target=new T.WebGLRenderTarget(1,1,{
    type:half?T.HalfFloatType:T.UnsignedByteType,samples:small?0:Math.min(4,renderer.capabilities.maxSamples),
    depthTexture:new T.DepthTexture(1,1,T.UnsignedIntType)
  });
  const mirror=new T.WebGLRenderTarget(1,1);
  const cameraBelow=camera.clone(false);
  grain.mirror.value=mirror.texture;
  const post=new T.Scene(),eye=new T.OrthographicCamera(-1,1,1,-1,0,1);
  const material=new T.ShaderMaterial({
    uniforms:{image:{value:target.texture},depth:{value:target.depthTexture},size:grain.viewSize,
      invProj:{value:camera.projectionMatrixInverse},toWorld:{value:camera.matrixWorld},wet:grain.wet,dusk},
    vertexShader:`varying vec2 v;
      void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`varying vec2 v;
      uniform sampler2D image,depth;
      uniform vec2 size;
      uniform float wet,dusk;
      uniform mat4 invProj,toWorld;
      vec3 viewAt(vec2 uv){
        vec4 p=invProj*vec4(uv*2.-1.,texture2D(depth,uv).r*2.-1.,1.);
        return p.xyz/p.w;
      }
      float shade(float seed){
        vec3 p=viewAt(v);
        if(-p.z>110.)return 1.;
        vec2 u=vec2(1./size.x,0.),w=vec2(0.,1./size.y);
        vec3 r=viewAt(v+u)-p,l=p-viewAt(v-u),t=viewAt(v+w)-p,b=p-viewAt(v-w);
        vec3 n=normalize(cross(abs(r.z)<abs(l.z)?r:l,abs(t.z)<abs(b.z)?t:b));
        float a=seed*6.283,occ=0.;
        vec2 d=vec2(cos(a),sin(a));
        const int steps=`+String(small?6:11)+`;
        for(int i=0;i<steps;i++){
          d=mat2(-.73737,.67549,-.67549,-.73737)*d;
          float ratio=(float(i)+.35+seed)/float(steps);
          float extent=clamp(.78*size.y/(-p.z),6.,98.)*ratio*ratio+1.6;
          vec3 q=viewAt(v+round(d*extent)/size)-p;
          float h=length(q);
          occ+=max(0.,dot(n,q)/max(.0001,h)-.052)*(1.-smoothstep(.19,1.8,h));
        }
        return 1.-min(.66,1.93*occ/float(steps))*(1.-smoothstep(42.,110.,-p.z));
      }
      void main(){
        float g=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
        vec3 c=texture2D(image,v).rgb*shade(g);
        // Blend the near and far relief at a common mist level. Leave
        // the crests visible and avoid veiling the playable neighbourhood.
        vec3 p=viewAt(v);
        vec3 ray=mat3(toWorld)*normalize(p);
        float rise=ray.y+toWorld[3].y*.00031;
        float mist=(1.-smoothstep(.018,.119,rise))*smoothstep(780.,1600.,length(p));
        vec3 vapour=mix(vec3(.47,.61,.695),vec3(.69,.31,.215),dusk);
        c=mix(c,mix(vapour,vec3(.4,.51,.585),wet),mist);
        vec2 px=3.5/size;
        vec3 sheen=texture2D(image,v+px).rgb+texture2D(image,v-px).rgb+
          texture2D(image,v+vec2(-px.x,px.y)).rgb+texture2D(image,v+vec2(px.x,-px.y)).rgb;
        c+=max(vec3(0.),sheen*.25-.75)*.095;
        c*=mix(vec3(1.19,1.22,1.29),vec3(1.10,1.23,1.32),wet);
        float peak=max(max(c.r,c.g),c.b);
        if(peak>.68)c*=(.68+.32*(1.-exp(-3.125*(peak-.68))))/peak;
        float grey=dot(c,vec3(.24,.68,.08));
        c=mix(vec3(grey),c,.98-.1*wet);
        c+=vec3(.002,.003,.006)*(1.-smoothstep(.0,.32,grey));
        c*=1.025-.39*dot(v-.5,v-.5);
        gl_FragColor=vec4(max(c,vec3(0.)),1.);
        #include <colorspace_fragment>
        gl_FragColor.rgb+=.014*(g-.5);
      }`
  });
  post.add(new T.Mesh(new T.PlaneGeometry(2,2),material));
  function resize(){
    const size=renderer.getDrawingBufferSize(grain.viewSize.value);
    target.setSize(size.x,size.y);
    mirror.setSize(Math.ceil(size.x*.37),Math.ceil(size.y*.37));
  }
  function draw(t,wet,reflect,level){
    grain.wet.value=wet?1:0;grain.elapsed.value=t;
    if(reflect){
      cameraBelow.copy(camera,false);cameraBelow.position.y=2*level-camera.position.y;
      cameraBelow.rotation.x*=-1;
      street.group.visible=false;
      renderer.setRenderTarget(mirror);
      renderer.render(scene,cameraBelow);
      street.group.visible=true;
    }
    renderer.setRenderTarget(target);renderer.render(scene,camera);
    renderer.setRenderTarget(null);renderer.render(post,eye);
  }
  return {resize,draw};
};
