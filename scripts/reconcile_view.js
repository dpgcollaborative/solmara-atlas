"use strict";
const $=id=>document.getElementById(id);
const d=JSON.parse($('data').textContent);
const rows=obj=>Object.values(obj);
const places=rows(d.places), sites=rows(d.sites), all={...d.areas,...d.places};
const byName=(a,b)=>a.name.localeCompare(b.name,"en")||a.code.localeCompare(b.code);
const esc=v=>String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const number=new Intl.NumberFormat("en-US");
const n=v=>number.format(v);
const pct=(v,t)=>t?(v*100/t).toFixed(1)+"%":"No cohort";
const rate=(v,t)=>t?v*100/t:null;
const kinds={hospitals:"Hospitals",healthCentres:"Health centres",nursingStations:"Nursing stations",civilOffices:"Civil counters"};
const modes=["civil","access","people"];
const presets={area:"XS-040204",mode:"civil",season:"rainy",service:"hospitals",delay:"0",site:"",cohort:"under5"};
let state;
const children=Object.fromEntries(Object.keys(all).map(id=>[id,d.places[id]?[id]:places.filter(p=>p.parents.includes(id)).map(p=>p.code)]));
function choose(id,list,title){
 const group=document.createElement("optgroup");
 group.label=title; $(id).append(group);
 for(const [code,text] of list)group.append(new Option(text,code));
}
for(const level of ["country","province","district","commune","settlement"]){
 const options=rows(all).filter(r=>r.level===level).sort(byName);
 choose("area",options.map(r=>[r.code,`${r.name} · ${level==="settlement"?r.district_name:level} · ${r.code}`]),level[0].toUpperCase()+level.slice(1));
}
$("site").append(new Option("Choose a site by ID or name",""));
for(const [service,name] of Object.entries(kinds)){
 $("service").append(new Option(name,service));
 choose("site",sites.filter(r=>r.service===service).map(r=>[r.site_id,r.site_id+" · "+r.name]),name);
}
function restore(){
 const p=new URLSearchParams(location.hash.slice(1));
 state={...presets};
 if(Object.hasOwn(all,p.get("area")))state.area=p.get("area");
 if(modes.includes(p.get("mode")))state.mode=p.get("mode");
 if(Object.hasOwn(kinds,p.get("service")))state.service=p.get("service");
 if(p.get("season")==="dry")state.season="dry";
 if(p.get("cohort")==="one")state.cohort="one";
 if(p.get("delay")==="1")state.delay="1";
 if(Object.hasOwn(d.sites,p.get("site")))openSite(p.get("site"),false);
 render(false);if(state.site)bringToView(d.sites[state.site].pos);else reset();
}
function openSite(id,update=true){
 const point=d.sites[id];
 Object.assign(state,{mode:point.service==="civilOffices"?"civil":"access",area:point.place_id,service:point.service,site:id});
 if(update){render();bringToView(point.pos)}
}
function total(code,variant){
 const key=[state.service,state.season,variant].join("-");
 return children[code].reduce((sum,id)=>sum+d.reach[id][key][0],0);
}
function compare(r){
 const stop=total(r.code,"official"),extended=total(r.code,"plus15");
 return {stop,extended,shown:state.delay==="1"?extended:stop};
}
function metric(label,value){return `<div class="metric"><span>${label}</span><b>${value}</b></div>`}
function pair(a,b,c,e){return `<div class="pair"><div><b>${a}</b><span class="note">${b}</span></div><div><b>${c}</b><span class="note">${e}</span></div></div>`}
function bar(value,total,extra=""){return `<div class="bar ${extra}"><i style="width:${rate(value,total)||0}%"></i></div>`}
function goto(key,label){return `<button class="route" data-goto="${key}">${esc(label)} ↗</button>`}
function lead(r){return `<div class="overline">${esc(r.level)} &nbsp; / &nbsp; ${r.code}</div><h2>${esc(r.name)}</h2>`}
function civil(r){
 const ratio=pct(r.under5_registered,r.age0_4),gap=r.age0_4-r.under5_registered;
 const local=r.level==="settlement";
 if(state.cohort==="one")return lead(r)+
 '<div id="headline">'+pct(r.registered_by_one,r.births)+'</div><p><b>'+n(r.registered_by_one)+'</b> of <b>'+n(r.births)+'</b> estimated births are registered within a year.</p>'+
 bar(r.registered_by_one,r.births)+pair(n(r.missed_by_one),"Births missed by age one",n(gap),"Under five without a registered birth")+
 '<h3>Children under five</h3>'+metric(n(r.under5_registered)+" of "+n(r.age0_4),ratio)+
 '<div class="call">The map shows the gap by age one. The under-five measure also includes children whose births were registered later.'+(local?" Settlement figures are simulated.":"")+'</div><button class="route" data-access="civilOffices">Check travel to a permanent counter →</button>';
 return lead(r)+`<div id="headline">${ratio}</div><p><b>${n(r.under5_registered)}</b> of <b>${n(r.age0_4)}</b> children under five have a registered birth.</p>`+
 bar(r.under5_registered,r.age0_4)+
 pair(n(gap),"Under five without a registered birth",n(r.missed_by_one),"Births missed by age one")+
 `<h3>Registration in the first year</h3>`+
 metric(n(r.registered_by_one)+" of "+n(r.births)+" estimated births",pct(r.registered_by_one,r.births))+
 `<p class="note">This counts one annual birth cohort. The under-five rate above covers five ages.</p>`+
 (local?`<div class="call">These are estimates within ${esc(r.commune_name)} commune. Coverage was published at commune level. No child is individually classified.</div>`:
 r.p1_u5<r.under5_registered?`<div class="call"><b>Why the denominator matters</b><br>The earlier population model put ${n(r.p1_u5)} children under five here. Combining it with the published count would give ${pct(r.under5_registered,r.p1_u5)}. Both figures above use the same boundary and edition.</div>`:
 `<div class="call">${n(r.residents)} residents live in this area. The map colours each commune by the share of children under five whose births are unregistered.</div>`)+
 `<button class="route" data-access="civilOffices">Check travel to a permanent counter →</button>`;
}
function variant(){return state.season+"-"+(state.delay==="1"?"plus15":"official")}
function serviceTotals(r){
 const selected=children[r.code];
 const key=variant();
 if(state.service==="hospitals"){
    const [served,unmet]=selected.reduce(([a,b],id)=>{
      const pair=d.capacity[id][key];return [a+pair[0],b+pair[1]];
    },[0,0]);
    return {served,unmet,unit:"annual resident equivalents",assumptions:"890 beds, 70% occupancy, 5 days per stay, 100 admissions per 1,000 people"};
 }
 if(state.service==="civilOffices"){
    const result={illustrative_within60:0,unknown_only_within60:0,beyond60:0,unreachable:0,without_ferries:0,unit:"annual births by settlement stop"};
    for(const id of selected){
       const b=d.places[id].births, route=d.counters[id];
       result[route[key]]+=b;
       if(route[key.replace(state.season,"no_ferry")]==="unreachable")result.without_ferries+=b;
    }
    return result;
 }
 return null;
}
function operations(r){
 const stats=serviceTotals(r);
 if(!stats)return "";
 if(state.service==="hospitals"){
    return '<details id="operations"><summary>How far do the 890 beds go?</summary>'+
    metric("Allocated within one hour",n(stats.served))+metric("Within reach but unallocated",n(stats.unmet))+
    '<p>Annual resident equivalents, using shortest trips first across all 14 hospitals. The exercise assumes 100 admissions per 1,000 people, five days per stay and 70% occupancy. No patient outcomes are inferred.</p></details>';
 }
 return '<details id="operations"><summary>Which counters have opening hours?</summary>'+
   '<p>For '+n(r.births)+' annual births, start at settlement stops. Eleven counters have example hours. The other eleven have no hours recorded.</p>'+
   metric("Within an hour, example hours",n(stats.illustrative_within60))+
   metric("Within an hour, unknown hours only",n(stats.unknown_only_within60))+
   metric("Over one hour",n(stats.beyond60))+metric("No route",n(stats.unreachable))+
   '<p>With both ferries suspended in rain, '+n(stats.without_ferries)+' births are in settlements without a route. These are geographic comparisons. Appointments and outcomes remain unknown.</p></details>';
}
function handoff(s){
 const h=d.handoffs[s.site_id]?.[variant()];
 if(!h?.civil_id)return "";
 return '<h3>Birth notification exercise</h3><p class="note">Nearest permanent counter from this stop in the '+state.season+' season. A possible handoff leaves registration to the registrar.</p>'+
   goto(h.civil_id,h.civil_id+" · "+d.sites[h.civil_id].name)+
   (h.backup_id?'<p class="note">Alternative in another settlement · '+esc(h.backup_id)+' ('+esc(h.backup_hours)+' hours)</p>':"");
}
function access(r){
 const result=compare(r);
 const ids=sites.filter(x=>x.service===state.service);
 const count=ids.filter(x=>x.position==="centre").length;
 const name=kinds[state.service].toLowerCase();
 const local=d.places[r.code];
 const note=local?`<p class="note">Residents start at home. ${r.code==="ST-0739"&&state.service==="civilOffices"?"Pyr’s visiting desk is separate from a permanent counter.":""}</p>`:"";
 const attempts=local&&state.service!=="civilOffices"?`<h3>Planned first contacts</h3><p class="note">The register assigns the following residents here, independently of travel time.</p>`+d.assignments[r.code].map(([id,pop])=>goto(id,d.sites[id].name+" · "+n(pop))).join("<br>"):"";
 return lead(r)+`<div id="headline">${n(result.shown)}</div><p>of ${n(r.residents)} residents <b>(${pct(result.shown,r.residents)})</b> can reach one of the ${ids.length} ${name} within an hour in the ${state.season} season.</p>`+
 note+`<h3>Allowing time after the last stop</h3>`+metric("At the modelled stop",n(result.stop))+bar(result.stop,r.residents)+
 metric("With 15 min at proxies",n(result.extended))+bar(result.extended,r.residents,"alt")+
 `<div class="call">${n(result.stop-result.extended)} fewer people fall within an hour with the extra time. ${count} of ${ids.length} sites lack a mapped entrance. The model chooses the quickest option again after adding the allowance.</div><p class="note">Walking, road and ferry travel from occupied doors. Access to a stop says nothing about opening hours, eligibility or available care.</p>`+operations(r)+attempts;
}

function people(r){
 const cohort=d.pyramids[r.code], top=Math.max(1,...cohort.flat());
 const pyramid=cohort.map(([m,f],i)=>{
   const band=i===16?"80+":(5*i)+"–"+(5*i+4);
   return `<div class="pyramidRow" title="${band} · ${n(m)} male · ${n(f)} female" aria-label="${band}, ${m} male, ${f} female"><i style="width:${100*m/top}%"></i><span>${band}</span><i style="width:${100*f/top}%"></i></div>`;
 }).reverse().join("");
 let trend="";
 const years=d.years[r.code];
 if(years){
   const lo=years[0][1],hi=years.at(-1)[1];
   const vals=years.map(r=>r[1]), min=Math.min(...vals),diff=Math.max(...vals)-min;
   const graph=years.map(([year,count],i)=>[i*300/19,51-47*(count-min)/(diff||1)].join(",")).join(" ");
   trend=`<h3>Modelled population since 2007</h3><svg class="chart" viewBox="0 0 300 55" preserveAspectRatio="none" aria-label="Population trend, 2007 to 2026"><polygon points="0,55 ${graph} 300,55" fill="#deefe7"/><polyline points="${graph}" stroke="#02796c" stroke-width="2" fill="none"/></svg><div class="note metric"><span>2007 · ${n(lo)}</span><span>2026 · ${n(hi)}</span></div>`;
 }
 return lead(r)+`<div id="headline">${n(r.residents)}</div><p>residents in ${n(r.households)} households</p>`+
 pair(n(r.age0_17),"Children under 18",n(r.age65_plus),"People aged 65+")+
 `<h3>Population by age</h3><div class="metric fine"><b style="color:#126b86">Male · ${n(r.male)}</b><b style="color:#a4422a">${n(r.female)} · Female</b></div>`+pyramid+trend+
 `<p class="note">${years?"Five-year bands use the published population controls.":"Settlement age and sex counts are simulated within the published commune totals."}</p>`+
 `<details><summary>What might schools need?</summary>`+metric("Children aged 6–11",n(r.age6_11))+metric("Primary pupils in scenario",n(r.primary_demand))+metric("Children aged 12–17",n(r.age12_17))+metric("Secondary pupils in scenario",n(r.secondary_demand))+`<p>Demand uses assumed participation rates. These are neither school rolls nor available places.</p></details>`;
}
function detail(s){
 const health=s.service!=="civilOffices";
 const stop=s.position==="centre";
 const link=s.refers_to?`<h3>Referral</h3>`+goto(s.refers_to,s.refers_to+" · "+d.sites[s.refers_to].name)+`<div class="note">The line shows the assigned referral, independent of the quickest route.</div>`:"";
 const facts=health?pair(n(+s.nurses),"Nurses",n(+s.midwives),"Midwives")+
 (s.service==="hospitals"?metric("Beds",n(+s.beds)):metric("Residents assigned in the plan",n(+s.assigned_residents)))+
 metric("Connection",esc(s.connection))+metric("Power / water",esc(s.power)+" / "+esc(s.water)):metric("Registrar",esc(s.registrar_id||"Unknown"))+`<p>${esc(s.access)}</p>`;
 return `<button class="back" data-back>← ${esc(s.place)} · area data</button>
 <div class="overline">${s.site_id} &nbsp; / &nbsp; ${esc(s.place)}</div><h2>${esc(s.name)}</h2>
 <p class="note">${esc(s.services.replaceAll(",",", ").replaceAll("-"," "))}</p>`+
 (stop?`<div class="call warn"><b>Settlement proxy · ${s.stop_id}</b><br>The trip ends at a settlement stop, ${n(Math.round(s.offset_m))} m from this symbol in a straight line. The final walk and entrance are unknown.</div>`:
 `<div class="call"><b>Mapped door · ${s.door_id}</b><br>${esc(s.label)}<br>The service stop is ${n(Math.round(s.door_offset_m))} m from the linked door in a straight line.</div>`)+facts+link+handoff(s)+
 (s.status==="review"?`<p class="note">Check the older story map before using this point at street scale. Its symbol is close to a mapped feature (${esc(s.issues.replaceAll("|",", "))}).</p>`:"")+
 (+s.shift_m?`<p class="note">The illustrative register symbol moved ${n(Math.round(s.shift_m))} m within its settlement to fit the revised built-up area.</p>`:"");
}
const themes={
 civil:{title:"Children under five without a registered birth",colors:["#fff0c8","#98d7b6","#3eac99","#126663"],bands:[8,12,18],value:r=>rate(r.age0_4-r.under5_registered,r.age0_4)},
 access:{title:"Residents beyond an hour’s journey",colors:["#fff2d4","#f9b874","#e36a42","#a72e38"],bands:[25,50,75],value:r=>rate(r.residents-compare(r).shown,r.residents)},
 people:{title:"Share of residents aged 65 and over",colors:["#f4edc8","#96c9ce","#518fa8","#25506a"],bands:[5,7.5,10],value:r=>rate(r.age65_plus,r.residents)}
};
function activeTheme(){
 if(state.mode==="civil"&&state.cohort==="one")return {...themes.civil,title:"Births still unregistered at age one",value:r=>rate(r.missed_by_one,r.births)};
 return themes[state.mode];
}
const map=$("map");
const country=[0,0,748,668];
let box=country.slice();
const line=(p,stroke,w,fill="none",extra="")=>`<path d="${p}" fill-rule="evenodd" fill="${fill}" stroke="${stroke}" stroke-width="${w}" ${extra}/>`;
map.innerHTML=`<defs><clipPath id="coast"><path clip-rule="evenodd" d="${d.base.coast}"/></clipPath></defs>
 <image x="0" y="0" width="748" height="668" href="data:image/png;base64,${d.relief}" clip-path="url(#coast)"/>
 <g id="polys"></g><g pointer-events="none">${line(d.base.rivers,"#32859b75",.65)}${line(d.base.water,"#5b97ab",.6,"#b1dee6")}${line(d.base.districts,"#294455aa",.85)}${line(d.base.coast,"#163541",1.05)}<g id="selection"></g></g><g id="points"></g>`;
const labels=["Marindi","Navaro","Eastmere","Mero Quay","Ketterin","Velcor","Salvet Quay","Carrowen Harbour","Pyr Village","Orvan","South Cape"];
function draw(){
 const theme=activeTheme(), civilMode=state.mode==="civil", accessMode=state.mode==="access";
 const kind=civilMode?"civilOffices":state.service;
 const area=all[state.area];
 const legend=theme.bands;
 $("subject").textContent=(accessMode?kinds[kind]+" · "+state.season+(state.delay==="1"?" + 15 min":""):"Solmara")+"  /  By commune";
 $("title").textContent=theme.title;
 $("legend").innerHTML=theme.colors.map((color,i)=>`<span><i style="background:${color}"></i>${["Under "+legend[0]+"%",legend[0]+" to &lt;"+legend[1]+"%",legend[1]+" to &lt;"+legend[2]+"%",legend[2]+"% +"][i]}</span>`).join("");
 const subset=sites.filter(r=>r.service===kind);
 $("key").innerHTML=state.mode==="people"?"Select a commune or settlement":`<i class="dot"></i> ${subset.filter(r=>r.door_id).length} linked doors &nbsp; <i class="dot hollow"></i> ${subset.filter(r=>!r.door_id).length} proxies · ${kinds[kind].toLowerCase()} &nbsp; ▪ places`;
 const selected=new Set(children[area.code].map(k=>d.places[k].commune_code));
 let border="";
 $("polys").innerHTML=Object.entries(d.communes).map(([code,geometry])=>{
    const value=theme.value(d.areas[code]);
    const fill=value===null?"#eee":theme.colors[legend.filter(b=>value>=b-1e-9).length];
    if(selected.has(code)&&state.area!=="XS")border+=geometry;
    return line(geometry,"#fffbf0",.65,fill,`fill-opacity=".79" data-area="${code}"`)
 }).join("");
 $("selection").innerHTML=border?line(border,"#122e40",2.1):"";
 drawPoints();
}

function drawPoints(){
 const kind=state.mode==="civil"?"civilOffices":state.service;
 const chosen=d.sites[state.site], target=chosen&&d.sites[chosen.refers_to];
 const zoom=748/box[2],unit=1/zoom;
 const close=zoom>2.8;
 const relevant=p=>p[0]>box[0]-28&&p[0]<box[0]+box[2]+28&&p[1]>box[1]-28&&p[1]<box[1]+box[3]+28;
 let dots="",names="",links="";
 const seat=d.places[state.area];
 for(const p of places){
    const major=labels.includes(p.name)&&p.code.startsWith("ST-"), show=major||p===seat||close;
    if(!(show||state.mode==="people")||!relevant(p.pos))continue;
    const [x,y]=p.pos;
    const label=show&&(major||p===seat||zoom>5);
    const size=(p===seat?9:major?5:3)*unit;
    dots+=`<rect data-place="${p.code}" x="${x-size/2}" y="${y-size/2}" width="${size}" height="${size}" fill="#2a4d57" stroke="#fffaf0" stroke-width="${unit}"/>`;
    if(label){
       const left=(x-box[0])/box[2]>.77;
       const dx=left?-8:8;
       const dy=["Eastmere","Navaro","Velcor","Pyr Village","South Cape"].includes(p.name)?-8:12;
       names+=`<text text-anchor="${left?"end":"start"}" transform="translate(${x},${y}) scale(${unit})" style="font-size:${major?12:10}px" x="${dx}" y="${dy}">${esc(p.name)}</text>`;
    }
 }
 const marker=(s,highlight=false)=>{
    const [x,y]=s.pos;
    const proxy=s.position==="centre";
    const size=state.mode==="access"&&["nursingStations","healthCentres"].includes(kind)&&!close?3.7:5.4;
    return `<g transform="translate(${x},${y}) scale(${unit})" data-site="${s.site_id}">
     ${highlight?'<circle r="10" fill="#fff9df" stroke="#253540" stroke-width="1.8"/>':""}
     <circle r="${size+1.25}" fill="white" opacity=".94"/>
     <circle r="${size}" stroke-width="2" stroke="${proxy?"#a03818":"#163448"}" fill="${proxy?"#fffaf0":"#163448"}"/>
     </g>`;
 };
 if(state.mode!=="people"){
    for(const item of sites)if(item.service===kind&&item!==chosen&&item!==target&&relevant(item.pos))dots+=marker(item);
    if(chosen){
       if(target){
          links+=line("M"+chosen.pos.join(",")+" L"+target.pos.join(","),"#163142",2,"none",'stroke-dasharray="4 3" pointer-events="none"');
          dots+=marker(target,true);
       }
       dots+=marker(chosen,true);
    }
 }
 $("points").innerHTML=links+dots+names;
 const scale=Math.min(map.clientWidth/box[2],map.clientHeight/box[3]);
 const km=zoom<=1.5?20:zoom<=4?10:zoom<=8?5:2;
 $("ruler").style.width=(km*5*scale)+"px";
 $("ruler").previousElementSibling.textContent=km+" km";
}
function setBox(center,w){
 w=Math.min(748,Math.max(748/16,w));
 const h=w*668/748;
 const clamp=(z,d,limit)=>Math.min(limit-d,Math.max(0,z-d/2));
 box=[clamp(center[0],w,748),clamp(center[1],h,668),w,h];
 map.setAttribute("viewBox",box.join(" "));$("hover").hidden=true;
 drawPoints();
}
function middle(){return [box[0]+box[2]/2,box[1]+box[3]/2]}
function reset(){setBox([374,334],748)}
function bringToView(pos){
 const [x,y]=pos;
 if(x<box[0]||x>box[0]+box[2]||y<box[1]||y>box[1]+box[3]||box[2]>170)setBox(pos,135);
}
$("in").onclick=()=>setBox(middle(),box[2]*.62);
$("out").onclick=()=>setBox(middle(),box[2]/.62);
$("reset").onclick=reset;
new ResizeObserver(drawPoints).observe(map);
let drag=null;
function hit(el){return el?.closest("[data-site],[data-area],[data-place]")?.dataset}
function selectArea(id){
 state.area=id;state.site="";render();
 if(d.places[id]&&box[2]<748)bringToView(d.places[id].pos);
 else if(!d.places[id])reset();
}
map.addEventListener("pointerdown",e=>{
 if(e.button!==0)return;
 drag={x:e.clientX,y:e.clientY,w:map.getScreenCTM().a,start:middle(),selected:hit(e.target),distance:0};
 map.setPointerCapture(e.pointerId);
});
map.addEventListener("pointerup",()=>{
 const event=drag;drag=null;
 if(event&&event.distance<5&&event.selected){
    const s=event.selected;
    if(s.site)openSite(s.site);
    else {state.area=s.area||s.place;state.site="";render()}
 }
});
map.onpointercancel=()=>drag=null;
map.onpointermove=e=>{
 if(drag){
    const x=drag.x-e.clientX,y=drag.y-e.clientY;
    drag.distance=Math.max(drag.distance,Math.hypot(x,y));
    if(drag.distance>=5)setBox([drag.start[0]+x/drag.w,drag.start[1]+y/drag.w],box[2]);
    return;
 }
 const s=hit(e.target);
 const tip=$("hover");
 tip.hidden=!s||e.pointerType==="touch";
 if(tip.hidden)return;
 const row=s.site?d.sites[s.site]:all[s.area||s.place];
 const val=s.site?null:activeTheme().value(row);
 tip.textContent=s.site?row.site_id+" · "+row.name+" · "+(row.door_id?"Linked door":"Proxy stop"):row.name+" · "+(val===null?"No cohort":val.toFixed(1)+"%");
 const rect=map.getBoundingClientRect();
 tip.style.left=Math.max(5,Math.min(rect.width-tip.offsetWidth-6,e.clientX-rect.left+10))+"px";
 tip.style.top=Math.max(0,e.clientY-rect.top-tip.offsetHeight-13)+"px";
};
map.onpointerleave=()=>$("hover").hidden=true;
function render(write=true){
 const r=all[state.area];
 const s=d.sites[state.site];
 $("area").value=r.code;$("site").value=state.site;
 $("service").value=state.service;$("season").value=state.season;$("delay").checked=state.delay==="1";
 $("cohort").hidden=state.mode!=="civil"||!!s;$("byOne").checked=state.cohort==="one";
 $("filters").hidden=state.mode!=="access"||!!s;
 for(const button of document.querySelectorAll("[data-mode]"))button.setAttribute("aria-pressed",button.dataset.mode===state.mode);
 $("story").innerHTML=s?detail(s):({civil,access,people})[state.mode](r);
 $("hover").hidden=true;
 draw();
 if(write){
   const hash="#"+new URLSearchParams(state);
   if(hash!==location.hash)history.replaceState(null,"",hash);
 }
}
$("area").onchange=e=>selectArea(e.target.value);
$("site").onchange=e=>{
 if(e.target.value)openSite(e.target.value);
 else selectArea(state.area);
 if(innerWidth<840)$("story").scrollIntoView({block:"start"});
};
for(const id of ["service","season"])$(id).onchange=e=>{state[id]=e.target.value;render()};
$("byOne").onchange=e=>{state.cohort=e.target.checked?"one":"under5";render()};
$("delay").onchange=e=>{state.delay=e.target.checked?"1":"0";render()};
document.addEventListener("click",e=>{
 const button=e.target.closest("button");
 if(!button)return;
 const b=button.dataset;
 if(b.mode){state.mode=b.mode;state.site="";render();reset()}
 if(b.jump){const [mode,area]=b.jump.split("/");state={...presets,mode,area};if(area==="ST-0739")state.service="civilOffices";render();reset();window.scrollTo(0,0)}
 if(b.goto){openSite(b.goto);if(innerWidth<840)$("story").scrollIntoView()}
 if(b.access){Object.assign(state,{mode:"access",service:b.access});render()}
 if("back" in b){state.site="";render()}
});
$("save").onclick=()=>{
 const r=all[state.area];
 const s=d.sites[state.site]||null;
 const result={edition:"2026.8-P2",geography:"2026.8-G2",as_of:"2026-01-01",fictional:true,selection:state,scope:r,source:r.level==="settlement"?"simulated within commune":"published area controls with P2 scenario fields",site:s};
 if(state.mode==="people")Object.assign(result,{ages:d.pyramids[r.code].map(([male,female],i)=>({from_age:i*5,male,female})),population_by_year:d.years[r.code]||null});
 if(state.mode==="access"&&!s)Object.assign(result,{exercise:serviceTotals(r),within60:compare(r),unit:"residents",mode:"mixed G2 with occupied door walks",stop:"to service or settlement stop",extended:"reselect with 15 extra minutes at settlement proxies"});
 const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+"\n"],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download="Solmara-P2-"+(s?s.site_id:r.code)+"-"+state.mode+".json";a.click();
 setTimeout(()=>URL.revokeObjectURL(url),1500);
};
window.addEventListener("hashchange",restore);
restore();
