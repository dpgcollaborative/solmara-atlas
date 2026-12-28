"use strict";
const D=JSON.parse(document.getElementById("atlas").textContent);
const $=id=>document.getElementById(id);
const fmt=n=>Number(n).toLocaleString("en-US",{maximumFractionDigits:1});
const pct=(a,b)=>b?fmt(a*100/b)+"%":"no sample";
const esc=x=>String(x??"").replace(/[&<>"']/g,k=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[k]));
const cap=s=>s.charAt(0).toUpperCase()+s.slice(1).replaceAll("-"," ");
const clock=n=>[Math.floor(Math.round(n)/60)%24,Math.round(n)%60].map(x=>String(x).padStart(2,"0")).join(":");
const walk=n=>n<1000?fmt(Math.round(n))+" m":fmt(n/1000)+" km";
const minutes=n=>n===""?"No path":n<60?fmt(Math.round(n))+" min":Math.floor(Math.round(n)/60)+" h "+String(Math.round(n)%60).padStart(2,"0");
const titles={
 economy:["Work, land and livelihoods","Explore how the same commune can support different ways of earning a living."],
 markets:["The journey to market","Trace a shipment or test the loss of a market across the trading week."],
 services:["The last hour of travel","Compare 70 mapped sites with a wider network of possible service locations."],
 payday:["Will the cash reach the queue?","Hold 15,661 wallet credits and the national cash budget fixed. Change the distribution."],
 accounts:["A month in the household ledger","Follow one disruption through the January accounts of a fictional family."]
};
const services={markets:"Public markets",cash:"Any listed withdrawal",wallet:"Wallet cash-out",atms:"Cash machines",bankBranches:"Bank branches",hospitals:"Hospitals",healthCentres:"Health centres",nursingStations:"Nursing stations",civilOffices:"Civil registration",idCentres:"ID centres",welfareOffices:"Welfare offices"};
const variants={network:"All modelled offers",authored:"Named examples only",regular:"Regular markets only",plus15:"Add 15 min at centre proxies",tuesday:"Tuesday at 10:00",saturday:"Saturday at 10:00",sunday:"Sunday at 10:00",signal_loss:"Stronger outdoor signal only"};
const ways={lanes:"Allow local walks",regional:"Regional joins only"};
const plans={flat:"Equal tills",planned:"Road forecast",split:"Road plan · 2 mornings",local:"Local forecast",local_split:"Local plan · 2 mornings"};
const seasons={dry:"Dry season",rainy:"Rainy season"};
const weather={dry:"Dry",rainy:"Rain",signal:"Rain + signal loss"};
const shipNames={"osnor-hall":"Osnor beans to Marindi","osnor-fair":"Osnor beans to the local fair","odrena-hall":"Odrena produce to Marindi","odrena-pack":"Odrena produce to Varen","pack-hall":"Varen lots to Marindi","vellano-eastmere":"Vellano to Eastmere","vellano-navaro":"Vellano to Navaro","harbour-fish":"Carrowen fish to the market",nor:"Provisions for Nor",pyr:"Provisions for Pyr"};
const marketList=Object.fromEntries(Object.values(D.sites).filter(r=>r.kind==="market").sort((a,b)=>a.name.localeCompare(b.name)).map(r=>[r.site_id,r.name]));
const profileGroup={
 capital:0,town:0,hall:0,pharmacy:0,commute:0,
 beans:1,vegetables:1,valley:1,plots:1,farms:1,dryland:1,
 inland:2,landing:2,shore:2,island:2,
 port:3,packing:3,corridor:3,fringe:3,
 trail:4,foothill:4
};
const palette=["#613453","#cb6028","#136698","#b63242","#165346"];
const gradient=["#b84a28","#eca44e","#e5db8d","#6cb89a","#126759"];
const groupNames=["Towns & wages","Crops & livestock","Coastal trade","Supply & shifts","Trail communities"];
const groupLegend=palette.map((c,i)=>[c,groupNames[i]]);
const coverage=gradient.map((c,i)=>[c,["0–19%","20–39%","40–59%","60–79%","80–100%"][i]]);
const colour=(a,b)=>b?gradient[Math.min(4,Math.floor(5*a/b))]:"#a2aaa0";
const names=Object.fromEntries(Object.values(D.places).sort((a,b)=>a.name.localeCompare(b.name)||a.commune.localeCompare(b.commune)).map(p=>[p.place_id,p.name+" · "+p.commune+" · "+p.place_id]));
const shocks=Object.fromEntries(Object.entries(D.accounts).map(([k,r])=>[k,r.name+" · "+r.title]));
let streetZoom=1;
const initial={detail:"no",view:"economy",place:"ST-0325",season:"rainy",shipment:"osnor-hall",market:"MK-001",closed:"no",precision:"network",service:"markets",case:"network",paths:"lanes",plan:"local",weather:"rainy",shock:"stall_sunk",site:"MK-001"};
let state={...initial},zoom=1,centre=[374,334],active=null,exported=null,drag=null,suppress=false;
const keys={detail:{yes:1,no:1},view:titles,place:names,season:seasons,shipment:shipNames,market:marketList,closed:{yes:1,no:1},precision:{network:1,plus15:1},service:services,case:variants,paths:ways,plan:plans,weather,shock:shocks,site:{"":null,...D.sites}};
const options=(id,obj,sel=state[id])=>Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${k===sel?"selected":""}>${esc(v)}</option>`).join("");
const select=(id,label,obj)=>`<label class="${id}">${label}<select id="${id}">${options(id,obj)}</select></label>`;
const over=t=>`<div class="over">${esc(t)}</div>`;
const row=(k,v)=>`<div class="line"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
const bar=(k,v,total,selected=false,color="#227968")=>`<div class="bar ${selected?"selectbar":""}"><span>${esc(k)}</span><div class="rail"><i style="width:${total?100*v/total:0}%;background:${color}"></i></div><b>${fmt(v)}</b></div>`;
const stats=(...arr)=>`<div class="stats">${arr.map(([n,l])=>`<div><span class="metric">${esc(n)}</span><small>${esc(l)}</small></div>`).join("")}</div>`;
const ordinal=(id)=>D.order.indexOf(id);
const idxPlace=()=>D.places[state.place];
const siteName=k=>D.sites[k]?.name||D.places[k]?.name||({"PT-0271":"Carrowen passenger wharf"}[k]??k);
const report=html=>{$("report").innerHTML=html};
const routeOf=k=>D.routes.find(r=>r.run===k&&r.season===state.season);
const swatch=(data)=>data.map(([c,t])=>`<span><i style="background:${c}"></i>${esc(t)}</span>`).join("");
const cp=p=>[p.x,p.y];
function display({title,note,legend,key=state.place,paint,size,line,dots,point,highlights=[]}){
  active={key,paint,size,line,dots,point,highlights};
  $("mapNote").innerHTML=`<b>${esc(title)}</b><small>${esc(note)}</small>`;
  $("legend").innerHTML=swatch(legend);
  draw();
}
function draw(){
  if(state.view==="services"&&state.detail==="yes"&&D.detail.points[state.site]){streetMap();return}
  const m=D.map,s=$("drawing"),z=zoom,{key,paint,size,line,dots,point,highlights}=active;
  let [x,y]=centre, w=748/z,h=668/z;
  x=Math.max(w/2,Math.min(748-w/2,x));y=Math.max(h/2,Math.min(668-h/2,y));
  centre=[x,y];
  s.setAttribute("viewBox",[x-w/2,y-h/2,w,h].join(" "));
  s.classList.toggle("zoom",z>1);
  if(!$("terrain")){
    s.innerHTML=`<defs><clipPath id="land"><path d="${m.coast}" clip-rule="evenodd"/></clipPath>
      <pattern id="grid" width="100" height="100" patternUnits="userSpaceOnUse"><path d="M100 0H0V100" stroke="#789a9f" opacity=".2" fill="none"/></pattern></defs>
      <g id="terrain"><rect width="748" height="668" fill="url(#grid)"/><path d="${m.coast}" fill="#d7dfc6" stroke="#adc8c1" stroke-width="9"/>
      <image href="data:image/png;base64,${m.relief}" width="748" height="668" clip-path="url(#land)"/>
      <path d="${m.coast}" stroke="#527b70" stroke-width="1.05" fill="none"/>
      <g clip-path="url(#land)" stroke-linejoin="round" fill="none"><path d="${m.districts}" stroke="#355547" opacity=".4" stroke-width=".9" stroke-dasharray="3 3"/>
      <path d="${m.provinces}" stroke="#355547" opacity=".4" stroke-width="1"/>
      <path d="${m.water}" fill="#93bfc4" stroke="#5b8b95" stroke-width=".55"/>
      <path d="${m.rivers}" stroke="#518897" stroke-width=".75" opacity=".8"/>
      <path d="${m.trails}" stroke="#674a30" stroke-width=".65" opacity=".5" stroke-dasharray="2 2"/>
      <path d="${m.roads}" stroke="#ad8765" stroke-width="1.7" opacity=".72"/>
      <path d="${m.roads}" stroke="#fff6db" stroke-width=".85"/></g>
      <path d="${m.ferry}" stroke="#3e777e" stroke-width="1.15" stroke-dasharray="4 4" fill="none"/></g>
      <g id="symbols"></g>`;
  }
  let marks="",labels="";
  if(line){
    marks+=`<path d="${line.path}" fill="none" stroke="#ffefbf" stroke-width="${5/z}" stroke-linecap="round"/>
      <path d="${line.path}" stroke="${line.window==="late"?"#b23720":"#15644a"}" stroke-width="${2.6/z}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`;
  }
  const base=D.order.map((k,i)=>[D.places[k],i]).sort((a,b)=>a[0].residents-b[0].residents);
  let occupied=[];
  for(const [p,i] of base){
    const k=p.place_id,c=paint?paint(p,i):"#8d9987",r=size?size(p,i):Math.min(7,2.05+Math.sqrt(p.residents)/40);
    if(c&&r)marks+=`<circle data-place="${k}" cx="${p.x}" cy="${p.y}" class="dot" r="${r/z}" fill="${c}" fill-opacity="${k===key?1:.89}" stroke-width="${1.3/z}" style="stroke-width:${1.3/z}"><title>${esc(p.name)} · ${fmt(p.residents)} residents</title></circle>`;
  }
  if(dots)for(const a of dots){
    marks+=`<circle cx="${a.x}" cy="${a.y}" r="${(a.position==="entrance"?5:3.25)/z}" fill="${a.position==="entrance"?"#9e3024":"#183c39"}" stroke="#fff7de" style="stroke-width:${1.5/z}" data-site="${a.site_id}" class="dot"><title>${esc(a.name)}</title></circle>`;
  }
  if(line)for(const [i,[a,b]] of line.ends.entries()) marks+=`<circle cx="${a}" cy="${b}" r="${5.5/z}" fill="${i?"#af3821":"#143c34"}" stroke="white" stroke-width="${2/z}"/>`;
  const selected=point||D.places[key];
  if(selected){
    marks+=`<circle cx="${selected.x}" cy="${selected.y}" r="${10/z}" fill="none" stroke="#fff9dc" stroke-width="${4.5/z}" pointer-events="none"/><circle cx="${selected.x}" cy="${selected.y}" r="${10/z}" fill="none" stroke="#162f34" stroke-width="${2.5/z}" pointer-events="none"/>`;
  }
  const candidates=[key,...highlights,"ST-0516","ST-0649","ST-0012","ST-0271","ST-0739","ST-0187","ST-0904","ST-0238","ST-0014","ST-0703","ST-0325","ST-0208",...(z>1?base.reverse().map(a=>a[0].place_id):[])];
  for(const k of new Set(candidates)){
    const p=D.places[k];
    if(!p)continue;
    const focus=k===key;
    const a=(p.x-x)*z+374,b=(p.y-y)*z+334;
    if(a<4||a>744||b<9||b>657||(!focus&&b>608))continue;
    const font=focus?16:13, len=p.name.length*font*.54+8;
    let pos=null;
    for (const [u,v] of [[a+10,b-19],[a-len-10,b-19],[a+9,b+6],[a-len-9,b+6],[a-len*.5,b-30]]){
      if(u<5||u+len>745||v<5||(v<72&&(u<280||u>613))||v>633)continue;
      if(occupied.some(([left,top,right,bottom])=>u<right+2&&u+len>left-2&&v<bottom+2&&v+19>top-2))continue;
      occupied.push([u,v,u+len,v+19]);pos=[u,v];break;
    }
    if(!pos)continue;
    labels+=`<g transform="translate(${x+(pos[0]-374)/z} ${y+(pos[1]-334)/z}) scale(${1/z})" pointer-events="none">
      ${focus?`<rect width="${len+6}" height="22" rx="4" fill="#153c3c"/>`:""}
      <text x="5" y="15" font-size="${font}" class="${focus?"":"maplabel"}" ${focus?'fill="white" font-weight="700"':'stroke-width="3"'}>${esc(p.name)}</text></g>`;
    if(occupied.length>(z===1?11:27))break;
  }
  if(z===1){
    labels+=`<g font-family="Georgia" font-style="italic" fill="#4c848b" opacity=".88"><text x="136" y="493" font-size="16" letter-spacing="4">Indian Ocean</text></g><path d="M701 108L707 91L713 108L707 104Z" fill="#294f50"/><text x="707" y="86" text-anchor="middle" font-size="11" fill="#294f50">N</text>`;
  }
  $("symbols").innerHTML=marks+labels;
  const km=z<=1?10:z<=3?5:z<=8?2:z<=16?1:z<=32?.5:.2;
  const factor=Math.min(s.clientWidth/748,s.clientHeight/668);
  $("scale").innerHTML=`${km>=1?km+" km":km*1000+" m"}<div style="width:${km*5*z*factor}px"></div>`;
}

const explain={
 inland_fishing:"The centre is over 2 km from the sea. Fish can reach an inland seller without a local landing.",
 inland_port:"More than 2 km inland. Port-related work may involve a trip.",
 irrigation_unmapped:"No mapped field within 2 km. Verify the holding and water source.",
 valley_overlap:"The sample of valley fields reaches within 2 km of this centre.",
 urban_fringe:"The quickest town is within 5 km and 30 minutes in rain.",
 peri_urban_slow:"Getting to the nearest town in rain takes over 30 minutes.",
 low_highland:"The centre is below 300 m. Check isolation by the route, not elevation alone.",
 market_town_slow:"The nearest town is more than an hour away in rain."
};
const activityFlow={food:"Food kept",enterprise:"Business",casual:"Casual work",wage:"Wage",transfer:"Transfer"};
function economy(){
  const p=idxPlace(),g=D.profiles[p.profile],wet=state.season==="rainy",k=wet?p.wet_market_id:p.market_id;
  const focus={"beans":"osnor-hall","hall":"osnor-hall","vegetables":"odrena-hall","packing":"odrena-pack","landing":"harbour-fish","island":p.place_id==="ST-0739"?"pyr":p.place_id==="ST-0187"?"nor":null}[p.profile];
  const line=focus?routeOf(focus):null;
  const duration=wet?p.market_wet_median:p.market_dry_median,town=wet?p.urban_rainy_id:p.urban_dry_id;
  const nearby=p.flags?p.flags.split("|").map(k=>explain[k]).join(" "):"";
  const household=Object.values(D.accounts).find(r=>r.place_id===p.place_id);
  const example=p.activities.some(a=>a[2]!=="scenario");
  const district=p.district===p.commune?p.district:p.commune+" · "+p.district;
  const heading=focus?shipNames[focus]:"Places to explore";
  display({title:heading,note:focus?"Example journey · "+seasons[state.season].toLowerCase():"Colours show demo themes, not job shares.",
    legend:groupLegend,paint:q=>palette[profileGroup[q.profile]],line,highlights:focus?[D.sites[line.receiver_id]?.place_id]:[]});
  report(`<section>${over(district+" · "+cap(p.place_type))}<h2>${esc(p.name)}</h2>
  <div class="sub">${esc(p.context)} · ${esc(p.place_id)}</div>
  ${stats([fmt(p.residents),"Residents"],[fmt(p.households),"Households"],[walk(p.sea_m),"From coast"])}
  </section>
  <section class="decision">${over("A decision to try")}<h3>${esc(g.decision)}</h3><p class="detail">${esc(g.check)}</p></section>
  <section>${over("Local activities")}<div class="list">${p.activities.map(([name,flow,scope,id])=>`<div class="line"><span>${esc(name)}${id?`<small> · ${esc(id.replaceAll("|",", "))}</small>`:""}</span><span class="tag">${scope==="facility only"?"Facility only":scope==="scenario"?"Possible":activityFlow[flow]}</span></div>`).join("")}</div>
    <div class="detail">${example?"Codes point to the original examples. A facility alone does not confirm a job.":"Ideas for a demonstration. No household occupation is assigned."}</div>
    ${household?`<button class="next" data-action="account" data-key="${household.scenario}">Open the ${esc(household.name)} ledger →</button>`:""}
  </section>
  <section>${over("Reaching a buyer")}<h3 style="margin-top:7px">${esc(siteName(k))}</h3>
   <p class="detail">Most frequent nearest market for residents across the trading week.</p>
   ${row("Median door journey",minutes(duration))}${row("Quickest town from centre",D.places[town].name+" · "+minutes(wet?p.urban_rainy_min:p.urban_dry_min))}
   ${row("Within an hour in rain",fmt(p.wet_market60)+" of "+fmt(p.residents))}
   <button class="next" data-action="trade" data-key="${focus||""}">${focus?"Trace a shipment":"Test a market closure"} →</button>
  </section>
  <section>${over("Evidence behind the profile")}
   <p><b>${esc(cap(p.zone))}</b> · ${esc(p.zone_text)}</p>
   ${nearby?`<p class="box">${esc(nearby)}</p>`:""}
   <p class="detail">${p.field_scope==="outside"?"Outside the Marindi field sample. Local crop area is unknown.":fmt(p.farm_ha_2000)+" ha of illustrative fields fall within 2 km. Ownership and irrigation remain unverified."}</p>
   ${row("Centre elevation",fmt(p.elevation_m)+" m")}${row("Relief within 2 km",fmt(p.relief_m)+" m")}
   <div class="cells">${p.rain.map((a,i)=>`<div title="${fmt(a)} mm"><i style="height:${4+59*a/Math.max(...p.rain)}px;background:${i>=4&&i<10?"#ba7743":"#26767a"}"></i><small>${"JFMAMJJASOND"[i]}</small></div>`).join("")}</div>
   <div class="detail">Monthly rain · ${fmt(Math.round(p.rain_mm))} mm per year in the C3 baseline. Ochre marks May to October.</div>
  </section>`);
  exported={place:p,profile:g,representative_market:k};
}

function markets(){
  const r=routeOf(state.shipment),wet=r.season==="rainy",closed=state.closed==="yes";
  const cut=D.cuts.find(c=>c.site_id===state.market&&c.season===state.season&&c.case===state.precision);
  const market=D.sites[cut.site_id];
  const a=D.sites[r.origin]?.place_id||({"PT-0271":"ST-0271"}[r.origin]??r.origin);
  const b=D.sites[r.destination]?.place_id||r.destination;
  const start=D.places[a]?.name||siteName(r.origin);
  const active=closed?cut.place_id:a;
  if(closed){
    display({title:market.name+" closed",note:"People losing their only market within one hour",key:active,
      legend:[["#bc4125","Loss of access"],["#738879","No loss"],["#163a38","Market host"]],
      paint:p=>cut.losses[p.place_id]?"#bc4125":"#738879",size:p=>cut.losses[p.place_id]?4+Math.sqrt(cut.losses[p.place_id])/17:2.3,
      highlights:Object.keys(cut.losses).sort((a,b)=>cut.losses[b]-cut.losses[a]).slice(0,5)});
  }else{
    display({title:shipNames[r.run],note:seasons[r.season]+" · "+(r.window==="late"?"Misses intake":"Inside the window"),key:a,line:r,
      paint:p=>"#8f9986",size:()=>1.75,legend:[["#173b3b","Proposed market"],["#ad3827","Named hall"],["#e0af61","Road or path"]],dots:Object.keys(marketList).map(k=>D.sites[k]),highlights:[b]});
  }
  const late=r.window==="late";
  const label=closed?"Show shipment":"Close this market on map";
  const status=r.ferry_id?"Requires "+r.ferry_id+". A suspended crossing breaks the route. Freight capacity is unknown.":
   r.road_minutes===""?"No continuous road run. This timing requires a hand carry.":"A vehicle corridor exists between the final approaches. No vehicle is guaranteed.";
  const compare= D.routes.find(t=>t.run===r.run&&t.season!==r.season);
  report(`<section>${over("01 · Test a delivery")}${select("shipment","Shipment",shipNames)}
    <div class="route">
    <div><time>${r.depart}</time><b>${esc(start)}</b><br><small>${esc(siteName(r.origin))} · ${esc(r.goods)}</small></div>
    <div><time>${clock(r.ready_min)}</time><b>${esc(siteName(r.receiver_id))}</b><br><small>Ready after ${r.handling_min} min handling · cutoff ${r.cutoff}</small></div>
    </div>
    ${stats([minutes(r.minutes),"Travel time"],[walk(r.walk_m),"On foot"],[fmt(r.wait_min)+" min","Ferry wait"])}
    <div class="box ${late?"":"good"}"><strong>${late?"Misses the intake window":"Ready before cutoff"}</strong><br>${esc(status)}</div>
    <p class="detail">In the ${wet?"dry":"rainy"} season the same shipment is ready at ${clock(compare.ready_min)}. The schedule assumes travel can start at the stated hour.</p>
  </section>
  <section>${over("02 · Test a closure")}${select("market","Market to remove",marketList)}
    ${select("precision","Time to reach an unlocated market",{network:"Use the settlement stop",plus15:"Add 15 minutes from the stop"})}
    ${stats([fmt(cut.lost60),"Residents losing a one-hour option"],[fmt(cut.affected_places),"Places affected"])}
    <button class="switch" id="closeMarket" aria-pressed="${closed}">${label} →</button>
    <p class="detail">On the weekly network, ${fmt(cut.served60)} residents start within an hour and ${fmt(cut.after60)} remain. This is independent of the shipment above. It assumes a visit can wait until market day.</p>
    ${cut.main_fallback?row("Leading fallback",siteName(cut.main_fallback)):""}
    <small>Alternative markets may open less often. Buyer capacity, cargo space and prices are unknown.</small>
  </section>`);
  const {path, ...route}=r;
  exported={shipment:route,independent_closure:cut};
}
function matching(s,key){
  if(key==="cash"||key==="wallet")return s.cash_out===1&&(key==="cash"||s.service==="moneyAgents");
  return s.service===key;
}
function currentSites(){
  return Object.values(D.sites).filter(s=>{
    if(!matching(s,state.service))return false;
    const c=state.case;
    if(c==="authored")return s.source==="authored";
    if(c==="regular")return ["wholesale","town"].includes(s.tier);
    if(c==="signal_loss")return s.outdoor==="stronger";
    if(["tuesday","saturday","sunday"].includes(c))return String(s.days||"").includes({tuesday:"2",saturday:"6",sunday:"7"}[c])&&s.opens<="10:00"&&s.closes>"10:00";
    return true;
  });
}
const positionNames={entrance:"Registered entrance",centre:"Centre proxy",shop:"Candidate shop",office:"Candidate office"};
function dayText(d){
  if(!d)return "No timetable";
  if(d==="123456")return "Mon–Sat";
  if(d==="12345")return "Mon–Fri";
  if(d==="1234567")return "Every day";
  return d.split("").map(n=>["","Mon","Tue","Wed","Thu","Fri","Sat","Sun"][+n]).join(", ");
}
function register(filter){
  let q=filter.trim().toLowerCase();
  let candidates=Object.values(D.sites).filter(s=>q?[s.site_id,s.name,s.label,s.kind,s.door_id,D.places[s.place_id].name].some(v=>v?.toLowerCase().includes(q)):s.place_id===state.place);
  candidates.sort((a,b)=>Number(b.site_id===state.site)-Number(a.site_id===state.site)||Number(b.source==="authored")-Number(a.source==="authored")||a.name.localeCompare(b.name));
  $("matches").innerHTML=candidates.length?candidates.slice(0,40).map(s=>`<button data-site="${s.site_id}" aria-pressed="${s.site_id===state.site}">${esc(s.name)}<small>${s.site_id} · ${positionNames[s.position]}</small></button>`).join(""):"<small>No matches. Try a site code or town.</small>";
  $("matchCount").textContent=(q?"All places":"This place")+" · "+fmt(candidates.length)+(candidates.length>40?" results, first 40 shown":" results");
}
function servicesPanel(){
  if(D.sites[state.site]?.place_id!==state.place)selectPlace(state.place);
  const options=Object.fromEntries(Object.entries(variants).filter(([k])=>D.reach[[state.service,k,state.season].join("/")]));
  if(!Object.hasOwn(options,state.case))state.case="network";
  const key=[state.service,state.case,state.season].join("/");
  const canWalk=D.reach["lanes/"+key];
  const r=canWalk&&state.paths==="lanes"?canWalk:D.reach[key];
  const p=idxPlace(),n=ordinal(state.place),s=D.sites[state.site];
  if(!s?.door_id)state.detail="no";
  const list=currentSites();
  if(r.destinations!==list.length)throw Error("Calendar mismatch "+key);
  display({title:services[state.service],note:"Residents within an hour in each settlement",legend:coverage,
    paint:(q,i)=>colour(r.values[i],q.residents),highlights:s?[s.place_id]:[]});
  const nearest=siteName(r.nearest[n]);
  report(`<section>${over("Coverage across the country")}
    <div class="row">${select("service","Service",services)}${select("case","Comparison",options)}</div>
    ${canWalk?select("paths","Journey options",ways):""}
    <h2>${fmt(r.within60)} <span class="muted">of ${fmt(r.residents)}</span></h2>
    <p class="sub">Residents within an hour · ${pct(r.within60,r.residents)}</p>
    ${r.destinations?`<div class="rail"><i style="width:${100*r.within60/r.residents}%"></i></div>
    ${stats([fmt(r.destinations),"Service offers"],[minutes(r.p50_min),"Median travel"],[fmt(r.unreachable),"No route"])}`:'<p class="box">No scheduled offers in this comparison.</p>'}
    <p class="detail">${["tuesday","saturday","sunday"].includes(state.case)?"Hours are a snapshot at 10:00 local time, without an arrival guarantee.":"Travel only. Hours, staffing and capacity can limit actual access."}
    ${state.service==="cash"?"Paired counters and machines are distinct offers. They may share an entrance and require different accounts.":""}</p>
  </section>
  <section class="decision">${over(p.name)}<h3>${fmt(r.values[n])} of ${fmt(p.residents)} within an hour</h3>
  <p class="detail">${r.nearest[n]?"Most frequent nearest option · "+esc(nearest):"No matching service available."}</p></section>
  <section>${over("Search all 2,393 records")}<label>Place, address or service ID<input type="search" id="find" placeholder="Try MK-001, AT-002 or Navaro"></label>
    <small id="matchCount"></small><div id="matches"></div>
    ${s?`<div class="box"><span class="tag">${positionNames[s.position]}</span><h3 style="margin-top:7px">${esc(s.name)}</h3><p>${esc(s.services)}</p>
    <b>${esc(s.label||"Exact address unknown")}</b> · ${esc(D.places[s.place_id].name)}
    <p>${s.door_id?'<button id="street" class="next">'+(state.detail==="yes"?"Show country map":"Inspect this entrance")+' →</button>':""}</p>
    <p class="detail">${esc(s.site_id)}${s.door_id?" · "+s.door_id:""}${s.operator?" · "+esc(s.operator):""}</p>
    <p>${esc(dayText(s.days))}${s.opens?" · "+s.opens+"–"+s.closes+" assumed":""}</p>
    <p class="detail">${esc(s.access||"Verify space, permissions and access before treating the host as available.")}</p>
    <p class="detail">${s.position==="entrance"?"Regional stop offset "+fmt(s.stop_offset)+" m. ":""}Power · ${esc(s.power)}. Link · ${esc(s.mobile)}.</p></div>`:""}
  </section>`);
  register("");
  exported={coverage:{...r,values:undefined,nearest:undefined},selected_place:state.place,within60:r.values[n],nearest:r.nearest[n],directory_record:s};
}

function payments(){
  const options=Object.fromEntries(Object.entries(plans).filter(([k])=>D.pay[state.paths+"/"+state.weather+"-"+k]));
  if(!Object.hasOwn(options,state.plan))state.plan="planned";
  const series=Object.keys(options).map(k=>D.pay[state.paths+"/"+state.weather+"-"+k]);
  const r=series.find(x=>x.policy===state.plan);
  const people=r.values[ordinal(state.place)],p=idxPlace();
  display({title:"Wallet collection rate",note:"Share of the sample able to collect in each place",paint:(q,i)=>colour(r.values[i][1],r.values[i][0]),legend:[...coverage,["#a2aaa0","No draw"]]});
  report(`<section>${over("Cash allocation")}
   <div class="row">${select("paths","Journeys",ways)}${select("weather","Conditions",weather)}</div>
   ${select("plan","Stock and opening plan",options)}
   <h2>${fmt(r.paid)} <span class="muted">of ${fmt(r.credits)} collected</span></h2>
   <p class="sub">${fmt(r.active)} agents available · ${fmt(r.days)} ${r.days===1?"morning":"mornings"} · ${fmt(r.open_xsl)} XSL in tills</p>
   ${series.map(x=>bar(plans[x.policy],x.paid,r.credits,x.policy===state.plan)).join("")}
   <p class="detail">Across nine matched draws, the selected plan serves ${fmt(r.low)} to ${fmt(r.high)}. Each credit is 600 XSL. This is an exercise, independent of entitlement or programme rolls.</p>
  </section>
  <section class="decision">${over("What stops a collection?")}
    <h3>${fmt(r.credits-r.paid)} still hold an uncollected credit.</h3>
    <p class="detail">${fmt(r.far+r.isolated)} face a trip over an hour or have no route. ${fmt(r.empty)} find an empty till. ${fmt(r.queue)} cannot finish by 11:00.</p>
  </section>
  <section>${over("At the counter")}${row("Paid",fmt(r.paid_xsl)+" XSL")}${row("Cash left in tills",fmt(r.unspent_xsl)+" XSL")}
  ${row("Mean wait if paid",fmt(r.wait_mean_min)+" min")}${row(p.name,fmt(people[1])+" of "+fmt(people[0])+" collected")}
  <p class="detail">The sample leaves from 08:00 to 08:59. Agents take four minutes per withdrawal. Two mornings split customers between days and keep the same cash. There is no reload or second attempt.</p></section>
  <details class="fold"><summary>How are agents funded?</summary><p>Equal tills hold 24 withdrawals each. Both forecasts use the size of each dry catchment and allow 6 to 48. The road forecast sends journeys through the regional network. The local forecast adds shorter walks on the existing street network.</p>
  <p>Signal loss leaves only agents with a stronger simulated outdoor signal. A working link, staff and compatible wallet are assumed at remaining agents. The exercise does not predict an outage or test indoor coverage.</p></details>`);
  exported={payment:{...r,values:undefined},place:p.place_id,sample:people[0],paid:people[1]};
}

function accounts(){
  const r=D.accounts[state.shock],base=D.before[r.household_id];
  const entries=new Set(Object.values(D.before).map(x=>x.place_id));
  display({title:"January · Story households",note:"Nine budgets across "+entries.size+" settlements. No national extrapolation.",
    legend:[["#a63527","Home settlement"],["#176050","Other household settings"]],key:r.place_id,
    paint:p=>p.place_id===r.place_id?"#a63527":entries.has(p.place_id)?"#176050":"#788f76",size:p=>entries.has(p.place_id)?6.4:1.9,
    highlights:[...entries]});
  const parallel=Object.values(D.accounts).find(x=>x.scenario_group===r.scenario_group&&x.scenario!==r.scenario);
  const amount=n=>fmt(n)+" XSL";
  report(`<section>${over(r.place+" · "+r.household_id)}${select("shock","Household and disruption",shocks)}
    <h2>The ${esc(r.name)} household</h2><p>${esc(r.assumption)}</p>
    ${stats([fmt(base.closing_funds),"Baseline · XSL"],[fmt(r.closing_funds),"After shock · XSL"],[fmt(r.shortfall),"Shortfall · XSL"])}
    <p class="detail">Both figures show funds at the end of January after costs, starting with the same balances.</p>
  </section>
  <section class="decision">${over("What changes?")}<h3>${fmt(Math.abs(r.delta))} XSL ${r.delta<0?"less":"more"} available.</h3>
   <p class="detail">${r.replacement_food?"Food formerly kept for home use has to be replaced.":r.in_transit?"Money sent can still be in transit when the books close.":"A delay and a permanent loss can look identical at month end."}</p>
  </section>
  <section>${over("Reconcile the cash")}
   ${row("Starting balances",amount(r.opening_funds))}
   ${row("Enterprise sales",amount(r.enterprise_receipts))}${row("Operating costs",amount(-r.work_costs))}
   ${row("Pay and casual earnings",amount(r.salary+r.casual))}
   ${row("Grants, pension and receipts",amount(r.grant+r.pension+r.received))}
   ${row("Net inflows this month",amount(r.money_in))}
   ${row("Living costs, transfers and loans",amount(-r.money_out))}
   ${row("Change in funds",amount(r.net_cash))}${row("Month-end funds",amount(r.closing_funds))}
   ${r.own_food||r.replacement_food?`<p class="box">The baseline includes fish worth ${amount(base.own_food)} kept for meals, outside cash income. This run adds ${amount(r.replacement_food)} to food spending.</p>`:""}
   ${parallel?`<button class="next" data-action="account" data-key="${parallel.scenario}">Compare · ${esc(parallel.title)} →</button>`:""}
   <p class="detail">A negative balance is an unmet amount before borrowing or cutting spending. Company cash and sales do not enter a director’s personal budget.</p>
  </section>`);
  exported={baseline:base,after:r};
}

function render(){
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",String(b.dataset.view===state.view)));
  const [name,intro]=titles[state.view];
  $("headline").textContent=name;$("intro").textContent=intro;
  $("toolbar").innerHTML=state.view==="accounts"?"":(state.view==="markets"?"":select("place","Settlement",names))+(["services","markets","economy"].includes(state.view)?select("season","Travel",seasons):"");
  ({economy,markets,services:servicesPanel,payday:payments,accounts})[state.view]();
  try {history.replaceState({}, "", "#"+new URLSearchParams(state))} catch {}
}
function restore(){
  state={...initial};
  for(const [k,v] of new URLSearchParams(location.hash.slice(1))){
    if(Object.hasOwn(keys,k)&&Object.hasOwn(keys[k],v))state[k]=v;
  }
  const hash=new URLSearchParams(location.hash.slice(1));
  if(state.view==="services"&&hash.has("site")&&!hash.has("place")&&D.sites[hash.get("site")]){
    state.place=D.sites[state.site].place_id;
  }
  zoom=1;render();
}
function selectPlace(key){
  state.place=key;
  state.detail="no";
  if(state.view==="markets"){
    const nearby=Object.keys(marketList).find(k=>D.sites[k].place_id===key);
    state.market=nearby||(state.season==="dry"?idxPlace().market_id:idxPlace().wet_market_id);
    state.closed="yes";
  }
  if(state.view==="accounts")state.view="economy";
  if(state.view==="services"){
    const a=Object.values(D.sites).find(s=>s.place_id===key&&s.source==="authored")||Object.values(D.sites).find(s=>s.place_id===key);
    state.site=a?.site_id||"";
  }
  if(zoom>1)centre=cp(idxPlace());
}
function zoomBy(factor){
  if(state.view==="services"&&state.detail==="yes"){streetZoom=Math.max(["MK-001","AT-002"].includes(state.site)?1/3:1,Math.min(4,streetZoom*factor));streetMap();return}
  if(zoom===1&&factor>1)centre=cp(active.point||D.places[active.key]||idxPlace());
  zoom=Math.max(1,Math.min(64,zoom*factor));draw();
}
function go(e){
  const t=e.target.closest("button,[data-place],[data-site]");
  if(!t)return;
  if(suppress&&t.closest("#drawing")){suppress=false;return}
  const d=t.dataset;
  if(d.view){state.view=d.view;state.detail="no";zoom=1;
  }
  else if(d.place){selectPlace(d.place)}
  else if(d.site){
    const s=D.sites[d.site];
    if(state.view==="markets"&&s.service==="markets"){state.market=d.site;state.place=s.place_id;state.closed="yes"}
    else{state.site=d.site;state.place=s.place_id;state.view="services";if(zoom>1)centre=cp(s)}
  }
  else if(d.action==="account"){state.shock=d.key;state.view="accounts";state.place=D.accounts[d.key].place_id;zoom=1}
  else if(d.action==="trade"){state.view="markets";state.market=state.season==="rainy"?idxPlace().wet_market_id:idxPlace().market_id;if(d.key)state.shipment=d.key;state.closed=d.key?"no":"yes";zoom=1}
  else if(t.id==="zoomIn"){zoomBy(2);return}
  else if(t.id==="zoomOut"){zoomBy(.5);return}
  else if(t.id==="street"){state.detail=state.detail==="yes"?"no":"yes";streetZoom=zoom=1}
  else if(t.id==="reset"){streetZoom=zoom=1;state.detail="no"}
  else if(t.id==="closeMarket"){state.closed=state.closed==="yes"?"no":"yes";zoom=1}
  else if(t.id==="help"){$("method").showModal();return}
  else if(t.id==="export"){
    const uri=URL.createObjectURL(new Blob([JSON.stringify({edition:D.edition,fictional:true,selection:state,scenario:exported},null,2)],{type:"application/json"}));
    const a=document.createElement("a");a.href=uri;a.download="Solmara-"+state.view+"-"+state.place+".json";a.click();setTimeout(()=>URL.revokeObjectURL(uri),1000);return;
  }
  else return;
  render();
  if(t.id==="street"||((d.action||d.site)&&matchMedia("(max-width:850px)").matches))$("headline").scrollIntoView();
}
document.addEventListener("click",go);
document.addEventListener("input",e=>{if(e.target.id==="find")register(e.target.value)});
document.addEventListener("change",e=>{
  if(e.target.tagName!=="SELECT"||e.target.id==="task")return;
  const k=e.target.id,v=e.target.value;
  if(k==="place")selectPlace(v);
  else state[k]=v;
  if(k==="service"){state.case="network";state.detail="no"}
  if(k==="shipment"){state.closed="no";state.place=D.sites[routeOf(v).origin]?.place_id||D.places[routeOf(v).origin]?.place_id||"ST-0271";zoom=1}
  if(k==="market"&&state.closed==="yes"){state.place=D.sites[v].place_id;zoom=1}
  if(k==="shock"){state.place=D.accounts[v].place_id;zoom=1}
  render();
  $(k)?.focus({preventScroll:true});
});
const svg=$("drawing");
svg.addEventListener("pointerdown",e=>{
  suppress=false;
  if(zoom>1&&state.detail!=="yes")drag={x:e.clientX,y:e.clientY,c:centre,scale:svg.getScreenCTM().a};
});
svg.addEventListener("pointermove",e=>{
  if(!drag)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.abs(dx)+Math.abs(dy)<4)return;
  suppress=true;svg.setPointerCapture(e.pointerId);
  centre=[drag.c[0]-dx/drag.scale,drag.c[1]-dy/drag.scale];draw();
});
window.addEventListener("pointerup",()=>{drag=null});
window.addEventListener("pointercancel",()=>{drag=null});
window.addEventListener("resize",()=>requestAnimationFrame(draw));
window.addEventListener("hashchange",restore);
restore();

function streetMap(){
  const data=D.detail,host=D.sites[state.site],centrePoint=data.points[state.site];
  if(!centrePoint)return;
  const [cx,cy,outline]=centrePoint;
  const canvas=$("drawing");
  canvas.classList.remove("zoom");
  if(!["MK-001","AT-002"].includes(state.site))streetZoom=Math.max(1,streetZoom);
  const showWidth=2600/streetZoom,ratio=showWidth/748;
  canvas.setAttribute("viewBox",[-showWidth*.5,-334*ratio,showWidth,668*ratio].join(" "));
  const tile=[];
  const step=data.tile,margin=showWidth*.52;
  for(let i=Math.floor((cx-margin)/step);i<=Math.floor((cx+margin)/step);i++){
    for(let j=Math.floor((cy-margin)/step);j<=Math.floor((cy+margin)/step);j++){
      const part=data.tiles[i+","+j];
      if(part)tile.push([i*step-cx,j*step-cy,part]);
    }
  }
  const layer=(k,fill,stroke="none",width=0,extra="")=>`<g fill="${fill}" stroke="${stroke}" stroke-width="${width}" fill-rule="evenodd" ${extra}>${tile.map(([a,b,d])=>d[k]?`<path d="${d[k]}" transform="translate(${a} ${b})"/>`:"").join("")}</g>`;
  const localOutline=outline.replace(/(-?\d+),(-?\d+)/g,(_,x,y)=>(+x-cx)+","+(+y-cy));
  let map=layer("land","#f4edd7","#f4edd7",1)+layer("lakes","#aed4d7")+layer("water","none","#9dcbd4",42)+
    layer("paths","none","#ad9e7e",15,'stroke-dasharray="12 7"')+layer("lanes","none","#c4b899",20)+
    layer("roads","none","#c3ae8a",69)+layer("roads","none","#fffaf0",50)+layer("buildings","#c7c5ae","none")+
    `<path d="${localOutline}" fill="#edc06a" stroke="#684c31" stroke-width="${1.8*ratio}" fill-rule="evenodd"/>`;
  const labels=[],points=[],occupied=[];
  const visible=[state.site,...Object.keys(data.points).filter(k=>k!==state.site).sort((a,b)=>Number(D.sites[b].source==="authored")-Number(D.sites[a].source==="authored"))];
  for(const k of visible){
    const [x,y]=data.points[k],p=D.sites[k],hot=k===state.site;
    const a=(x-cx)/ratio,b=(y-cy)/ratio;
    if(Math.abs(a)>366||Math.abs(b)>322)continue;
    const colour=p.source==="authored"?"#a43e23":"#176676";
    const dot=`<g data-site="${k}" transform="translate(${x-cx} ${y-cy}) scale(${ratio})"><title>${esc(p.name)}</title>
      <circle r="${hot?8:5.5}" fill="${colour}" stroke="white" stroke-width="2"/>
      ${hot?'<circle r="12" stroke="#173e38" fill="none" stroke-width="2"/>':""}</g>`;
    points.unshift(dot);
    const label=({"MK-001":"Market Hall","AT-002":"Market ATM"})[k]||k;
    const width=label.length*8.3+20;
    for(const [u,v] of [[a+13,b-27],[a-width-13,b-25],[a+15,b+9],[a-width-14,b+10]]){
      if(u< -368||u+width>368||v< -253||v>245||occupied.some(([l,t,r,h])=>u<r&&u+width>l&&v<h&&v+26>t))continue;
      occupied.push([u,v,u+width,v+26]);
      labels.push(`<g pointer-events="none" transform="translate(${u*ratio} ${v*ratio}) scale(${ratio})">
        <rect width="${width}" height="24" rx="4" fill="${hot?"#173e38":"#fffaf0"}" opacity=".96"/>
        <text x="8" y="17" font-size="14" fill="${hot?"#fffaf0":"#244c4c"}" font-weight="650">${esc(label)}</text></g>`);break;
    }
  }
  canvas.innerHTML=`<g id="streetMap">${map}${labels.join("")}${points.join("")}</g>`;
  $("mapNote").innerHTML=`<b>${esc(host.name)}</b><small>${esc(host.label)} · ${esc(host.door_id)}</small>`;
  $("legend").innerHTML=swatch([["#a43e23","Registered entrance"],["#176676","Candidate"],["#edc06a","Selected building"]]);
  const factor=Math.min(canvas.clientWidth/748,canvas.clientHeight/668),metres=streetZoom>2?10:streetZoom<1?50:25;
  $("scale").innerHTML=`${metres} m<div style="width:${metres*10*factor/ratio}px"></div>`;
}

const walks=[
  {view:"economy",place:"ST-0012"},
  {view:"services",place:"ST-0012",site:"BK-003",service:"bankBranches"},
  {view:"accounts",place:"ST-0516",shock:"packing_lost"},
  {view:"services",place:"ST-0721",site:"SW-003",service:"welfareOffices"},
  {view:"accounts",place:"ST-0238",shock:"pharmacy_gap"},
  {view:"accounts",place:"ST-0739",shock:"transfer_delayed"},
  {view:"services",place:"ST-0516",site:"AT-002",service:"atms",detail:"yes"},
  {view:"payday",place:"ST-0370",paths:"regional",plan:"planned",weather:"dry"}
];
function copyText(text){
  return esc(text).replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>").replace(/`([^`]+)`/g,"<code>$1</code>").replace(/\[([^\]]+)\]\((https:\/\/[^) ]+)\)/g,'<a rel="noreferrer" target="_blank" href="$2">$1</a>');
}
function lesson(){
  const card=D.exercises[Number($("task").value)-1];
  $("prompt").innerHTML=`<p><strong>${esc(card.roles)}</strong></p><p class="box">${esc(card.question)}</p><p class="muted">Agree on an answer together. After the reveal, decide what to check before acting.</p>`;
  $("reveal").setAttribute("aria-expanded","false");
  $("reveal").textContent="Show the evidence";
  $("answers").hidden=true;
  $("answers").innerHTML=card.evidence.split("\n\n").map(p=>{
    if(!p.startsWith("|"))return "<p>"+copyText(p)+"</p>";
    return "<table>"+p.split("\n").filter((_,i)=>i!==1).map((line,i)=>{
      const t=i?"td":"th";
      return "<tr>"+line.split("|").slice(1,-1).map(c=>`<${t}>${copyText(c.trim())}</${t}>`).join("")+"</tr>";
    }).join("")+"</table>";
  }).join("");
  $("lesson").scrollTop=0;
}
$("task").innerHTML=options("task",Object.fromEntries(D.exercises.map(e=>[e.number,e.number+". "+e.title])),"1");
$("exercise").onclick=()=>{lesson();$("lesson").showModal()};
$("exitLesson").onclick=()=>$("lesson").close();
$("task").onchange=lesson;
$("nextLesson").onclick=()=>{$("task").value=Number($("task").value)%8+1;lesson()};
$("reveal").onclick=()=>{
  const visible=$("answers").hidden;
  $("answers").hidden=!visible;
  $("reveal").setAttribute("aria-expanded",String(visible));
  $("reveal").textContent=visible?"Hide evidence":"Show the evidence";
};
$("try").onclick=()=>{
  state={...initial,...walks[Number($("task").value)-1]};
  streetZoom=zoom=1;
  $("lesson").close();
  render();
  window.scrollTo(0,0);
};
