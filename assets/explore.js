// Shared by the standalone atlas and the permit reader. Only fictional snapshot data enters here.
(() => {
  "use strict";
  const words = {
    timeline: ["Timeline", "Chronologie", "Templinio", "التسلسل الزمني"],
    preference: ["Preferred language", "Langue préférée", "Preferata lingvo", "اللغة المفضلة"],
    home: ["Home area", "Zone de résidence", "Loĝareo", "منطقة السكن"],
    nearbyPlaces: ["Nearby places", "Lieux proches", "Proksimaj lokoj", "أماكن قريبة"],
    fromHome: ["Estimated travel from home", "Trajet estimé depuis le domicile", "Taksita vojaĝo de hejmo", "الرحلة التقديرية من المنزل"],
    fromCentre: ["Estimated travel from the town centre", "Trajet estimé depuis le centre", "Taksita vojaĝo de la urbocentro", "الرحلة التقديرية من وسط البلدة"],
    destination: ["Choose a destination", "Choisir une destination", "Elektu cellokon", "اختر وجهة"],
    mode: ["Travel mode", "Mode de transport", "Vojaĝmaniero", "وسيلة التنقل"],
    foot: ["Walking only", "À pied uniquement", "Nur piede", "سيرًا على الأقدام فقط"],
    mixed: ["Walk, road & ferry", "Marche, route et ferry", "Piede, aŭte kaj prame", "المشي والطريق والعبّارة"],
    dry: ["Dry season", "Saison sèche", "Seka sezono", "موسم الجفاف"],
    rainy: ["Rainy season", "Saison des pluies", "Pluvsezono", "موسم الأمطار"],
    minutes: ["min", "min", "min", "دقيقة"],
    km: ["km", "km", "km", "كم"],
    metres: ["m", "m", "m", "م"],
    wait: ["ferry wait included", "d’attente du ferry incluse", "da pramatendo inkluzivita", "انتظار العبّارة ضمن المدة"],
    unreachable: ["No route by this mode", "Aucun trajet avec ce mode", "Neniu vojo per tiu rimedo", "لا مسار بهذه الوسيلة"],
    "off-network": ["Outside the mapped network", "Hors du réseau cartographié", "Ekster la mapita reto", "خارج الشبكة المرسومة"],
    same: ["Same location", "Même lieu", "Sama loko", "الموقع نفسه"],
    route: ["Choose a season to see the estimated route in solid blue.", "Choisissez une saison pour voir le trajet estimé en trait bleu continu.", "Elektu sezonon por vidi la taksitan vojon kiel kontinuan bluan linion.", "اختر موسمًا لعرض المسار التقديري بخط أزرق متصل."],
    lowerBound: ["Lower end of the estimated poverty range", "Borne basse du taux estimé", "Malsupra limo de la taksita intervalo", "الحد الأدنى لنطاق الفقر التقديري"],
    title: ["Life in Solmara", "La vie à Solmara", "Vivo en Solmara", "الحياة في سولمارا"],
    place: ["Explore a place", "Explorer une localité", "Esplori lokon", "استكشف مكانًا"],
    person: ["Follow a resident", "Suivre un habitant", "Sekvi loĝanton", "تتبّع أحد السكان"],
    exploreStory: ["Explore a service story", "Explorer un parcours dans les services publics", "Esplori rakonton pri publika servo", "استكشف قصة خدمة عامة"],
    stories: ["Service stories", "Parcours dans les services publics", "Rakontoj pri publikaj servoj", "قصص الخدمات العامة"],
    unmappedAddress: ["This address has no map marker.", "Cette adresse n’a pas de repère sur la carte.", "Tiu adreso ne havas markilon sur la mapo.", "لا توجد علامة لهذا العنوان على الخريطة."],
    sites: ["Service locations", "Lieux de service", "Servejoj", "مواقع الخدمات"],
    layers: ["Show on the map", "Afficher sur la carte", "Montri sur la mapo", "إظهار على الخريطة"],
    select: ["Choose a place", "Choisir une localité", "Elektu lokon", "اختر مكانًا"],
    choose: ["Choose a resident", "Choisir une personne", "Elektu loĝanton", "اختر شخصًا"],
    find: ["Find a service", "Trouver un service", "Trovi servon", "ابحث عن خدمة"],
    theme: ["Living conditions", "Conditions de vie", "Vivkondiĉoj", "ظروف المعيشة"],
    off: ["No overlay", "Sans couche", "Sen tavolo", "بدون طبقة"],
    health: ["Health", "Santé", "Sano", "الصحة"],
    education: ["Education", "Éducation", "Edukado", "التعليم"],
    government: ["Government", "Administration", "Administracio", "الحكومة"],
    welfare: ["Social protection", "Protection sociale", "Socia protekto", "الحماية الاجتماعية"],
    finance: ["Finance", "Finances", "Financo", "التمويل"],
    economy: ["Economy", "Économie", "Ekonomio", "الاقتصاد"],
    emergency: ["Emergency & shelters", "Urgences et abris", "Krizoj kaj rifuĝejoj", "الطوارئ والملاجئ"],
    transport: ["Transport", "Transports", "Transporto", "النقل"],
    homes: ["Home areas", "Zones de résidence", "Loĝareoj", "مناطق السكن"],
    accounts: ["Households with accounts", "Ménages avec un compte", "Domanaroj kun konto", "الأسر التي لديها حسابات"],
    poverty: ["Poverty range", "Taux de pauvreté estimé", "Intervalo de malriĉeco", "نطاق الفقر"],
    livelihoods: ["Livelihoods", "Moyens de subsistance", "Vivtenado", "سبل العيش"],
    cyclone: ["Cyclone exposure", "Exposition aux cyclones", "Eksponiĝo al ciklonoj", "التعرض للأعاصير"],
    exposed: ["Most exposed districts", "Districts les plus exposés", "Plej elmetitaj distriktoj", "المناطق الأكثر عرضة"],
    other: ["Other districts", "Autres districts", "Aliaj distriktoj", "المناطق الأخرى"],
    model: ["Zone estimates", "Estimations par zone", "Taksoj laŭ zono", "تقديرات حسب النطاق"],
    area: ["Approximate home area", "Zone de résidence approximative", "Proksimuma loĝareo", "منطقة سكن تقريبية"],
    people: ["Residents", "Habitants", "Loĝantoj", "السكان"],
    households: ["Households", "Ménages", "Domanaroj", "الأسر"],
    connections: ["Places in this story", "Lieux du récit", "Lokoj en la rakonto", "أماكن في هذه القصة"],
    showStory: ["Show all story links", "Voir tous les liens du récit", "Montri ĉiujn ligojn de la rakonto", "إظهار جميع روابط القصة"],
    schematic: ["Dotted lines link places, without showing travel routes.", "Les pointillés relient les lieux sans indiquer les itinéraires.", "Punktolinioj ligas lokojn sen montri vojojn.", "تربط الخطوط المنقطة الأماكن ولا تمثل مسارات السفر."],
    budget: ["January 2026 · stelo", "Janvier 2026 · stelo", "Januaro 2026 · stelo", "يناير ٢٠٢٦ · ستيلو"],
    income: ["Money in", "Entrées", "Enspezoj", "الدخل"],
    spending: ["Money out", "Sorties", "Elspezoj", "النفقات"],
    closingFunds: ["Closing balance", "Solde final", "Fina saldo", "الرصيد الختامي"],
    clear: ["Clear selection", "Effacer la sélection", "Nuligi elekton", "مسح الاختيار"],
    history: ["History", "Historique", "Historio", "السجل"],
    scenario: ["Scenario", "Scénario", "Scenaro", "سيناريو"],
    all: ["All", "Tout", "Ĉiuj", "الكل"],
    none: ["None", "Aucun", "Neniu", "لا شيء"],
    nearby: ["Explore this place", "Explorer ce lieu", "Esplori ĉi tiun lokon", "استكشف هذا المكان"],
    district: ["District", "District", "Distrikto", "المنطقة"],
    samples: ["Choose a resident or place to compare seasonal trips.", "Choisissez une personne ou un lieu pour comparer les trajets selon la saison.", "Elektu loĝanton aŭ lokon por kompari vojaĝojn laŭ sezono.", "اختر شخصًا أو مكانًا لمقارنة الرحلات حسب الموسم."],
    primarySchools: ["Primary schools", "Écoles primaires", "Bazlernejoj", "المدارس الابتدائية"],
    secondarySchools: ["Secondary schools", "Écoles secondaires", "Mezlernejoj", "المدارس الثانوية"],
    healthCentres: ["Health centres", "Centres de santé", "Sancentroj", "المراكز الصحية"],
    nursingStations: ["Nursing stations", "Postes de soins", "Flegistaj postenoj", "مراكز التمريض"],
    idCentres: ["ID centres", "Centres d’identification", "Identigaj centroj", "مراكز الهوية"],
    moneyAgents: ["Mobile money agents", "Agents de paiement mobile", "Agentoj de poŝtelefona mono", "وكلاء الأموال عبر الهاتف المحمول"],
    atms: ["ATMs", "Distributeurs de billets", "Bankaŭtomatoj", "أجهزة الصراف الآلي"],
    civilOffices: ["Civil registry offices", "Bureaux d’état civil", "Oficejoj de civila registro", "مكاتب السجل المدني"],
    welfareOffices: ["Social welfare offices", "Bureaux d’aide sociale", "Oficejoj pri socia helpo", "مكاتب الرعاية الاجتماعية"],
    totals: ["District totals", "Totaux du district", "Sumoj por la distrikto", "إجماليات المنطقة"],
    selected: ["Filters change the markers. Your selected trip stays visible.", "Les filtres modifient les repères. Le trajet choisi reste visible.", "Filtriloj ŝanĝas la markilojn. La elektita vojaĝo restas videbla.", "تغيّر المرشحات العلامات وتبقى الرحلة المحددة ظاهرة."],
    hospitals: ["Hospitals", "Hôpitaux", "Hospitaloj", "المستشفيات"],
    bankBranches: ["Bank branches", "Agences bancaires", "Bankfilioj", "فروع البنوك"],
    "metropolitan": ["City services", "Services urbains", "Urbaj servoj", "الخدمات الحضرية"],
    "industrial-port": ["Industry & ports", "Industrie et ports", "Industrio kaj havenoj", "الصناعة والموانئ"],
    "peri-urban": ["Commuting & trade", "Navettes et commerce", "Navedado kaj komerco", "التنقل والتجارة"],
    "market-town": ["Market trade", "Commerce de marché", "Merkata komerco", "تجارة الأسواق"],
    "irrigated-farming": ["Irrigated farming", "Agriculture irriguée", "Irigacia agrikulturo", "الزراعة المروية"],
    "coastal-fishing": ["Coastal fishing", "Pêche côtière", "Marborda fiŝkaptado", "الصيد الساحلي"],
    "rural-smallholder": ["Small farms", "Petites exploitations", "Malgrandaj bienoj", "المزارع الصغيرة"],
    "remote-highland": ["Highland gardens", "Cultures de montagne", "Montaj ĝardenoj", "الزراعة الجبلية"],
    "outer-island": ["Island fishing & gardens", "Pêche et jardins insulaires", "Insulaj fiŝkaptado kaj ĝardenoj", "الصيد والزراعة في الجزر"],
  };
  const categories = {
    health:["#a2354c","✚"], education:["#564598","E"], government:["#225379","G"],
    welfare:["#9b426e","S"], finance:["#126154","$"], economy:["#965514","M"],
    transport:["#28678c","T"], emergency:["#b63c1b","!"], homes:["#614133","⌂"],
  };
  const zoneColors = ["#367a89","#8b6d91","#b1c5da","#dea250","#a5bd65","#62b9c0","#719968","#a97f5c","#cb9489"];
  const position = p => [p.latitude,p.longitude];
  function node(tag, text, css) {
    const el = document.createElement(tag);
    if (css) el.className = css;
    if (text != null) el.textContent = text;
    return el;
  }
  function button(text, action) {
    const b = node("button", text);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  }
  function badge(category, count) {
    const [color,symbol] = categories[category];
    const el = node("span",count || symbol,"ce-badge");
    el.style.backgroundColor = color;
    el.setAttribute("aria-hidden","true");
    return el;
  }

  globalThis.mountExplorer = function ({map,L,container,language,communes,districts,onTheme,onFocus}) {
    const data = globalThis.solmaraCountry;
    const {sites,homes,people,events,places,zones,scenarios=[],caseSteps=[]} = data;
    const byId = new Map([...homes,...sites,...people].map(p=>[p.id,p]));
    const caseEvents = new Set(caseSteps.map(step=>step.eventId));
    const zoneNames = Object.keys(zones);
    const members = home => people.filter(p=>p.householdId===home.id);
    const t = key => words[key][["en","fr","eo","ar"].indexOf(language)];
    const translate = text => language==="en" ? text : data.translations[text][language];
    const localized = text => node("p",translate(text));
    const number = n => n.toLocaleString(language);
    const text = (key,n) => t(key)+" · "+number(n);
    const serviceTypes = Object.keys(categories).filter(key=>key!=="homes");
    // The embedded permit map starts with services off until a story or filter is chosen.
    let filterSelection = !container.closest("#public-map");
    const active = new Set(filterSelection ? serviceTypes : []);
    const enabled = s => active.has(s.category) || (s.shelter && active.has("emergency"));
    const markers = L.layerGroup().addTo(map);
    const links = L.layerGroup().addTo(map);
    const journey = L.layerGroup().addTo(map);
    const shading = L.layerGroup().addTo(map);
    const pane = map.createPane("country-shading");
    pane.style.zIndex = map.getPane("context-areas") ? "415" : "319";
    pane.style.pointerEvents = "none";
    const lines = map.createPane("country-connections");
    lines.style.zIndex = "510";
    lines.style.pointerEvents = "none";
    let selection, details, pointSelect, residentSelect, siteSelect, scenarioSelect, themeSelect, legend, filters, hint;

    function rows(parent, items) {
      const dl=node("dl");
      for (const [key,value] of items) dl.append(node("dt",t(key)),node("dd",value));
      parent.append(dl);
    }
    function openSite(site) {
      const box=node("div",null,"ce-popup");
      box.dir=language==="ar" ? "rtl" : "ltr";
      box.append(node("strong",site.name),node("small",t(site.category)+" · "+site.id),
        node("p",site.operatorName),localized(site.services),localized(site.access));
      if (site.link) box.append(siteButton(byId.get(site.link)));
      box.append(button(t("nearby"),()=>place(site.settlementId)));
      L.popup({maxWidth:260,autoPanPadding:[24,24]}).setLatLng(position(site)).setContent(box).openOn(map);
    }
    function goSite(site) {
      if (!selection?.points.includes(site)) place(site.settlementId,false);
      siteSelect.value=site.id;
      map.setView(position(site),17,{animate:false});
      openSite(site);
    }
    function siteButton(site) {
      const b=button(site.name,()=>goSite(site));
      b.prepend(badge(site.category));
      b.dataset.site=site.id;
      return b;
    }

    // Group colliding markers at the current zoom without moving the underlying coordinates.
    function draw() {
      markers.clearLayers();
      const groups=[];
      const points = selection ? selection.points.filter(p=>{
        if (!filterSelection || p.id===siteSelect.value) return true;
        return p.category ? enabled(p) : selection.kind==="person" || active.has("homes");
      }) : [...sites.filter(enabled), ...(active.has("homes") ? homes : [])];
      const destination=byId.get(selection?.trip?.destination);
      if (destination && !points.includes(destination)) points.push(destination);
      links.clearLayers();
      if (selection?.kind==="person" && selection.trip && !destination) {
        const [home,...visits]=points;
        for (const site of visits) {
          L.polyline([position(home),position(site)],{pane:"country-connections",interactive:false,
            color:"#90305a",weight:2.6,dashArray:"3 6",opacity:0.85,className:"ce-story"}).addTo(links);
        }
      }
      const route=(selection?.path || []).map(point=>map.latLngToContainerPoint(point));
      for (const p of points) {
        const xy=map.latLngToLayerPoint(position(p));
        const group=groups.find(g=>g.xy.distanceTo(xy)<31);
        if (group) group.items.push(p);
        else groups.push({xy,items:[p]});
      }
      const size=map.getSize();
      const occupied=groups.map(g=>{
        const pt=map.layerPointToContainerPoint(g.xy);
        return L.bounds(pt.subtract([15,15]),pt.add([15,15]));
      });
      for (const {items,xy} of groups) {
        const [first]=items;
        const multiple=items.length>1;
        const title=multiple ? [text("nearbyPlaces",items.length),...new Set(items.map(p=>p.place))].join(" · ") : first.name;
        const shelterOnly=first.shelter && active.has("emergency") && !active.has(first.category);
        const kind=shelterOnly ? "emergency" : first.category || "homes";
        const icon=badge(kind,multiple ? items.length : null);
        if (multiple) icon.style.backgroundColor="#184449";
        const pin=L.marker(position(first), {title, icon:L.divIcon({
          html:icon, className:"ce-marker", iconSize:[24,24],
        })}).addTo(markers);
        pin.getElement().setAttribute("aria-label",title);
        if (selection?.kind==="person" && !multiple && map.getZoom()>=13 && size.x>=640) {
          const label=first.category ? first.name : t("home");
          const pt=map.layerPointToContainerPoint(xy);
          const width=label.length*7+18;
          for (const direction of ["right","left"]) {
            const offset=direction==="right" ? 18 : -width-18;
            const rect=L.bounds([pt.x+offset,pt.y-15],[pt.x+offset+width,pt.y+15]);
            if (rect.min.x<4 || rect.max.x>size.x-4 || occupied.some(r=>r.intersects(rect))) continue;
            if (route.some((point,i)=>i && L.LineUtil.clipSegment(route[i-1],point,rect))) continue;
            occupied.push(rect);
            pin.bindTooltip(node("bdi",label),{permanent:true,opacity:1,direction,
              className:"ce-caption",offset:[direction==="right" ? 10 : -10,0]});
            break;
          }
        }
        pin.on("click",()=>{
          if (!multiple) {
            if (first.category) openSite(first);
            else resident(members(first)[0].id);
          } else if (map.getZoom()<map.getMaxZoom()) {
            map.fitBounds(items.map(position),{padding:[50,50],maxZoom:map.getMaxZoom(),animate:false});
          } else {
            const box=node("div",null,"ce-popup");
            for (const p of items) box.append(p.category ? siteButton(p) : button(p.name,()=>resident(members(p)[0].id)));
            pin.bindPopup(box).openPopup();
          }
        });
      }
    }
    map.on("moveend resize",draw);

    function reset() {
      map.closePopup();
      journey.clearLayers();
      selection=null;
      hint.hidden=true;
      map.getContainer().classList.remove("ce-following");
      details.replaceChildren();
      details.scrollTop=0;
      pointSelect.value=residentSelect.value=siteSelect.value="";
      if (scenarioSelect) scenarioSelect.value="";
      draw();
    }
    function focus(kind,id,title,points,fit) {
      reset();
      selection={kind,id,points};
      hint.hidden=false;
      map.getContainer().classList.toggle("ce-following",kind==="person");
      onFocus?.();
      details.append(node("h3",title));
      const b=button(t("clear"),reset);
      b.id="ce-reset";
      details.append(b);
      if (fit && points.length) map.fitBounds(points.map(position),{padding:[54,54],maxZoom:16,animate:false});
      draw();
    }
    function list(points) {
      if (!points.length) return;
      details.append(node("h4",text("sites",points.length)));
      for (const p of points) details.append(siteButton(p));
    }
    function residents(members) {
      if (!members.length) return;
      details.append(node("h4",text("people",members.length)));
      for (const p of members) {
        const b=button(p.name,()=>resident(p.id));
        b.dataset.person=p.id;
        details.append(b);
      }
    }
    function story(p) {
      const items = events.filter(e=>e.personId===p.id && !caseEvents.has(e.id));
      for (const e of items) {
        details.append(node("small",t(e.phase)+" · "+e.date),localized(e.event));
      }
    }
    function serviceStory(id) {
      if (!id) return resident(residentSelect.value);
      const scenario=scenarios.find(s=>s.id===id);
      const person=byId.get(scenario.personId);
      const home=byId.get(person.householdId);
      const business=data.businesses.find(b=>b.id===scenario.businessId);
      const premises=data.premises.find(p=>p.id===scenario.premisesId);
      const steps=caseSteps.filter(step=>step.scenarioId===id).map(step=>({
        event:events.find(e=>e.id===step.eventId),
        staff:data.staff.find(s=>s.id===step.staffId),
      }));
      const stops=new Set([premises?.siteId,...steps.map(step=>step.event.siteId)].filter(Boolean));
      const visits=[...stops].map(siteId=>byId.get(siteId));
      focus("person",person.id,translate(scenario.title),[home,...visits],true);
      selection.scenarioId=id;
      scenarioSelect.value=id;
      residentSelect.value=person.id;
      pointSelect.value=home.settlementId;
      details.append(button(person.name,()=>{
        resident(person.id);
        residentSelect.focus();
      }));
      if (business && business.name!==premises?.name) details.append(node("bdi",business.name));
      if (premises) {
        const address=node("p");
        address.append(node("bdi",[premises.name,premises.unit,premises.address].filter(Boolean).join(" · ")));
        details.append(address);
        if (!premises.siteId) details.append(node("small",t("unmappedAddress")));
      }
      if (scenario.initialState) details.append(localized(scenario.initialState));
      const sequence=node("ol",null,"ce-steps");
      for (const {event,staff} of steps) {
        const item=node("li");
        const line=node("small");
        const date=node("time",event.date);
        date.dir="ltr";
        line.append(date);
        if (staff) line.append(" · "+translate(staff.role)+" · ",node("bdi",staff.name));
        item.append(line,localized(event.event));
        sequence.append(item);
      }
      details.append(sequence);
      if (visits.length) {
        travel(home,visits[0].id);
        list(visits);
      }
    }
    function drawTrip(origin,site,trip,season,fit) {
      const points=[position(origin),position(site)];
      const style={pane:"country-connections",interactive:false,color:"#064fa9"};
      if (trip.status==="reachable" && trip.metres>0) {
        const path=trip.path.flatMap(index=>{
          const edge=globalThis.solmaraTravel.edges[Math.abs(index)-1].map(([lon,lat])=>[lat,lon]);
          return index<0 ? edge.reverse() : edge;
        });
        selection.path=path;
        L.polyline(path,{...style,weight:5,className:"ce-route ce-route-"+season}).addTo(journey);
        points.push(...path);
      }
      for (const point of points.slice(0,trip.metres===0 ? 1 : 2)) {
        L.circleMarker(point,{...style,radius:14,weight:3,fillColor:"white",fillOpacity:1,
          className:"ce-endpoint"}).addTo(journey);
      }
      if (fit) map.fitBounds(points,{padding:[54,54],maxZoom:17,animate:false});
      else draw();
    }
    function travel(origin,initial) {
      const panel=node("div",null,"ce-trip");
      panel.append(node("h4",t(origin.place_id ? "fromCentre" : "fromHome")));
      const destination=node("select");
      destination.id="ce-destination";
      destination.setAttribute("aria-label",t("destination"));
      destination.append(new Option(t("destination"),""));
      for (const option of [...siteSelect.options].slice(1)) destination.append(option.cloneNode(true));
      destination.value=initial || "";
      const mode=node("select");
      mode.id="ce-mode";
      mode.setAttribute("aria-label",t("mode"));
      for (const key of ["foot","mixed"]) mode.append(new Option(t(key),key));
      const comparison=node("div",null,"ce-seasons");
      const help=node("small",t("route"));
      const overview=button(t("showStory"),()=>{
        destination.value="";
        show(selection.trip.season);
      });
      overview.id="ce-show-story";
      panel.append(destination,mode,comparison,help,overview);
      details.append(panel);
      const originId=origin.place_id || origin.id;
      const trip=season=>globalThis.solmaraTravel.trips[[originId,destination.value,season,mode.value].join("/")];
      function show(season,fit=true) {
        journey.clearLayers();
        selection.path=[];
        selection.trip={destination:destination.value,mode:mode.value,season};
        map.getContainer().classList.toggle("ce-following",selection.kind==="person" || Boolean(destination.value));
        destination.title=destination.selectedOptions[0].text;
        mode.hidden=comparison.hidden=!destination.value;
        overview.hidden=Boolean(origin.place_id) || !destination.value;
        help.hidden=Boolean(origin.place_id) && !destination.value;
        help.textContent=t(destination.value ? "route" : "schematic");
        if (fit) {
          siteSelect.value="";
          map.closePopup();
        }
        if (!destination.value) {
          if (fit) map.fitBounds([position(origin),...selection.points.map(position)],{padding:[54,54],maxZoom:16,animate:false});
          else draw();
          return;
        }
        for (const card of comparison.children) {
          const key=card.dataset.season;
          const result=trip(key);
          card.setAttribute("aria-pressed",String(key===season));
          card.replaceChildren(node("span",t(key)));
          if (result.status==="reachable" && result.metres===0) card.append(node("span",t("same")));
          else if (result.status==="reachable") {
            const distance=result.metres<1000 ? number(result.metres)+" "+t("metres")
              : (result.metres/1000).toLocaleString(language,{maximumFractionDigits:2})+" "+t("km");
            card.append(node("strong",number(result.minutes)+" "+t("minutes")),node("span",distance));
            if (result.ferryWait) card.append(node("span",number(result.ferryWait)+" "+t("minutes")+" "+t("wait")));
          } else card.append(node("span",t(result.status)));
        }
        help.hidden=!["dry","rainy"].some(key=>trip(key).metres>0);
        drawTrip(origin,byId.get(destination.value),trip(season),season,fit);
      }
      for (const key of ["dry","rainy"]) {
        const card=button("",()=>show(key));
        card.dataset.season=key;
        comparison.append(card);
      }
      for (const input of [destination,mode]) input.addEventListener("change",()=>show(selection.trip.season));
      selection.restoreTrip=state=>{
        if (!state || ![...destination.options].some(o=>o.value===state.destination)) return;
        destination.value=state.destination;
        mode.value=state.mode==="mixed" ? "mixed" : "foot";
        show(state.season==="rainy" ? "rainy" : "dry");
      };
      show("dry",false);
    }
    function resident(id) {
      if (!id) return reset();
      const p=byId.get(id);
      const home=byId.get(p.householdId);
      const visits=p.siteIds.map(s=>byId.get(s));
      focus("person",id,p.name,[home,...visits],true);
      residentSelect.value=id;
      pointSelect.value=home.settlementId;
      const preference={eo:"Esperanto",en:"English",fr:"Français",ar:"العربية"}[p.preferredLanguage];
      details.append(node("small",t("area")+" · "+home.place));
      const stories=scenarios.filter(s=>s.personId===id);
      if (stories.length) details.append(node("h4",t("stories")));
      for (const scenario of stories) {
        const link=button(translate(scenario.title),()=>{
          serviceStory(scenario.id);
          scenarioSelect.focus();
        });
        link.dataset.scenario=scenario.id;
        details.append(link);
      }
      travel(home,id==="P-001" ? "HF-002" : p.siteIds[0]);
      details.append(node("small",t("preference")+" · "+preference),localized(p.role),localized(home.description));
      details.append(node("h4",t("budget")));
      rows(details,["income","spending","closingFunds"].map(k=>[k,number(home[k])]));
      details.append(localized(home.assets),localized(home.travel));
      if (visits.length) {
        details.append(node("h4",t("connections")));
        for (const s of visits) details.append(siteButton(s));
      }
      story(p);
      residents(members(home).filter(m=>m.id!==id));
    }
    function place(id,fit=true) {
      if (!id) return reset();
      const p=places.find(p=>p.place_id===id);
      if (!p) return;
      const zone=zones[p.zone];
      const local=sites.filter(s=>s.settlementId===id);
      const families=homes.filter(h=>h.settlementId===id);
      focus("place",id,p.name,[...families,...local],fit);
      if (fit && !selection.points.length) map.setView(position(p),13,{animate:false});
      pointSelect.value=id;
      travel(p);
      rows(details,[["people",number(p.residents)],["households",number(p.households)],
        ["accounts",zone.accounts+"%"],["poverty",zone.poverty]]);
      details.append(node("small",t("model")+" · "+t(p.zone)),localized(zone.livelihoods));
      residents(families.flatMap(members));
      list(local);
      const district=data.districts.find(d=>d.districtCode===p.district_code);
      details.append(button(t("district")+" · "+district.district,()=>area(district.districtCode,true)));
    }
    function area(code,fit=false) {
      const seat=places.find(p=>p.commune_code===code);
      if (seat) return place(seat.place_id,fit);
      const d=data.districts.find(d=>d.districtCode===code);
      if (!d) return reset();
      const local=sites.filter(s=>s.districtCode===code);
      focus("district",code,d.district,[...local,...homes.filter(h=>h.districtCode===code)],false);
      if (fit) map.fitBounds(L.geoJSON(districts.features.find(f=>f.properties.code===code)).getBounds(),{animate:false});
      details.append(node("h4",t("totals")));
      rows(details,["people","households","primarySchools","secondarySchools","hospitals","healthCentres",
        "nursingStations","civilOffices","idCentres","welfareOffices","bankBranches","atms","moneyAgents"]
        .map(k=>[k,number(k==="people" ? d.residents : d[k])]));
      details.append(node("p",t(d.cyclone ? "exposed" : "other")));
      for (const p of places.filter(p=>p.district_code===code)) details.append(button(p.name,()=>place(p.place_id)));
      list(local);
    }

    function shade(key) {
      shading.clearLayers();
      legend.replaceChildren();
      themeSelect.value=key;
      if (!key) return;
      const palette = key==="accounts" ? ["#dae6c6","#94c8af","#479796","#185567"] : ["#fae9be","#ebb47d","#cc694e","#933749"];
      const levels = key==="accounts" ? [45,65,80] : [10,20,30];
      const rank=n=>levels.filter(v=>n>=v).length;
      const range = key==="accounts" ? ["<45%","45–64%","65–79%","≥80%"] : ["<10%","10–19%","20–29%","≥30%"];
      const cyclone=key==="cyclone";
      const livelihoods=key==="livelihoods";
      const colors=cyclone ? ["#cfdfcc","#bb5251"] : livelihoods ? zoneColors : palette;
      const names=cyclone ? [t("other"),t("exposed")] : livelihoods ? zoneNames.map(t) : range;
      const placesByCode=new Map(places.map(p=>[p.commune_code,p]));
      function fill({properties:{code}}) {
        if (cyclone) return colors[Number(data.districts.find(d=>d.districtCode===code).cyclone)];
        const zone=placesByCode.get(code).zone;
        if (livelihoods) return colors[zoneNames.indexOf(zone)];
        return colors[rank(key==="accounts" ? zones[zone].accounts : zones[zone].low)];
      }
      L.geoJSON(cyclone ? districts : communes,{pane:"country-shading", interactive:false,
        style:f=>({color:"#43544d",weight:0.6,fillColor:fill(f),fillOpacity:0.65})}).addTo(shading);
      if (key==="poverty") legend.append(node("small",t("lowerBound")));
      names.forEach((name,i)=>{
        const entry=node("span",name);
        const swatch=node("i");
        swatch.style.background=colors[i];
        entry.prepend(swatch);
        legend.append(entry);
      });
    }

    function select(id,key,placeholder,items,handler) {
      const input=node("select");
      input.id="ce-"+id;
      if (key) {
        const label=node("label",t(key));
        label.htmlFor=input.id;
        container.append(label);
      } else input.setAttribute("aria-label",t(placeholder));
      input.append(new Option(t(placeholder),""));
      for (const [value,name] of items) input.append(new Option(name,value));
      input.addEventListener("change",()=>handler(input.value));
      container.append(input);
      return input;
    }

    function render() {
      const previous=selection;
      const site=siteSelect?.value;
      const currentTheme=themeSelect?.value || "";
      container.replaceChildren();
      container.append(node("h2",t("title")),node("small",t("samples")));
      const sorted=list=>[...list].sort((a,b)=>a.name.localeCompare(b.name,language));
      pointSelect=select("place",null,"select",sorted(places).map(p=>[p.place_id,p.name]),place);
      residentSelect=select("person",null,"person",sorted(people).map(p=>[p.id,p.name]),resident);
      siteSelect=select("site",null,"find",sorted(sites).map(p=>[p.id,p.name]),id=>{
        if (!id) return reset();
        const site=byId.get(id);
        place(site.settlementId,false);
        siteSelect.value=id;
        goSite(site);
      });
      if (scenarios.length) {
        scenarioSelect=select("scenario",null,"exploreStory",scenarios.map(s=>[s.id,translate(s.title)]),serviceStory);
      }
      details=node("section");
      details.id="ce-details";
      details.setAttribute("aria-live","polite");
      container.append(details);
      filters=node("fieldset");
      filters.append(node("legend",t("layers")));
      hint=node("small",t("selected"));
      hint.hidden=true;
      filters.append(hint);
      const grid=node("div",null,"ce-grid");
      const boxes=[];
      function update() {
        filterSelection=true;
        active.clear();
        for (const [input,key] of boxes) if (input.checked) active.add(key);
        map.closePopup();
        draw();
      }
      for (const key of Object.keys(categories)) {
        const input=node("input");
        input.type="checkbox";
        input.id="ce-"+key;
        input.defaultChecked=active.has(key);
        input.addEventListener("change",update);
        boxes.push([input,key]);
        const label=node("label");
        label.append(input,badge(key),t(key));
        grid.append(label);
      }
      const actions=node("div",null,"ce-actions");
      for (const key of ["all","none"]) actions.append(button(t(key),()=>{
        for (const [input] of boxes) input.checked=key==="all";
        update();
      }));
      filters.append(actions,grid);
      container.append(filters);
      themeSelect=select("theme","theme","off",["accounts","poverty","livelihoods","cyclone"].map(k=>[k,t(k)]),key=>{
        onTheme(Boolean(key));
        shade(key);
      });
      legend=node("div");
      legend.id="ce-legend";
      container.append(legend);
      const timeline=node("details");
      timeline.id="ce-timeline";
      const entries=node("ol");
      for (const e of events) {
        const entry=node("li");
        entry.append(node("small",t(e.phase)+" · "+e.date),localized(e.event));
        if (e.personId) entry.append(button(byId.get(e.personId).name,()=>resident(e.personId)));
        if (e.siteId) entry.append(siteButton(byId.get(e.siteId)));
        entries.append(entry);
      }
      timeline.append(node("summary",text("timeline",events.length)),entries);
      container.append(timeline);
      shade(currentTheme);
      if (previous?.scenarioId) serviceStory(previous.scenarioId);
      else if (previous?.kind==="person") resident(previous.id);
      else if (previous?.kind==="place") place(previous.id,false);
      else if (previous) area(previous.id);
      else draw();
      selection?.restoreTrip?.(previous?.trip);
      if (site) goSite(byId.get(site));
    }
    render();
    return {place,area,reset,clearTheme:()=>shade(""),
      state:()=>({person:residentSelect.value,place:pointSelect.value,site:siteSelect.value,
        ...(scenarioSelect ? {scenario:scenarioSelect.value} : {}),
        destination:selection?.trip?.destination,mode:selection?.trip?.mode,season:selection?.trip?.season,
        district:selection?.kind==="district" ? selection.id : "",theme:themeSelect.value}),
      restore(params) {
        const selectValue=(input,key)=>{
          const id=params.get(key);
          if (!input || !id || ![...input.options].some(o=>o.value===id)) return false;
          input.value=id;
          input.dispatchEvent(new Event("change"));
          return true;
        };
        selectValue(themeSelect,"theme");
        if (params.get("district")) area(params.get("district"),true);
        else if (!selectValue(scenarioSelect,"scenario") && !selectValue(residentSelect,"person")) selectValue(pointSelect,"place");
        if (params.has("season")) selection?.restoreTrip?.({destination:params.get("destination") || "",mode:params.get("mode"),season:params.get("season")});
        const site=byId.get(params.get("site"));
        if (site?.category) goSite(site);
      },
      setLanguage(next){
      if (next!==language) {
        language=next;
        render();
      }
    }};
  };
})();
