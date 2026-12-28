// Fit optional street models to the existing front wall, in local metres.
// Neither the walk network nor the selectable roof geometry depends on them.
globalThis.worldHomes=function({buildings,models={},travel,nav,place,plan,surface}){
  const stats={homes:0,doors:0,windows:0,shutters:0,balconies:0,lobbies:0};
  if(!Object.keys(models).some(id=>id.startsWith("homes-")))return {stats};
  const playable=new Set(plan.doors.map(d=>d.building.structureId));
  const {min,max,abs,hypot}=Math;
  const paints=[0xfff0d8,0xe3f6eb,0xd1e7fc,0xffddc5,0xfffcf5,0xceebdf,0xeedbc1];
  const shops=plan.data.buildings.filter(b=>b.kind==="mixed").map(b=>b.entrance);
  const best={frontage:-Infinity,balcony:-Infinity};
  buildings.fitHomes((p,n)=>{
    const {b,front,base,s,floor,start,end,inset,seed}=p;
    if(!playable.has(b.structureId)||inset<.23||floor<2.6)return;
    const windows=new Map(),style=seed>>>0;
    const rows=Array.from({length:b.floors},()=>[]);
    const tint=paints[style%paints.length];
    const apartment=b.housingKind==="apartments";
    const first=apartment?0:b.wall==="timber"?1:b.wall==="sheet"?2:(style>>>8)%3;
    // +X runs along the wall, +Z faces the street. Offsets refer to the
    // exterior plaster and finished floor, independent of the model pivot.
    const variant=(id,v)=>models[id]?.variants?.[v]?v:0;
    function attach(id,v,c,y,d,sx=1,sy=1,sz=1){
      const [x,h,z]=front.at(c,y,d-inset);
      place(id,x,h,z,front.yaw,sx,sy,sz,{structureId:b.structureId,tint,variant:v,near:23,aerial:55,far:115});
    }
    function cut(f,c,width,bottom,height,back){
      const opening={l:c-width/2,r:c+width/2,bottom,top:bottom+height,back};
      rows[f].push(opening);
      return opening;
    }
    const room=min(s-start,end-s);
    function lobbyFits(scale){
      if(b.ring.length!==4||b.ring.filter(v=>front.depth(v)>inset+4).length!==2)return false;
      // The side wall offsets at the plaster plane are start and w-end.
      // Project both along the straight sides to the back of the reveal.
      const ratio=(inset+4.4*scale+.04)/inset;
      return min(s-start*ratio,front.w-(front.w-end)*ratio-s)>1.6*scale;
    }
    const scale=min(.875,(floor-.19)/3.14);
    let door;
    if(apartment&&room>1.45&&inset>.8&&models["homes-common-lobby"]&&lobbyFits(scale)){
      // The lobby is a room. Seat its mouth at the entrance and run its
      // full depth into the ground floor, below the next landing.
      attach("homes-common-lobby",0,s,base-.1*scale,.05-2.2*scale,scale,scale,scale);
      door=cut(0,s,3.2*scale,base,3.14*scale,4.4*scale+.04);
      stats.lobbies++;
    }else if(room>.74&&models["homes-board-door"]){
      const id="homes-board-door",v=variant(id,room>.86&&style%4===0?2:0);
      // Centre the walking axis, seating the sill 24 mm below the landing.
      attach(id,v,s,base-.024,.05-.12);
      door=cut(0,s,v===2?1.568:1.2,base,2.5,.3);
    }
    if(door)stats.doors++;
    let balcony,folded=0;
    for(let f=0;f<b.floors;f++)for(let i=0;i<n;i++){
      const c=start+(end-start)*(i+.5)/n;
      const y=base+f*floor;
      if(!f&&abs(c-s)<1.9)continue;
      const margin=min(c-start,end-c-.36,f?Infinity:abs(c-s)-(door?door.r-s:.72)-.09);
      const key=f*n+i;
      // Recess one bay in a masonry wall. Deeper verandas and apartments
      // have a continuous upper gallery with its own floor, guard and posts.
      if(f===1&&b.floors===2&&p.eave-3.13>=base+2.5&&inset<.7&&b.wall==="masonry"&&style%3===0&&
          margin>2.145&&(end-start)/n>3.7&&!balcony&&models["homes-balcony"]){
        const id="homes-balcony",v=variant(id,(style>>>6)%2);
        // The unscaled bay owns both slabs. Its lower construction joint
        // lands inside the floor band and the deck stays inside the facade.
        const bottom=p.eave-3.13;
        attach(id,v,c,bottom,-.95);
        balcony=cut(f,c,4.2,bottom,3.12,1.98);
        windows.set(key,balcony);
        stats.balconies++;
      }else{
        const blades=first===2&&models["homes-louvres"];
        const id=blades?"homes-louvres":"homes-casement";
        if(!models[id]||margin<.73)continue;
        const shutter=first===1&&models["homes-shutter"]&&margin>1.22;
        const open=inset>.8&&!shutter&&(style+i)%3===0;
        const v=variant(id,blades?(style>>>3)%3:open?1:style&2);
        const width=blades&&v===0 ? .78 : 1.44;
        attach(id,v,c,y+.79,blades?-.048:0);
        windows.set(key,cut(f,c,width,y+.79,1.62,blades?.28:.46));
        if(shutter){
          const pose=variant("homes-shutter",margin>1.57&&(style+i)%4?1:inset>.8?2:0);
          attach("homes-shutter",pose,c,y+.79,0);
          if(pose===1)folded++;
          stats.shutters++;
        }
        stats.windows++;
      }
    }
    if(!door&&!windows.size)return;
    stats.homes++;
    // A three-quarter street view with sun on the front and a clear view of
    // both bays. Prefer a wide occupied frontage facing south-west.
    if(door&&windows.size>=2&&front.w>=7){
      const name=balcony?"balcony":"frontage";
      const mixed=balcony&&shops.some(([x,z])=>hypot(x-b.entrance[0],z-b.entrance[1])<35);
      const score=Math.cos(front.yaw+.83)*3+(mixed?3:0)+(b.detail==="veranda"?1:0)
        +min(3,folded)+(b.roof==="tile"?.75:0)
        +min(windows.size,5)*.24-abs(front.w-10)*.18;
      if(score>best[name]){
        const mid=balcony ? .35*(start+end)+.15*(balcony.l+balcony.r) : (start+end)/2;
        const [u,,v]=front.at(mid,0);
        const distance=balcony?max(9,front.w*.97):max(9.4,front.w*.9);
        for(const sign of [-1,1]){
          const [x,,z]=front.at(mid+sign*distance*.48,0,distance);
          if(!nav.free(x,z,"walk")||![s,mid,start+1,end-1].every(c=>{
            const [a,,b]=front.at(c,0);
            return nav.sight(x,z,a,b);
          }))continue;
          const target=base+(p.peak-base)*(balcony ? .45 : .39);
          const pitch=Math.atan2(target-surface.ground(x,z)-1.62,hypot(x-u,z-v));
          travel.stops[name]={title:b.label,x,z,mode:"walk",height:1.62,speed:0,fov:54,
            yaw:Math.atan2(u-x,z-v),pitch};
          best[name]=score;
          break;
        }
      }
    }
    for(const row of rows)row.sort((a,b)=>a.l-b.l);
    return {door,windows,rows,balcony};
  });
  return {stats};
};
