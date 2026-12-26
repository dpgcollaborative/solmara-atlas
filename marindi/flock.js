// A flock passes the bridge and a second one crosses the square. Joint angles
// depend on the journey clock, so reversing or seeking never resets a wingbeat.
globalThis.MarindiFlock=function(kit) {
  const T=THREE;
  const group=new T.Group();
  const white="#fff5df",grey="#bdced2",dark="#263e4d";
  const {sphere,beam,mesh,finish}=kit;
  function wing(part,colour,triangles) {
    const geom=new T.BufferGeometry();
    geom.setAttribute("position",new T.Float32BufferAttribute(triangles.flat(),3));
    geom.computeVertexNormals();
    mesh(part,colour,geom);
  }
  const body=new T.Group();
  sphere(body,white,0,0,0,.098,.091,.265,7);
  sphere(body,white,0,.042,.208,.072,.077,.102,7);
  beam(body,"#d5942d",[0,.044,.269],[0,.03,.379],.027);
  wing(body,white,[[0,0,-.076],[.143,.035,-.372],[-.143,.035,-.372]]);
  finish(body);
  const primary=new T.Group(),tip=new T.Group();
  const a=[.046,0,.085],b=[.38,.03,.125],c=[.425,.03,-.08],d=[.046,0,-.14];
  wing(primary,grey,[a,b,c,a,c,d]);
  const e=[0,0,.125],f=[.289,0,-.009],g=[.25,-.016,-.14],h=[.045,0,-.08];
  wing(tip,white,[e,f,g,e,g,h]);
  wing(tip,dark,[f,[.464,-.064,-.238],g]);
  tip.position.set(.38,.03,0);
  primary.add(tip);
  const birds=[];
  function bird(x,y,z,heading,speed,time) {
    const model=body.clone();
    const wings=[primary.clone(),primary.clone()];
    wings[1].scale.x=-1;
    model.add(...wings);
    group.add(model);
    birds.push({model,wings,x,y,z,heading,speed,time});
  }
  for(let i=0;i<5;i++)bird(-45+i*3.1,58+.8*(i%3),141-i*2.7,-1.95,10,17.4);
  for(let i=0;i<6;i++)bird(9-i*3.65,16.9+Math.sin(i)*1.3,18+(i%3)*3,1.05,9.3,22.2);
  function update(t) {
    birds.forEach(({model,wings,x,y,z,heading,speed,time},i)=>{
      const d=(t-time)*speed,p=t*1.78+i;
      model.position.set(x+Math.sin(heading)*d,y+.27*Math.sin(p),z+Math.cos(heading)*d);
      model.rotation.set(.05*Math.cos(p),heading,.13*Math.sin(.63*p),"YXZ");
      const phase=t*(14+i*.21)+i*2.3;
      const stroke=T.MathUtils.smoothstep(Math.sin(p*.69),-.55,.1);
      const flex=.13+stroke*.57*Math.sin(phase);
      for(const [j,w] of wings.entries()){
        w.rotation.z=j?-flex:flex;
        w.children.at(-1).rotation.z=-.12+stroke*.45*Math.sin(phase-1.08);
      }
    });
  }
  return {group,update};
};
