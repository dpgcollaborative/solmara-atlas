"use strict";
const el = id => document.getElementById(id);
const db = JSON.parse(el("data").textContent);
const entries = obj => Object.entries(obj);
const ordered = Object.values(db.places).sort((a,b)=>a.name.localeCompare(b.name,"en") || a.place_id.localeCompare(b.place_id));
const districtNames = Object.fromEntries(entries(db.districts).sort((a,b)=>a[1].localeCompare(b[1],"en")));
const sum = (rows,fn) => rows.reduce((a,r)=>a+(typeof fn==="string" ? r[fn] : fn(r)),0);
const nf = new Intl.NumberFormat("en-US");
const num = v => typeof v==="number" ? nf.format(v):v;
const share = (n,total) => total ? (100*n/total).toFixed(1)+"%" : "—";
const escapeHTML = text => String(text).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const services = {all:"All offerings",civilOffices:"Civil registration",idCentres:"National ID",welfareOffices:"Welfare offices",hospitals:"Hospitals",healthCentres:"Health centres",nursingStations:"Nursing stations",primarySchools:"Primary schools",secondarySchools:"Secondary schools",bankBranches:"Bank branches",atms:"ATMs",moneyAgents:"Mobile money agents"};
const metrics = {age6_11:"Ages 6 to 11",age12_17:"Ages 12 to 17",age0_4:"Under five",age65_plus:"Age 65 and over",alone65:"65+ in one-person households"};
const groups = {all:"All residents","0-4":"Under five","5":"Age five","6-11":"Ages 6 to 11","12-17":"Ages 12 to 17","18-64":"Ages 18 to 64","65+":"Age 65 and over"};
const wet = {1:"Jan",2:"Feb",3:"Mar",4:"Apr",11:"Nov",12:"Dec"};
const pairs = Object.fromEntries([...new Set(db.schedules.map(r=>r.cancel_months))].map(k=>[k,k==="none"?"No cancellations":k.split("+").map(m=>wet[+m]).join(" & ")]));
const views = [...document.querySelectorAll("nav button")];
const options = {
  view:Object.fromEntries(views.map(b=>[b.dataset.view,b.textContent])),
  area:{XS:"Solmara",...districtNames,...Object.fromEntries(ordered.map(p=>[p.place_id,p.name]))},
  age:metrics, cohort:groups, scenario:{"":"Roads + ferries",_pyr:"Pyr ferry off",_foot:"Foot only"},
  layer:{time:"Travel time",both:"Coastal overlap"},walk:{30:"30 minutes",45:"45 minutes",60:"60 minutes"},
  limit:{60:"60 minutes",120:"120 minutes"},level:{25:"+25 cm",50:"+50 cm",100:"+1 metre",200:"+2 metres",300:"+3 metres"},
  school:{primary:"Primary",secondary:"Secondary"}, load:{low:"20% smaller",base:"Reference",high:"20% larger"},
  season:{dry:"Dry season",rainy:"Rainy season"},reach:{50:"50% reached",25:"25% reached"},closed:pairs,service:services,
  event:Object.fromEntries(db.events.map(r=>[r.event_id,r.date+" · "+r.story+" · "+r.event_id]))
};
const defaults={view:"people",area:"XS",age:"age6_11",cohort:"all",scenario:"",limit:"60",level:"100",layer:"time",walk:"60",school:"primary",load:"base",season:"rainy",reach:"50",closed:"02+11",service:"all",event:"E-012"};
let state;
const report=el("report");
function optionsHTML(choices,current) {
  return entries(choices).map(([v,label])=>`<option value="${escapeHTML(v)}" ${v===current?"selected":""}>${escapeHTML(label)}</option>`).join("");
}
function select(name,caption) {
  return `<label>${caption}<select id="${name}" data-field="${name}">${optionsHTML(options[name],state[name])}</select></label>`;
}
const controls=(...s)=>`<div class="controls">${s.join("")}</div>`;
const totals=(...pairs)=>`<div class="metrics">${pairs.map(([v,label])=>`<div class="metric"><b>${num(v)}</b><small>${label}</small></div>`).join("")}</div>`;
const note=t=>`<p class="note">${t}</p>`;
const callout=t=>`<div class="callout">${t}</div>`;
function table(head,rows,active=-1) {
  return `<table><thead><tr>${head.map(h=>`<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r,i)=>`<tr class="${i===active?"active":""}">${r.map(x=>`<td>${num(x)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function bar(label,n,total,color="var(--sea)") {
  return `<div class="line"><span>${label}</span><div class="track"><i style="width:${total?100*n/total:0}%;background:${color}"></i></div><b>${num(n)}</b><span class="fine">${share(n,total)}</span></div>`;
}
function heading(name,where,context) {
  return `<div class="eyebrow">${where}</div><h1>${escapeHTML(name)}</h1><p class="sub">${context}</p>`;
}
const svgNS="http://www.w3.org/2000/svg";
function svg(root,type,attributes,text) {
  const shape=document.createElementNS(svgNS,type);
  for (const [k,v] of entries(attributes)) shape.setAttribute(k,v);
  if(text!==undefined)shape.textContent=text;
  root.appendChild(shape);
  return shape;
}
for(const name of ["districts","provinces","coast","rivers","water","clip","halo"]){
  el(name).setAttribute("d",db.map[name]||db.map.coast);
}
el("shade").setAttribute("href","data:image/png;base64,"+db.map.relief);
const palette=["#709b9d","#146b77","#d8853e","#ab3728"];
const labels={"ST-0649":[-23,5],"ST-0516":[-14,-12],"ST-0012":[-10,-15],"ST-0271":[-13,-8],"ST-0904":[-15,1],"ST-0703":[14,9],"ST-0739":[-12,-11],"ST-0013":[10,-12]};
const dots={};
for(const p of [...ordered].sort((a,b)=>b.residents-a.residents)){
  const id=p.place_id;
  const dot=svg(el("dots"),"circle",{cx:p.x,cy:p.y,"data-id":id});
  dots[id]=dot;
  dot.addEventListener("click",()=>choose(id));
  dot.addEventListener("pointerenter",()=>{el("tip").textContent=dot.getAttribute("aria-label")});
  dot.addEventListener("pointerleave",()=>{el("tip").textContent=""});
}
function mapView(title,metric,ranges,descriptions,detail,highlight=state.area) {
  el("legend-title").textContent=title;
  el("legend").innerHTML=descriptions.map((label,i)=>`<span><i style="background:${palette[i]}"></i>${label}</span>`).join("");
  el("legend-note").textContent="Larger dots show more residents. "+detail;
  el("labels").replaceChildren();
  el("marker").replaceChildren();
  el("tip").textContent="";
  for(const p of ordered){
    const id=p.place_id,dot=dots[id];
    const [value,label]=metric(p);
    const category=ranges.filter(v=>value>=v).length;
    const active=highlight==="XS" || id===highlight || highlight===p.district_code;
    dot.setAttribute("r",2.4+Math.sqrt(p.residents)*0.041);
    dot.setAttribute("fill",palette[category]);
    dot.setAttribute("opacity",active?0.98:0.38);
    dot.setAttribute("aria-label",p.name+" · "+label);
    if(labels[id] && id!==highlight){
      const [x,y]=labels[id];
      svg(el("labels"),"text",{x:p.x+x,y:p.y+y,"text-anchor":x<0?"end":"start",opacity:active?1:.7},p.name);
    }
  }
  const p=db.places[highlight];
  if(p){
    const g=el("marker"),right=p.x<475,size=Math.max(+dots[p.place_id].getAttribute("r")+6,12);
    for(const [color,width] of [["#fffaf0",7],["#102f36",3.3]])svg(g,"circle",{cx:p.x,cy:p.y,r:size,stroke:color,"stroke-width":width,fill:"none"});
    svg(g,"text",{x:p.x+(right?1:-1)*(size+8),y:p.y+4,"text-anchor":right?"start":"end"},p.name);
  }
}
function countsMap(title,get) {
  mapView(title,p=>[get(p),num(get(p))],[1,100,1000],["Zero","1–99","100–999","1,000 or more"],"Select a dot to inspect a settlement.");
}
function area() {
  const key=state.area;
  const place=db.places[key],district=place?.district_code||key;
  const rows=place?[place]:key==="XS"?ordered:ordered.filter(p=>p.district_code===key);
  const title=options.area[key];
  const desc=place?escapeHTML(place.commune_name)+" commune · "+escapeHTML(place.district_name)+" district · "+key:
    key==="XS"?"4 provinces · 12 districts · 415 settlements":key+" · "+rows.length+" settlements · "+escapeHTML(rows[0].province_name)+" province";
  return {key,rows,place,district,title,desc,n:sum(rows,"residents"),h:sum(rows,"households")};
}
function people(a) {
  const k=state.age, prof=db.people[a.key],n=prof[k], age=metrics[k];
  const cuts=k==="alone65"?[.00001,.001,.005]:[.08,.12,.16];
  mapView(age+" as a share of all residents",p=>[p[k]/p.residents,num(p[k])+" · "+share(p[k],p.residents)],cuts,
    k==="alone65"?["Zero","Below 0.1%","0.1–0.5%","0.5% and up"]:["Below 8%","8 to <12%","12 to <16%","16% and up"],"Select a place for its age profile.");
  const sel={age6_11:[6,11],age12_17:[12,17],age0_4:[0,4],age65_plus:[65,100],alone65:[65,100]}[k];
  const ages=Array.from({length:101},(_,i)=>sum(a.rows,r=>r.ages[i])),max=Math.max(...ages);
  const silhouette=`<div class="stats-chart" role="img" aria-label="All residents by single year of age, from birth to age 100 or above">${ages.map((count,i)=>`<div title="Age ${i}${i===100?"+":""} · ${num(count)}"><i class="${i>=sel[0]&&i<=sel[1]?"chosen":""}" style="height:${100*count/max}%"></i></div>`).join("")}</div><div class="axis">${["Birth","20","40","60","80","100+"].map(t=>`<span>${t}</span>`).join("")}</div>`;
  const row=(name,model)=>[name,prof[k+model],num(prof[k+model+"_min"])+" – "+num(prof[k+model+"_max"])];
  return heading(a.title,"01 · Population",a.desc)+totals([a.n,"Usual residents"],[a.h,"Households"],[sum(a.rows,"age0_17"),"Under 18"])+
    controls(select("age","Age group to examine"))+
    `<h2>${num(n)} residents · ${share(n,a.n)}</h2>`+silhouette+
    note(k==="alone65"?"The highlighted ages include everyone aged 65 or older. The count above includes only those in single-person households.":"Each bar is one year of age on 1 January 2026. The highlighted ages are the selected group.")+
    "<h2>How much could the count change?</h2>"+table(["Assumption","Seed 2026","Eight runs"],[row("Base allocation",""),row("Timor-Leste age mix","_timor"),row("Weaker zone effect","_weak")],0)+
    note("The range is the smallest and largest count across eight allocations. National age bands and household sizes stay fixed. These are sensitivity tests, without a confidence level.")+
    (k==="alone65"?callout("In 71 places the underlying housing model has no single-person household. A zero here cannot rule out isolation. Of 5,200 older residents in one-person households nationally, 149 share a dwelling with another household."):"")+
    `<details><summary>How the population was built</summary><p>Each usual household occupies a dated dwelling. The model preserves 24 authored residents and allocates other ages to match the national profile. It uses household size and local birth rates, without inferring family relationships.</p><p>Mauritius supplies the relative distribution above 80. The Timor-Leste test changes ages within youth bands. The third test halves local birth-rate differences from 18 per thousand. Other views use the base allocation.</p><p>${num(sum(a.rows,"homes_both"))} households have someone under 18 and someone aged 65 or older. The data cannot establish who cares for whom.</p></details>`;
}

function access(a) {
  const idx=field=>db.cell_fields.indexOf(field)+2;
  const code=[0,25,50,100,200,300].indexOf(+state.level);
  const fields=["dry","rainy"].map(s=>idx(s+state.scenario+state.limit)),cut=idx("rainy"+state.scenario+"_cut");
  const results=new Map();
  for(const p of ordered){
    const t={n:0,dry:0,rainy:0,cut:0,coast:0,both:0};
    for(const c of p.cells){
      if(state.cohort!=="all" && c[1]!==state.cohort) continue;
      t.n+=c[2];t.dry+=c[fields[0]];t.rainy+=c[fields[1]];t.cut+=c[cut];
      if(c[0]>0 && c[0]<=code){t.coast+=c[2];t.both+=c[2]-c[fields[1]];}
    }
    results.set(p,t);
  }
  const total=k=>sum(a.rows,p=>results.get(p)[k]);
  const n=total("n"),dry=total("dry"),rainy=total("rainy"),off=total("cut"),coast=total("coast"),both=total("both");
  if(state.layer==="both"){
    mapView("Coastal screen and rainy journey outside "+state.limit+" min · "+options.level[state.level],p=>{const x=results.get(p).both;return [x,num(x)+" residents in both"]},[1,50,500],["Zero","1–49","50–499","500 or more"],"Both conditions at the same home in the selected age group.");
  }else mapView("Outside "+state.limit+" minutes in rain · "+groups[state.cohort].toLowerCase(),p=>{
    const t=results.get(p);return [t.n?(t.n-t.rainy)/t.n:-1,t.n?share(t.n-t.rainy,t.n)+" outside":"No residents in this group"];
  },[0,.25,.75],["No residents","Below 25%","25 to <75%","75% and up"],"Includes residents without a route.");
  return heading(a.title,"02 · Hospital routes",a.desc)+
    controls(select("cohort","Who travels?"),select("scenario","Travel options"),select("limit","Time limit"))+
    totals([n,"In selected group"],[rainy,"In time in rain"],[off,"No rainy route"])+
    `<h2>Within ${state.limit} minutes of a hospital</h2><div class="rows">${bar("Dry season",dry,n)}${bar("Rainy season",rainy,n,"#bb5d32")}</div>`+
    note("The journey starts at the registered home and includes ferry waits. Foot only excludes ferries. The five mapped hospitals form a sample of 14. Travel assumes a common pace across ages.")+
    controls(select("level","Still water above mean sea level"),select("layer","Map shows"))+
    `<div class="box"><p><strong>${num(coast)}</strong> in this group live in a cell reached at ${options.level[state.level]}.</p><p><strong>${num(both)}</strong> of them are already outside the rainy travel limit, including those with no route.</p></div>`+
    note("A 100 m cell is counted at the building centre if low ground connects to the sea. This comparison keeps transport unchanged. It measures neither damage nor the date of inundation.")+
    `<details><summary>Which journey is counted?</summary><p>Of the selected residents, ${num(n-rainy-off)} can travel in rain but take longer than the target. Another ${num(off)} have no route with these options. Going beyond the time limit says nothing about admission, clinical capacity or queues.</p><p>Door by door, the model adds the approach to the fastest network journey. An adult travelling with a child may walk more slowly. All age groups here use the same network speeds. A missing stair count does not establish wheelchair access.</p></details>`;
}
function schools(a) {
  const key=state.school, plan=db.schools[key];
  const local=k=>sum(a.rows,p=>p.school[key+"_"+k]);
  const fit=layout=>plan.walk[layout][state.season]["fit_"+state.load+(state.walk==="60"?"":"_"+state.walk)];
  const diff=fit("planned")-fit("national_load");
  const quota=["primary","secondary"].indexOf(key)===0?224:470;
  const layout=(label,k)=>[label,local(k),plan.walk[k==="offerings"?"planned":"national_load"][state.season].same_place,fit(k==="offerings"?"planned":"national_load")];
  countsMap("Potential "+key+" pupils",p=>p.school[key+"_demand"]);
  return heading(a.title,"03 · School places",a.desc)+
    controls(select("school","Level"),select("season","Walking"),select("load","Assumed size"),select("walk","Regional walk"))+
    totals([local("demand"),"Potential pupils"],[local("named"),"Named offerings"],[local("offerings"),"District layout"])+
    `<h2>Where should schools go?</h2><p>Both layouts keep the district totals. One applies a countrywide school size. The other spreads places using the demand per offering in each district.</p>`+
    table(["Layout",a.key==="XS"?"Offerings":"Local offers","Same place¹","Can fit¹"],[layout("National size","national_load"),layout("District size","offerings")],1)+
    note("¹ National pupil counts. Same place means a possible local option. Fit also checks capacity and allows walks of up to "+state.walk+" minutes between settlement centres.")+
    callout(`<b>${diff?num(Math.abs(diff))+(diff>0?" more":" fewer")+" pupils":"The same number of pupils"}</b> fit nationally with the district layout. Vary one assumption to see when the conclusion changes.`)+
    note(`Assumed participation is ${key==="primary"?"97% at ages 6–11":"80% at ages 12–17"}. The national planning load is ${quota} pupils per offering before scaling. ${key==="secondary"?"Lower and upper grades have separate limits. The named school on Pyr is lower secondary only.":""} Only named sites have a mapped building. The other offerings are hypothetical counts. Local walking times and actual attendance are unknown.`)+
    `<details><summary>How to read capacity</summary><p>The model matches as many potential pupils as possible to a grade and an available place under the walking limit. It does not assign individual children. Catchments can cross district lines. A same-settlement option uses no part of the regional walking budget.</p><p>Countrywide demand is ${num(plan.demand)}. The layouts retain ${num(plan.named)} mapped offerings within the planned ${num(plan.offerings)}. Changing assumed size tests capacity at those locations.</p></details>`;
}
function registration(a) {
  const get=k=>sum(a.rows,p=>p.reg[k]);
  mapView("Births missing registration by age one · typical year",p=>[p.reg.missed_by_one,num(p.reg.missed_by_one)+" missed"],[1,5,20],["Zero","1–4","5–19","20 or more"],"The map shows the baseline before extra visits.");
  const byPlan=Object.fromEntries(db.schedules.filter(r=>r.reach_pct===+state.reach&&r.cancel_months===state.closed).map(r=>[r.plan,r]));
  const row=(k,name)=>{const t=byPlan[k];return [name,t.attempts,t.held,t.completed,t.missing_by_one]};
  const delta=byPlan.rebook.completed-byPlan.quarterly.completed;
  return heading(a.title,"04 · Civil registration",a.desc)+totals([get("births"),"Births per year"],[get("registered_by_one"),"On time"],[get("missed_by_one"),"Still missing at one"])+
    `<h2>What if island visits are cancelled?</h2><p>Across Solmara, <strong>2,326</strong> of 23,728 births would miss registration by the first birthday each year. Add visiting teams to ordinary services.</p>`+
    controls(select("reach","Share of missed births reached"),select("closed","Ferry cancellations"))+
    table(["Country plan","Attempts","Held","Added","Still late"],[row("quarterly","Quarterly"),row("rebook","Rebook"),row("island_monthly","Islands monthly"),row("monthly","All monthly")],1)+
    callout(`<b>Rebooking adds ${num(delta)} on-time registrations</b> over the quarterly plan in this test. Reserve the next free month for each missed ferry trip. This assumes crews and boats can return.`)+
    note("The table shows a repeating year after queues stabilise. There are six slots per visit, 14 circuits and a month for review. Each cancellation affects both islands. A monthly island plan keeps quarterly calls elsewhere. Attempts include cancelled trips and replacement dates.")+
    `<details><summary>Compare with residents on 1 January</summary><p>In ${escapeHTML(a.title)}, ${num(get("under5_unregistered"))} children under five have no registered birth in the snapshot. ${num(get("adults_without_card"))} adults lack an ID card. These two planning estimates are separate from the annual birth cohort. A birth record, a certificate and an ID card are different.</p><p>The annual exercise repeats its calendar with a queue carried over from December. Cases can be taken from age three through ten months. The counterfactual assumes teams can find some otherwise missed families. Visit totals do not estimate cost.</p></details>`;
}
function inventory(a) {
  const rows=db.inventory.filter(r=>(state.service==="all"||r.service===state.service) && (a.district==="XS"||r.district_code===a.district));
  const title=a.district==="XS"?"Solmara":districtNames[a.district]+" district";
  const n=k=>sum(a.rows,p=>p.numbers[k+"_residents"]);
  const missing=n("inapplicable")+n("unknown");
  const codes=Object.keys(services).filter(k=>k!=="all"&&(state.service==="all"||state.service===k));
  const lines=codes.map(k=>[services[k],...["planned","authored","unplaced"].map(c=>sum(rows.filter(r=>r.service===k),c))]);
  mapView("Residents without a recorded house number",p=>{
    const m=p.numbers.unknown_residents+p.numbers.inapplicable_residents;
    return [m/p.residents,num(m)+" of "+num(p.residents)];
  },[.25,.5,.75],["Below 25%","25 to <50%","50 to <75%","75% and up"],"Both unknown and inapplicable. These homes can have valid addresses.");
  return heading(a.title,"05 · Service sites and addresses",a.desc)+
    `<h2>Could everyone fill in a house number?</h2><p><strong>${num(missing)} residents</strong> live at an address where the January register cannot supply one.</p><div class="rows">${bar("Number assigned",n("assigned"),a.n)}${bar("No number applies",n("inapplicable"),a.n,"#bd7134")}${bar("Number unknown",n("unknown"),a.n,"#a93c35")}</div>`+
    note("A named landmark or direction can still identify a home. A resident omitting an assigned number on a form is a third, separate case.")+
    `<h2>Service directory · ${escapeHTML(title)}</h2>`+controls(select("service","Inventory category"))+
    totals([sum(rows,"planned"),"Planned"],[sum(rows,"authored"),"Mapped"],[sum(rows,"unplaced"),"No placement"])+
    note("Plans count offerings by district. A missing location is a gap in our directory. It tells us nothing about whether that service exists on the ground.")+
    table(["Offering","Planned","Mapped","Unplaced"],lines)+
    `<details><summary>Why 70 examples and 54 counted offerings?</summary><p>There are 53 sites in the district inventory. A school on Pyr offers two levels at one location. Another six sites are outreach stops and 11 are other examples. The 70 sites share 69 buildings and use 71 entrances. A shelter door and a school door can serve one building.</p></details>`;
}
function stories() {
  const index=db.events.findIndex(r=>r.event_id===state.event),e=db.events[index];
  const history=db.events.slice(0,index+1).filter(r=>r.story===e.story).reverse();
  const home=db.places[e.place_id],site=db.places[e.site_place_id];
  const focus=home||site;
  const at=new Set([e.place_id,e.site_place_id]);
  mapView("Selected event · settlement roles",p=>{
    const x=(p===home?1:0)+(p===site?2:0);return [x,["Other place","Home","Service","Home and service"][x]];
  },[1,2,3],["Elsewhere","Home","Service","Both"],"Locations show the story context. They do not prove a trip.",focus?.place_id||"XS");
  for(const [id,dot] of entries(dots)) if(!at.has(id))dot.setAttribute("opacity",.16);
  const items=history.map(r=>`<li><span class="eyebrow">${r.date} · ${r.event_id}</span><p>${escapeHTML(r.event)}</p><small>${escapeHTML([r.person,r.site_name].filter(Boolean).join(" · "))}</small></li>`);
  return heading(e.story,"06 · Casebook · "+(e.phase==="history"?"History":"Scenario"),e.date+" · "+escapeHTML(e.kind.replaceAll("_"," ")))+
    controls(select("event","Event "+(index+1)+" of "+db.events.length),`<button id="back" ${index===0?"disabled":""}>Previous</button><button id="next" ${index===db.events.length-1?"disabled":""}>Next</button>`)+
    `<p class="note">${home?"January home · "+escapeHTML(home.name)+"<br>":""}${site?"Service · "+escapeHTML(site.name)+" · "+escapeHTML(e.site_id):"No service point assigned"}</p>`+
    (e.note?callout(escapeHTML(e.note)):"")+
    `<h2>What has happened so far?</h2><ol id="history">${items.join("")}</ol>`+
    note("The timeline stops at the selected event. Home and service show different roles. Neither establishes who travelled. The January population stays fixed throughout the replay.")+
    `<details><summary>National payments for a separate exercise</summary><p>At a constant caseload the three regular programmes require XSL ${num(sum(db.payments,"baseline_year_xsl"))} per year. One cyclone payment round adds XSL ${num(sum(db.payments,"single_event_xsl"))}.</p>`+
    table(["Programme","Cases","XSL per case","Cycle"],db.payments.map(p=>[({CSG:"Child grant",OAP:"Pension",DAL:"Disability allowance",CRC:"Cyclone recovery"})[p.code],p.caseload,p.amount_xsl,p.frequency]))+
    `<p>These are funding envelopes. Caseloads can overlap. Age, an address or a weather scenario never grant a benefit automatically.</p></details>`;
}

const studies={people,access,schools,registration,inventory,stories};
function render() {
  const a=area();
  const last=document.activeElement?.id;
  report.innerHTML=studies[state.view](a);
  views.forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===state.view));
  el("district").innerHTML=optionsHTML({XS:"All districts",...districtNames},a.district);
  const local=ordered.filter(p=>a.district==="XS"||a.district===p.district_code);
  el("place").innerHTML=optionsHTML({[a.district]:a.district==="XS"?"All settlements":"Whole district",...Object.fromEntries(local.map(p=>[p.place_id,p.name+" · "+p.place_id]))},a.key);
  document.title=options.view[state.view]+" · "+(state.view==="stories"?state.event:a.title)+" · Solmara";
  if(last&&report.contains(el(last)))el(last)?.focus({preventScroll:true});
}
function change(update,replace=false) {
  Object.assign(state,update);
  const query=new URLSearchParams(Object.entries(state).filter(([k,v])=>v!==defaults[k]||k==="view"));
  const hash="#"+query.toString();
  if(hash!==location.hash){
    history[replace?"replaceState":"pushState"](null,"",hash);
  }
  render();
}
function loadHash() {
  const query=new URLSearchParams(location.hash.slice(1));
  state={...defaults};
  for(const [k,v] of query.entries()) if(Object.hasOwn(options,k)&&Object.hasOwn(options[k],v))state[k]=v;
  render();
}
function resetSearch(){
  el("search").value="";el("results").replaceChildren();
}
function choose(area) {
  resetSearch();
  change({area,...(state.view==="stories"?{view:"people"}:{})});
}
for(const button of views)button.addEventListener("click",()=>change({view:button.dataset.view}));
el("home").onclick=()=>choose("XS");
for(const key of ["place","district"])el(key).onchange=e=>choose(e.target.value);
report.addEventListener("change",e=>{
  const k=e.target.dataset.field;
  if(k)change({[k]:e.target.value});
});
report.addEventListener("click",e=>{
  const id=e.target.id;
  if(id==="next"||id==="back"){
    const i=db.events.findIndex(r=>r.event_id===state.event)+(id==="next"?1:-1);
    if(db.events[i])change({event:db.events[i].event_id});
  }
});
function search(){
  const q=el("search").value.trim().toLowerCase();
  const results=el("results");
  results.replaceChildren();
  if(!q)return;
  const rank=p=>Math.min(...[p.name,p.place_id].map(s=>s.toLowerCase()===q?0:s.toLowerCase().startsWith(q)?1:s.toLowerCase().includes(q)?2:3));
  const matches=ordered.filter(p=>rank(p)<3).sort((a,b)=>rank(a)-rank(b)).slice(0,8);
  if(!matches.length){results.textContent="No match. Try a settlement name or ID.";return}
  matches.forEach(p=>{
    const b=document.createElement("button"), s=document.createElement("span");
    b.textContent=p.name;s.textContent=p.district_name+" · "+p.place_id;
    b.append(s);b.onclick=()=>choose(p.place_id);results.append(b);
  });
}
el("search").addEventListener("input",search);
el("search").onkeydown=e=>{
  if(e.key==="Enter")el("results").querySelector("button")?.click();
  if(e.key==="ArrowDown") {e.preventDefault();el("results").querySelector("button")?.focus()}
};
document.addEventListener("keydown",e=>{if(e.key==="Escape")resetSearch()});
document.addEventListener("click",e=>{if(!e.target.closest(".finder>div"))resetSearch()});
window.addEventListener("hashchange",loadHash);
loadHash();
