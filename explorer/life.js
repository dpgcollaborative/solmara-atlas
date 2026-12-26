// Market-day activity is illustrative. The clock moves the models along
// mapped streets independently of the journey planner's recorded timings.
globalThis.explorerLife = function(T,kit,data,surface,nav) {
  const group = new T.Group(), random = kit.random(334);
  const {smoothstep} = T.MathUtils;
  function layer(name) {
    const node = new T.Group();
    node.name = name;
    group.add(node);
    return node;
  }
  const square = MarindiSquare(kit).group, hall = MarindiHall(kit);
  group.add(square,hall);
  const booth = layer("Stall 12");
  booth.position.set(0,.026,-10);
  const hero = MarindiPerson(kit,{hero:true});
  hero.group.name = "Elvessa Corgan";
  booth.add(MarindiStall(kit),hero.group);
  const lamps = [-7,9].map(z => {
    const lamp = new T.PointLight("#ffe0b6",0,15);
    lamp.position.set(0,3.8,z);
    group.add(lamp);
    return lamp;
  });

  // The bank's outside machine is accessible independently of the hall.
  const atm = layer("AT-002");
  const door = nav.doors.find(d => d.siteId==="AT-002");
  atm.position.set(door.x,0,door.z);
  atm.rotation.y = Math.PI/2;
  const teal = "#155953", metal = "#bec6be", dark = "#213839";
  function box(...args) { kit.box(atm,...args); }
  box(teal,0,1.24,-.25,1.74,2.48,.78);
  box(metal,0,1.18,.16,1.28,1.78,.18);
  box(dark,0,1.41,.26,.91,.62,.06);
  box("#79c7ba",0,1.41,.3,.81,.51,.025);
  box(dark,0,.81,.265,.57,.103,.08);
  box(teal,0,1.02,.34,1.14,.095,.34);
  for (let i=0;i<4;i++) for (let j=0;j<3;j++)
    box(dark,(j-1)*.067,1.075,.305+.055*i,.052,.026,.043);
  box(teal,0,2.55,.14,2.12,.13,1.29);
  box("#e7aa45",0,2.51,.79,2.12,.058,.03);
  kit.sign(atm,"ATM",0,2.26,.158,1.21,.36,{bg:teal,ink:"#fff2d6",font:"bold 80px sans-serif"});
  kit.sign(atm,"Marindi Community Bank",0,1.41,.325,.76,.19,{bg:"#79c7ba",ink:dark});
  kit.finish(atm);
  nav.obstacles.push({x:door.x,z:door.z,radius:1.04});

  const crowd = layer("Market crowd"), walkers = layer("Foot traffic");
  const actors = [], pedestrians = [];
  const ellipse = new T.CircleGeometry(1,12).rotateX(-Math.PI/2);
  const shade = new T.MeshBasicMaterial({transparent:true,opacity:.2,color:0x402817,depthWrite:false});
  function person(parent,walk,vendor) {
    const actor = MarindiPerson(kit,{seed:1+actors.length+pedestrians.length,walk,vendor});
    const shadow = new T.Mesh(ellipse,shade);
    shadow.scale.set(.34,1,.25);
    actor.group.add(shadow);
    parent.add(actor.group);
    return actor;
  }
  function visitor(x,z,yaw,vendor=false) {
    const actor = person(crowd,false,vendor);
    actor.group.position.set(x,.03,z);
    actor.group.rotation.y = yaw;
    actors.push(actor);
  }
  for (const side of [-1,1]) {
    for (const z of [-14.5,-8.7,-2.9,2.9,8.7,14.5]) {
      visitor(side*6.65,z+.9*random(),-side*1.52,true);
      if (z!==-8.7 && z!==2.9) visitor(side*(3.68+.52*random()),z+1.6*random(),side*(1.22+.97*random()));
    }
    for (const z of [21.4,27,34,42]) visitor(side*(4.4+random()*1.97),z,random()*Math.PI*2);
  }
  for (const [x,z,r] of [[-9.36,21.5,1.58],[-10.8,28.5,1.33],[10.23,24.5,-1.62],[14.27,40,-1.5]])
    visitor(x,z,r,true);
  visitor(-8.14,27.7,-1.24);
  visitor(7.6,25.4,1.7);

  // Join cut edges in order along the east-west streets. Vehicles turn
  // smoothly into the opposite lane at each end of the circuit.
  const street = name => explorerPath(data.roads.filter(r => r.name===name)
    .flatMap(r => r.points).sort((a,b) => a[0]-b[0]));
  const market = street("Market Street"), school = street("Marindi Primary approach");
  const river = street("River Road"), island = explorerPath(data.journeys.open.points);
  const bridge = island.nearest(nav.bridge.x,nav.bridge.z).along;
  function circuit(path,start,end,radius,distance) {
    // Take the short U-turns more slowly than the straightaways.
    const arc = Math.PI*radius*(radius>1 ? 3 : 1), length = end-start;
    const phase = distance%(2*(length+arc));
    const reverse = phase>=length+arc;
    const s = reverse ? phase-length-arc : phase;
    const p = path.at(reverse ? end-Math.min(s,length) : start+Math.min(s,length));
    const angle = p.yaw + (reverse ? Math.PI : 0) - Math.PI*Math.max(0,s-length)/arc;
    return {x:p.x+radius*Math.cos(angle),z:p.z+radius*Math.sin(angle),yaw:Math.PI-angle};
  }
  const traffic = layer("Road traffic"), vehicles = [];
  function vehicle(path,from,to,offset,speed,kind,paint) {
    const model = MarindiVehicle(kit,{kind,paint});
    traffic.add(model);
    vehicles.push({path,from,to,offset,speed,model});
  }
  const west = market.nearest(-480,-128).along, east = market.nearest(480,-214).along;
  vehicle(market,west,east,46,6.1,"car","#248374");
  vehicle(market,west,east,385,6.1,"van","#e8b548");
  vehicle(market,west,east,1380,6.1,"car","#ad4939");
  vehicle(school,school.nearest(-480,-312).along,school.nearest(465,-398).along,85,5.6,"bus","#e79527");
  vehicle(school,school.nearest(-480,-312).along,school.nearest(465,-398).along,1210,5.6,"car","#f9ebce");
  vehicle(river,river.nearest(-475,44).along,river.nearest(-59,6).along,280,6.4,"van","#e9ce9d");
  vehicle(river,river.nearest(59,-4).along,river.nearest(468,-30).along,10,7,"car","#458193");
  for (const [offset,paint] of [[212,"#f1e5c4"],[634,"#178e86"]])
    vehicle(island,bridge-234,bridge+274,offset,8.3,"van",paint);

  function walker(path,start,length,offset,speed,sidewalk=true) {
    const actor = person(walkers,true,false);
    pedestrians.push({actor,path,start,length,offset,speed,sidewalk});
  }
  const aisle = explorerPath([[-2.65,-7],[-2.65,46]]);
  walker(aisle,0,53,22,1.04,false);
  walker(explorerPath([[2.65,-7],[2.65,46]]),0,53,65,.93,false);
  walker(market,west+8,43,9,1.09);
  walker(market,west+77,82,60,.96);
  walker(market,west+77,82,63,1.02);
  walker(school,school.nearest(-445,-314).along,81,39,1.16);
  walker(school,school.nearest(-445,-314).along,81,41,1.16);
  walker(river,river.nearest(64,-4).along,70,25,1.03);

  const flock = MarindiFlock(kit);
  group.add(flock.group);
  for (const parent of [crowd,walkers,hero.group,flock.group,traffic]) {
    parent.traverse(node => { if (node.isMesh) node.castShadow=false; });
  }
  function update(t,state) {
    const {x,z,closed} = state;
    const distance = Math.hypot(x,z);
    const near = (a,b,r) => (a-x)**2+(b-z)**2 < r*r;
    const high = state.mode==="fly" && state.height>130;
    booth.visible = !high && distance<68;
    atm.visible = distance<135;
    crowd.visible = !high && distance<105;
    for (const lamp of lamps) lamp.intensity = 20*(1-smoothstep(distance,22,64));
    if (booth.visible) {
      const wave = smoothstep(t%8,.25,1.3)*(1-smoothstep(t%8,3.7,4.6));
      hero.update(t,wave*(1-smoothstep(Math.hypot(x,z+10),6,17)));
    }
    if (crowd.visible) for (const actor of actors) {
      const p = actor.group.position;
      actor.group.visible = near(p.x,p.z,55);
      if (near(p.x,p.z,28)) actor.update(t);
    }
    walkers.visible = !high;
    if (walkers.visible) for (const {actor,path,start,length,offset,speed,sidewalk} of pedestrians) {
      const p = circuit(path,start,start+length,.26,offset+t*speed);
      if (sidewalk) {
        const yaw = path.at(start).yaw;
        p.x -= 3.78*Math.cos(yaw);
        p.z -= 3.78*Math.sin(yaw);
      }
      actor.group.visible = near(p.x,p.z,94) && nav.can(p.x,p.z,"walk",closed);
      if (!actor.group.visible) continue;
      actor.group.position.set(p.x,surface.ground(p.x,p.z)+(sidewalk ? .19 : .03),p.z);
      actor.group.rotation.y = p.yaw;
      actor.update(t*speed);
    }
    for (const {path,from,to,offset,speed,model} of vehicles) {
      const detour = closed && path===island;
      const start = detour && offset>300 ? bridge+56 : from;
      const end = detour && offset<=300 ? bridge-56 : to;
      const p = circuit(path,start,end,path===island ? 2.08 : 1.36,offset+t*speed);
      model.visible = near(p.x,p.z,high ? 710 : 285) && nav.can(p.x,p.z,"drive",closed);
      if (!model.visible) continue;
      model.position.set(p.x,surface.ground(p.x,p.z)+.032,p.z);
      const dx = Math.sin(p.yaw), dz = Math.cos(p.yaw);
      const rise = surface.ground(p.x+dx,p.z+dz)-surface.ground(p.x-dx,p.z-dz);
      model.rotation.set(-Math.atan2(rise,2),p.yaw,0,"YXZ");
    }
    flock.group.visible = !high && distance<260;
    if (flock.group.visible) flock.update(t%77);
  }
  return {group,update};
};
