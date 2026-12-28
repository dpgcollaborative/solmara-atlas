// Single-stroke signs shared by the map, itinerary and movement controls.
globalThis.worldIcons=function(){
  const shapes={
    crest:"M2 25 Q10 18 19 23 T36 21 M5 30 Q12 25 19 29 T33 28 M3 20 L12 8 21 20 M16 13 L23 4 35 17 M23 4 V11 L26 10 30 17",
    sun:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M4.8 4.8l1.5 1.5m11.4 11.4 1.5 1.5M4.8 19.2l1.5-1.5M17.7 6.3l1.5-1.5",
    horizon:"M2 17h20M6 21h12M6 17a6 6 0 0 1 12 0 M12 3v4M3 9l2 2m16-2-2 2",
    cloud:"M5 15a4.25 4.25 0 0 1 0-8.5 6 6 0 0 1 11.5 1.1 3.8 3.8 0 1 1 1 7.4H5 M8 18l-1 3m6-3-1 3m6-3-1 3",
    sound:"M3 9h4l5-4v14l-5-4H3z M15 8.5q3 3.5 0 7 M18 5q6 7 0 14",
    mute:"M3 9h4l5-4v14l-5-4H3z M16 10l5 5m0-5-5 5",
    focus:"M8 4H4v4m12-4h4v4M8 20H4v-4m12 4h4v-4",
    help:"M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0 M9 9a3 3 0 1 1 4.7 2.5q-1.7.7-1.7 2.5m0 3v.2",
    play:"M6 3.5 20 12 6 20.5Z",pause:"M8 5v14m8-14v14",
    route:"M8 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0m13-12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M8 18h9q6 0 3-5-1-1-3-1H7Q2 12 3.5 8 4.2 6 7 6h9",
    fly:"M3 10 21 3l-7 18-3-8-8-3z M11 13 21 3",
    walk:"M16 4a1.65 1.65 0 1 1-3.3 0 1.65 1.65 0 1 1 3.3 0M5 13l1.5-4L13 7l3 5 4 1m-7-6-2.6 7 4.5 3 1 5M10 15l-1.4 4L5 22",
    bike:"M9 16.5a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M23 16.5a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M5 16.5l4-8h7l-4 8H5m7 0L8 6H5m14 10.5L15 4h4",
    drive:"M3 17v-6l2-1 2-5h10l2 5 2 1v6z M5 17v3h2v-3m10 0v3h2v-3M5 10h14M6 13.5h2m8 0h2",
    up:"m5 13 7-7 7 7m-7-7v14",down:"m5 11 7 7 7-7m-7 7V4",close:"M6 6l12 12M6 18 18 6",
    search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
    house:"M2 11 12 3l10 8M5 10v11h14V10M10 21v-7h4v7",
    hospital:"M4 21V4h16v17H4 M9 21v-5h6v5M9 10h6m-3-3v6",
    bridge:"M2 14h20M6 19V5m12 0v14M2 10l4-5q6 9 12 0l4 5m-10 0v4",
    tree:"M12 14v8M6 17a4 4 0 0 1-1-8 7 7 0 0 1 14 0 4 4 0 0 1-1 8H6",
    market:"M4 13v8h16v-8M2 9l2-5h16l2 5q-2 6-5 1-2.5 5-5 0-2.5 5-5 0-3 5-5-1zM9 21v-6h6v6",
    fruit:"M12 8q-8-3-8 5 1 9 8 8 7 1 8-8 0-8-8-5z M12 8Q18 7 18 2q-6 0-6 6L9 4"
  };
  return (el,name)=>{
    const icon=document.createElementNS("http://www.w3.org/2000/svg","svg");
    const path=document.createElementNS(icon.namespaceURI,"path");
    path.setAttribute("d",shapes[name]);
    icon.setAttribute("viewBox",name==="crest"?"0 0 38 38":"0 0 24 24");
    icon.setAttribute("aria-hidden","true");icon.append(path);
    el.querySelector("svg")?.remove();el.prepend(icon);
  };
};
