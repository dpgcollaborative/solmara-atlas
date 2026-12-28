// Optional, ready-loaded metre-scale scene roots. Keep each skeleton with its
// meshes when placing the complete model. Only the two parked items take up
// new walking space. The ATM fits inside the existing east bay.
globalThis.worldMarketFit=function(T,scene,life,plan,surface,nav,models){
  const {atm,cycle,cart}=models||{};
  if(!atm&&!cycle&&!cart)return ()=>{};
  const original=life.group.getObjectByName("AT-002");
  function place(model,x,z,offset,yaw){
    model.position.set(x,surface.ground(x,z)+offset,z);
    model.rotation.y=yaw;
    scene.add(model);
    model.updateMatrixWorld(true);
    model.traverse(o=>{
      if(!o.isMesh)return;
      o.castShadow=o.receiveShadow=true;
      if(o.isSkinnedMesh){
        o.computeBoundingBox();
        o.computeBoundingSphere();
      }
    });
  }
  if(atm){
    const door=plan.doors.find(d=>d.siteId==="AT-002");
    // Match the hall tiles and keep the original offset from the east post.
    // The front faces +X. Only the hood overhangs the registered approach.
    place(atm,door.x-.13,original.position.z,.008,Math.PI/2);
    original.visible=false;
  }
  // Square paving sits 10 mm below the hall datum. Keep the centre aisle
  // open for the two streams of walkers and for the south door approach.
  if(cycle){
    place(cycle,-6.5,19.1,-.01,Math.PI/2);
    for(const dx of [-.56,0,.56])nav.obstacles.push({x:cycle.position.x+dx,z:cycle.position.z,radius:.66});
  }
  if(cart){
    place(cart,6.3,19.1,-.01,Math.PI);
    nav.obstacles.push({x:cart.position.x,z:cart.position.z,radius:.67});
  }
  // The market activity pass resets the original machine every frame.
  return p=>{
    const near=Math.hypot(p.x,p.z,p.height)<135;
    if(atm){original.visible=false;atm.visible=near}
    if(cycle)cycle.visible=near;
    if(cart)cart.visible=near;
  };
};
