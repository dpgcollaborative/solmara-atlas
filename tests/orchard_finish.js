const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const T=vm.runInThisContext(fs.readFileSync(require.resolve("../miniature/vendor/three/three.min.js"),"utf8")+"\nTHREE");
require("../marindi/kit.js");
require("../orchard/finish.js");
test("The road, stucco and earth all get the same stable material relief at a given seed",()=>{
  const tex=()=>orchardGrain(T,MarindiKit(T).random(99),128);
  const a=tex(),b=tex();
  assert.deepEqual(a.image.data,b.image.data);
  assert.equal(a.wrapS,T.RepeatWrapping);
  assert.equal(a.wrapT,T.RepeatWrapping);
  for(let channel=0;channel<4;channel++){
    const field=a.image.data.filter((_,i)=>i%4===channel);
    assert.ok(Math.max(...field)-Math.min(...field)>40,channel);
  }
});
test("Surfaces keep independent shader variants without changing signs or shared actors",()=>{
  const batches=["asphalt","soil","stone"].map(name=>{
    const mesh=new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial());
    mesh.name=name;return mesh;
  });
  const sign=new T.Mesh(new T.PlaneGeometry(),new T.MeshBasicMaterial());
  const group=new T.Group();group.add(...batches,sign);
  const basic=sign.material;
  const uniforms=orchardFinish(T,MarindiKit(T),[group]);
  assert.equal(new Set(batches.map(b=>b.material.customProgramCacheKey())).size,3);
  assert.equal(sign.material,basic);
  for(const b of batches){
    const sh={...T.ShaderLib.standard,uniforms:{}};
    b.material.onBeforeCompile(sh);
    assert.equal(sh.uniforms.wet,uniforms.wet);
    assert.match(sh.fragmentShader,/vStreet/);
  }
});
